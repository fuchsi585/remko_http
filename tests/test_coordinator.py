"""Tests for the Remko coordinator."""

import asyncio
from copy import deepcopy
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

from httpx import HTTPStatusError, RequestError
import pytest

from custom_components.remko_http.const import DOMAIN, NUMBERS
from custom_components.remko_http.coordinator import RemkoCoordinator
from custom_components.remko_http.remko_enums import (
    CoordinatorSnapshot,
    DeviceValue,
    ModelType,
    OperatingState,
)
from homeassistant.exceptions import ConfigEntryNotReady, HomeAssistantError
from homeassistant.util import dt as dt_util


def _coordinator() -> RemkoCoordinator:
    """Return a coordinator instance without running Home Assistant setup."""
    coordinator = object.__new__(RemkoCoordinator)
    coordinator._polling = 20
    coordinator._session = None
    coordinator._url = "http://127.0.0.1/cgi-bin/webapi.cgi"
    coordinator._firmware = None
    coordinator._device_info = {}
    coordinator._last_snapshot = None
    coordinator._last_stored_energies = CoordinatorSnapshot({}, None)
    coordinator._lock = asyncio.Lock()
    coordinator._storage_lock = asyncio.Lock()
    return coordinator


def _config_entry(
    *, data: dict | None = None, options: dict | None = None
) -> SimpleNamespace:
    """Create the minimal config entry needed by the coordinator constructor."""
    return SimpleNamespace(
        entry_id="remko",
        data=data or {"host": "127.0.0.1"},
        options=options or {},
    )


@pytest.mark.parametrize(
    ("data", "options", "expected"),
    [
        ({"host": "127.0.0.1"}, {}, 20),
        ({"host": "127.0.0.1", "scan_interval": 45}, {}, 45),
        ({"host": "127.0.0.1", "scan_interval": 45}, {"scan_interval": 35}, 35),
    ],
    ids=["default", "legacy-data", "saved-option-overrides-legacy-data"],
)
def test_coordinator_uses_configured_polling_interval(
    data: dict[str, str | int], options: dict[str, int], expected: int
) -> None:
    """Options override setup data, which overrides the default interval."""
    coordinator = RemkoCoordinator(
        MagicMock(), _config_entry(data=data, options=options)
    )

    assert coordinator.update_interval == timedelta(seconds=expected)


@pytest.mark.parametrize(
    ("host", "expected"),
    [("192.168.1.50", "192.168.1.50"), ("2001:0db8::1", "[2001:db8::1]")],
)
@pytest.mark.parametrize("stored_normalized_host", [None, "obsolete-host"])
def test_coordinator_normalizes_url_from_host(
    host: str, expected: str, stored_normalized_host: str | None
) -> None:
    """Old entries need no derived field; a stale derived field is ignored."""
    data = {"host": host}
    if stored_normalized_host is not None:
        data["normalized_host"] = stored_normalized_host
    coordinator = RemkoCoordinator(MagicMock(), _config_entry(data=data))

    assert coordinator._url == f"http://{expected}/cgi-bin/webapi.cgi"


@pytest.mark.asyncio
async def test_setup_client_requests_retry_when_device_is_unreachable() -> None:
    """An unreachable device asks Home Assistant to retry after one request."""
    coordinator = _coordinator()
    post = AsyncMock(side_effect=RequestError("Timed out"))
    coordinator._session = MagicMock(post=post)

    with pytest.raises(ConfigEntryNotReady) as error:
        await coordinator.async_setup_client()

    assert error.value.translation_domain == DOMAIN
    assert error.value.translation_key == "cannot_connect"
    assert error.value.translation_placeholders is None
    assert isinstance(error.value.__cause__, RequestError)
    post.assert_awaited_once()


@pytest.mark.asyncio
async def test_setup_client_uses_serial_number_from_device() -> None:
    """A successful setup stores the serial number and firmware from REMKO."""
    coordinator = _coordinator()
    response = MagicMock()
    response.json.return_value = {
        "SMT_VERSION": "4.25",
        "values": {"5700": "serial-123"},
    }
    coordinator._session = MagicMock(post=AsyncMock(return_value=response))

    await coordinator.async_setup_client()

    assert coordinator.serial_number == "serial-123"
    assert coordinator.device_info["sw_version"] == "4.25"


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "combined_query_failed", [False, True], ids=["model-reported", "model-retry"]
)
async def test_setup_client_accepts_missing_serial_number(
    combined_query_failed: bool,
) -> None:
    """A missing or unreadable serial number does not prevent startup."""
    model_response = MagicMock()
    model_response.json.return_value = {"values": {"5198": "09"}}
    responses = [model_response]
    expected_queries = [[5198, 5700]]
    if combined_query_failed:
        unusable_response = MagicMock()
        unusable_response.json.return_value = []
        responses.insert(0, unusable_response)
        expected_queries.append([5198])
    coordinator = _coordinator()
    post = AsyncMock(side_effect=responses)
    coordinator._session = MagicMock(post=post)

    await coordinator.async_setup_client()

    assert coordinator.device_info["model"] is ModelType.WKF_120_C
    assert coordinator.serial_number is None
    assert [
        request.kwargs["json"]["query_list"] for request in post.await_args_list
    ] == expected_queries


def test_decode_device_values() -> None:
    """Test decoding raw sensor and energy values."""
    coordinator = _coordinator()

    result = coordinator._decode_device_values(
        {
            5039: "00FA",  # water_temp = 25.0 °C
            5320: "0002",  # power = 200 W
            5001: "06",  # operating_status = heating
            5105: "00000064",  # raw energy = 100 kWh
            5388: "0000000C",  # hourly energy = 12 kWh
            5293: "00000022",  # daily energy = 34 kWh
            5389: "00003039",  # temporary hourly energy = 1.2345 kWh
            5579: "00000834",  # power input from the diagnosis export = 21.00 W
            5332: "00010000",  # temporary daily energy = 6.5536 kWh
            5685: "00002193",  # average hourly energy = 0.8595 kWh
            5686: "0001E240",  # average daily energy = 12.3456 kWh
            5108: "8000",  # unsigned meter pulse count = 32768
            1848: "10",  # meter constant code = 16 (1000 pulses/kWh)
            5138: "007B",  # heat-pump current = 12.3 A
            5796: "59D8",  # auxiliary mains voltage = 230.00 V
        },
        ModelType.WKF_120_F,
    )

    assert result["water_temp"].phys_value == 25.0
    assert result["water_temp"].raw_value == "00FA"
    assert result["power"].phys_value == 200
    assert result["operating_status"].phys_value is OperatingState.HEATING
    assert result["energy_electrical_raw"].phys_value == 100
    assert result["energy_electrical_hour"].phys_value == 12
    assert result["energy_electrical_day"].phys_value == 34
    assert result["energy_electrical_hour_temporary"].phys_value == pytest.approx(
        1.2345
    )
    assert result["power_input"].phys_value == 21.0
    assert result["energy_electrical_day_temporary"].phys_value == pytest.approx(6.5536)
    assert result["energy_electrical_hour_average"].phys_value == pytest.approx(0.8595)
    assert result["energy_electrical_day_average"].phys_value == pytest.approx(12.3456)
    assert result["heat_pump_meter_pulse_count"].phys_value == 32768
    assert result["heat_pump_meter_constant_code"].phys_value == 16
    assert result["heat_pump_current"].phys_value == pytest.approx(12.3)
    assert result["auxiliary_heat_generator_mains_voltage"].phys_value == 230.0


@pytest.mark.parametrize(
    ("raw_data", "expected"),
    [
        ({5155: "0000"}, DeviceValue("bypass_position", 0, "0000")),
        ({5155: "002D"}, DeviceValue("bypass_position", 45, "002D")),
        ({5155: "0064"}, DeviceValue("bypass_position", 100, "0064")),
        ({}, None),
    ],
    ids=["closed", "partially-open", "fully-open", "not-reported"],
)
def test_decode_bypass_position(
    raw_data: dict[int, str], expected: DeviceValue | None
) -> None:
    """Decode SMT percentage_t without confusing zero with a missing value."""
    result = _coordinator()._decode_device_values(raw_data, ModelType.WKF_120_F)

    assert result.get("bypass_position") == expected


def test_decode_device_values_ignores_unknown_values() -> None:
    """Test unknown response IDs are ignored."""
    coordinator = _coordinator()

    result = coordinator._decode_device_values({9999: "0001"}, ModelType.WKF_120_F)

    assert result == {}


@pytest.mark.asyncio
async def test_async_read_raw_pump_data() -> None:
    """Test successful raw data retrieval and response flattening."""
    coordinator = _coordinator()
    response = MagicMock()
    response.json.return_value = {
        "SMT_VERSION": "4.25",
        "values": {
            "5700": "123456789",
            "5320": "0002",
        },
    }
    response.raise_for_status.return_value = None

    session = MagicMock()
    session.post = AsyncMock(return_value=response)
    coordinator._session = session

    result = await coordinator._async_read_raw_pump_data([5700, 5320])

    assert result == {5700: "123456789", 5320: "0002"}
    assert coordinator._firmware == "4.25"
    session.post.assert_awaited_once_with(
        coordinator._url,
        json={
            "SMT_ID": "0" * 16,
            "query_list": [5700, 5320],
        },
        timeout=15,
    )


@pytest.mark.asyncio
async def test_async_read_raw_pump_data_without_session() -> None:
    """Test that a missing session returns None."""
    coordinator = _coordinator()

    assert await coordinator._async_read_raw_pump_data([5320]) is None


@pytest.mark.asyncio
async def test_async_read_raw_pump_data_without_queries() -> None:
    """Test that an empty query list returns None."""
    coordinator = _coordinator()
    coordinator._session = MagicMock()

    assert await coordinator._async_read_raw_pump_data([]) is None
    coordinator._session.post.assert_not_called()


@pytest.mark.asyncio
async def test_async_read_raw_pump_data_http_error() -> None:
    """Test HTTP errors are converted to a None result."""
    coordinator = _coordinator()
    response = MagicMock()
    response.raise_for_status.side_effect = HTTPStatusError("boom")

    session = MagicMock()
    session.post = AsyncMock(return_value=response)
    coordinator._session = session

    assert await coordinator._async_read_raw_pump_data([5320]) is None


@pytest.mark.asyncio
async def test_async_read_raw_pump_data_requires_requested_value_by_default() -> None:
    """A readback without the requested register still fails."""
    coordinator = _coordinator()
    response = MagicMock()
    response.json.return_value = {"values": {}}
    coordinator._session = MagicMock(post=AsyncMock(return_value=response))

    assert await coordinator._async_read_raw_pump_data([5320]) is None


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("values_by_chunk", "expected", "requested_chunks"),
    [
        pytest.param(
            [{"5034": "0000"}, {}, {"5581": "00E1"}],
            {5034: "0000", 5581: "00E1"},
            3,
            id="empty-middle-chunk",
        ),
        pytest.param(
            [{}, {"5039": None}, {"5581": ""}],
            None,
            3,
            id="all-chunks-missing-values",
        ),
        pytest.param(
            [{"5034": "0000"}, None, {"5581": "00E1"}],
            None,
            2,
            id="invalid-values-field",
        ),
    ],
)
async def test_chunked_poll_handles_empty_register_blocks(
    values_by_chunk: list[dict[str, str | None] | None],
    expected: dict[int, str] | None,
    requested_chunks: int,
) -> None:
    """Keep reading after an empty response with a valid structure."""
    coordinator = _coordinator()
    responses = []
    for values in values_by_chunk:
        response = MagicMock()
        response.json.return_value = {"values": values}
        responses.append(response)
    post = AsyncMock(side_effect=responses)
    coordinator._session = MagicMock(post=post)

    result = await coordinator.async_real_all_raw_pump_data(
        [5034, 5039, 5581], chunk_size=1
    )

    assert result == expected
    assert post.await_count == requested_chunks


@pytest.mark.asyncio
async def test_async_write_raw_pump_data() -> None:
    """Test successful raw data writing."""
    coordinator = _coordinator()
    response = MagicMock()
    response.raise_for_status.return_value = None
    response.json.return_value = {"values": {"5320": "0002"}}

    session = MagicMock()
    session.post = AsyncMock(return_value=response)
    coordinator._session = session

    result = await coordinator._async_write_raw_pump_data(
        5320,
        {"5320": "0002"},
    )

    assert result == {"5320": "0002"}
    session.post.assert_awaited_once_with(
        coordinator._url,
        json={
            "SMT_ID": "0" * 16,
            "query_list": [5320],
            "values": {"5320": "0002"},
        },
        timeout=15,
    )


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("written", "readback", "translation_key", "placeholders"),
    [
        pytest.param(
            False,
            None,
            "write_failed",
            {"register_id": "1082", "key": "set_water_temp_req"},
            id="write-failed",
        ),
        pytest.param(
            True,
            None,
            "readback_missing",
            {"register_id": "1082"},
            id="missing-readback",
        ),
        pytest.param(
            True,
            "ZZ",
            "readback_invalid",
            {"register_id": "1082", "value": "ZZ"},
            id="invalid-readback",
        ),
        pytest.param(
            True,
            "0000",
            "readback_mismatch",
            {
                "register_id": "1082",
                "key": "set_water_temp_req",
                "requested": "40.0",
                "actual": "0.0",
            },
            id="different-readback",
        ),
    ],
)
async def test_write_failures_are_translatable(
    monkeypatch: pytest.MonkeyPatch,
    written: bool,
    readback: str | None,
    translation_key: str,
    placeholders: dict[str, str],
) -> None:
    """Report localized action errors and publish only verified values."""
    coordinator = _coordinator()
    coordinator.data = {}
    definition = NUMBERS[1]
    coordinator._async_write_raw_pump_data = AsyncMock(
        return_value={"1082": "0190"} if written else None
    )
    coordinator._async_read_raw_pump_data = AsyncMock(
        return_value={1082: readback} if readback is not None else None
    )
    monkeypatch.setattr(
        "custom_components.remko_http.coordinator.SLEEP_TIME_AFTER_SET_REQ", 0
    )

    with pytest.raises(HomeAssistantError) as error:
        await coordinator.async_write_to_pump(definition, 40.0)

    assert error.value.translation_domain == DOMAIN
    assert error.value.translation_key == translation_key
    assert error.value.translation_placeholders == placeholders
    assert coordinator.data == {}


@pytest.mark.asyncio
async def test_chunked_poll_holds_lock_for_complete_request() -> None:
    """A writer cannot run between chunks of one polling request."""
    coordinator = _coordinator()
    first_chunk_started = asyncio.Event()
    release_first_chunk = asyncio.Event()
    call_order: list[str] = []

    async def read_chunk(queries: list[int], *, allow_empty: bool) -> dict[int, str]:
        assert allow_empty
        call_order.append(f"read-{queries[0]}")
        if queries == [1]:
            first_chunk_started.set()
            await release_first_chunk.wait()
        return {query: "0001" for query in queries}

    async def competing_writer() -> None:
        async with coordinator._lock:
            call_order.append("write")

    coordinator._async_read_raw_pump_data = read_chunk
    poll_task = asyncio.create_task(
        coordinator.async_real_all_raw_pump_data([1, 2], chunk_size=1)
    )
    await first_chunk_started.wait()
    writer_task = asyncio.create_task(competing_writer())
    await asyncio.sleep(0)

    assert call_order == ["read-1"]

    release_first_chunk.set()
    assert await poll_task == {1: "0001", 2: "0001"}
    await writer_task
    assert call_order == ["read-1", "read-2", "write"]


@pytest.mark.asyncio
async def test_write_holds_lock_through_readback(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A poll cannot run between a write and its verification read."""
    coordinator = _coordinator()
    coordinator.data = {}
    write_started = asyncio.Event()
    release_write = asyncio.Event()
    competitor_acquired = asyncio.Event()
    written_value: str | None = None
    call_order: list[str] = []

    async def write_value(_remko_id: int, values: dict[str, str]) -> dict[str, str]:
        nonlocal written_value
        call_order.append("write")
        written_value = next(iter(values.values()))
        write_started.set()
        await release_write.wait()
        return values

    async def read_value(queries: list[int]) -> dict[int, str]:
        call_order.append("readback")
        assert written_value is not None
        return {queries[0]: written_value}

    async def competing_poll() -> None:
        async with coordinator._lock:
            call_order.append("poll")
            competitor_acquired.set()

    coordinator._async_write_raw_pump_data = write_value
    coordinator._async_read_raw_pump_data = read_value
    monkeypatch.setattr(
        "custom_components.remko_http.coordinator.SLEEP_TIME_AFTER_SET_REQ", 0
    )

    write_task = asyncio.create_task(coordinator.async_write_to_pump(NUMBERS[1], 40.0))
    await asyncio.wait_for(write_started.wait(), timeout=1)
    poll_task = asyncio.create_task(competing_poll())
    await asyncio.sleep(0)

    assert not competitor_acquired.is_set()

    release_write.set()
    await asyncio.wait_for(write_task, timeout=1)
    await asyncio.wait_for(poll_task, timeout=1)
    assert call_order == ["write", "readback", "poll"]


def test_energy_calculation_initializes_from_raw_energy() -> None:
    """Test the calculated energy sensor is seeded from the device value."""
    coordinator = _coordinator()
    now = datetime(2026, 9, 8, 12, 0, tzinfo=UTC)

    result = coordinator._energy_calculation(
        {
            "energy_electrical_raw": DeviceValue(
                "energy_electrical_raw",
                phys_value=12.5,
                raw_value="0000000C",
            ),
            "power": DeviceValue("power", phys_value=200, raw_value="0002"),
        },
        now,
    )

    assert result["energy_electrical"].key == "energy_electrical"
    assert result["energy_electrical"].phys_value == 12.5
    assert result["energy_electrical"].raw_value is None


def test_energy_calculation_uses_available_stored_energy_negative_energy_diff() -> None:
    """Test a stored energy value is preferred over the raw device counter."""
    coordinator = _coordinator()
    coordinator._last_stored_energies = CoordinatorSnapshot(
        data={
            "energy_electrical": DeviceValue(
                "energy_electrical",
                phys_value=42.0,
            )
        },
        timestamp=datetime(2026, 9, 8, 11, 0, tzinfo=UTC),
    )

    result = coordinator._energy_calculation(
        {
            "energy_electrical_raw": DeviceValue(
                "energy_electrical_raw",
                phys_value=12.5,
            ),
            "power": DeviceValue("power", phys_value=200),
        },
        datetime(2026, 9, 8, 12, 0, tzinfo=UTC),
    )

    assert result["energy_electrical"].phys_value == 42.0


def test_energy_calculation_uses_device_value_large_positive_energy_diff() -> None:
    """Initialize from a higher device counter when the stored value is old."""
    coordinator = _coordinator()
    coordinator._last_stored_energies = CoordinatorSnapshot(
        data={
            "energy_electrical": DeviceValue(
                "energy_electrical",
                phys_value=42.0,
            )
        },
        timestamp=datetime(2026, 9, 8, 11, 0, 0, tzinfo=UTC),
    )

    timestamp = datetime(2026, 9, 8, 12, 0, tzinfo=UTC)
    assert coordinator._last_snapshot is None

    result = coordinator._energy_calculation(
        {
            "energy_electrical_raw": DeviceValue(
                "energy_electrical_raw",
                phys_value=50.0,
            ),
            "power": DeviceValue("power", phys_value=200),
        },
        timestamp,
    )

    assert result["energy_electrical"].phys_value == 50.0
    assert result["energy_electrical"].key == "energy_electrical"
    assert result["energy_electrical"].raw_value is None


def test_energy_calculation_uses_stored_value_with_lower_device_value() -> None:
    """Test a stored energy value is preferred over the raw device counter."""
    coordinator = _coordinator()
    coordinator._last_stored_energies = CoordinatorSnapshot(
        data={
            "energy_electrical": DeviceValue(
                "energy_electrical",
                phys_value=42.0,
            )
        },
        timestamp=datetime(2026, 9, 8, 11, 0, 0, tzinfo=UTC),
    )

    timestamp = datetime(2026, 9, 8, 12, 0, tzinfo=UTC)
    result = coordinator._energy_calculation(
        {
            "energy_electrical_raw": DeviceValue(
                "energy_electrical_raw",
                phys_value=20.0,
            ),
            "power": DeviceValue("power", phys_value=200),
        },
        timestamp + timedelta(seconds=81),
    )

    assert result["energy_electrical"].phys_value == 42.0


def test_energy_calculation_integrates_power_with_trapezoid() -> None:
    """Test power is integrated with the trapezoidal rule."""
    coordinator = _coordinator()
    timestamp = datetime(2026, 9, 8, 12, 0, tzinfo=UTC)
    coordinator._last_stored_energies = CoordinatorSnapshot(
        data={
            "energy_electrical": DeviceValue(
                "energy_electrical",
                phys_value=10.0,
            )
        },
        timestamp=datetime(2026, 9, 8, 12, 0, tzinfo=UTC),
    )
    coordinator._last_snapshot = CoordinatorSnapshot(
        data={
            "energy_electrical": DeviceValue(
                "energy_electrical",
                phys_value=10.0,
            ),
            "power": DeviceValue("power", phys_value=100),
        },
        timestamp=timestamp,
    )

    result = coordinator._energy_calculation(
        {"power": DeviceValue("power", phys_value=10000)},
        timestamp + timedelta(seconds=20),
    )

    expected = 10.0 + ((100 + 10000) / 2) * (20 / 3600) / 1000
    assert result["energy_electrical"].phys_value == pytest.approx(expected)


def test_energy_calculation_skips_large_time_gap() -> None:
    """Test a large polling gap does not create a false energy spike."""
    coordinator = _coordinator()
    timestamp = datetime(2026, 9, 8, 12, 0, tzinfo=UTC)
    coordinator._last_stored_energies = CoordinatorSnapshot(
        data={
            "energy_electrical": DeviceValue(
                "energy_electrical",
                phys_value=10.0,
            )
        },
        timestamp=datetime(2026, 9, 8, 12, 0, tzinfo=UTC),
    )
    coordinator._last_snapshot = CoordinatorSnapshot(
        data={
            "energy_electrical": DeviceValue("energy_electrical", phys_value=10.0),
            "power": DeviceValue("power", phys_value=100),
        },
        timestamp=timestamp,
    )

    result = coordinator._energy_calculation(
        {"power": DeviceValue("power", phys_value=200)},
        timestamp + timedelta(seconds=81),
    )
    assert result["energy_electrical"].phys_value == 10.0


# def test_long_gap_recovers_plausible_device_counter_increase() -> None:
#     """Energy accumulated during a long polling gap must not disappear."""
#     coordinator = _coordinator()
#     timestamp = datetime(2026, 9, 11, 12, 0, tzinfo=UTC)
#     coordinator._last_snapshot = CoordinatorSnapshot(
#         {
#             "energy_electrical": DeviceValue("energy_electrical", 100.3),
#             "energy_electrical_raw": DeviceValue("energy_electrical_raw", 100.0),
#             "power": DeviceValue("power", 2000),
#         },
#         timestamp,
#     )

#     result = coordinator._energy_calculation(
#         {
#             "energy_electrical_raw": DeviceValue("energy_electrical_raw", 102.0),
#             "power": DeviceValue("power", 2000),
#         },
#         timestamp + timedelta(hours=1),
#     )

#     assert result["energy_electrical"].phys_value == pytest.approx(102.3)


@pytest.mark.parametrize(
    "raw_after_gap", [1.0, 10_000.0], ids=["reset", "implausible_jump"]
)
def test_long_gap_rejects_unusable_device_delta(raw_after_gap: float) -> None:
    """A reset or implausible device jump must not alter calculated energy."""
    coordinator = _coordinator()
    timestamp = datetime(2026, 9, 11, 12, 0, tzinfo=UTC)
    coordinator._last_snapshot = CoordinatorSnapshot(
        {
            "energy_electrical": DeviceValue("energy_electrical", 100.3),
            "energy_electrical_raw": DeviceValue("energy_electrical_raw", 100.0),
            "power": DeviceValue("power", 2000),
        },
        timestamp,
    )
    data = {
        "energy_electrical_raw": DeviceValue("energy_electrical_raw", raw_after_gap),
        "power": DeviceValue("power", 2000),
    }

    result = coordinator._energy_calculation(data, timestamp + timedelta(hours=1))

    assert result["energy_electrical"].phys_value == pytest.approx(100.3)


@pytest.mark.parametrize("time_diff", [-20, 0], ids=["negative", "zero"])
def test_energy_calculation_skips_non_positive_time_delta(time_diff: int) -> None:
    """Test zero and negative time deltas do not change energy."""
    coordinator = _coordinator()
    timestamp = datetime(2026, 9, 8, 12, 0, tzinfo=UTC)
    coordinator._last_stored_energies = CoordinatorSnapshot(
        data={
            "energy_electrical": DeviceValue(
                "energy_electrical",
                phys_value=10.0,
            )
        },
        timestamp=datetime(2026, 9, 8, 12, 0, tzinfo=UTC),
    )
    coordinator._last_snapshot = CoordinatorSnapshot(
        data={
            "energy_electrical": DeviceValue("energy_electrical", phys_value=10.0),
            "power": DeviceValue("power", phys_value=100),
        },
        timestamp=timestamp,
    )

    result = coordinator._energy_calculation(
        {"power": DeviceValue("power", phys_value=200)},
        timestamp + timedelta(seconds=time_diff),
    )

    assert result["energy_electrical"].phys_value == 10.0


def test_energy_calculation_continues_before_first_storage_flush() -> None:
    """Accumulate consecutive power samples even with no persisted energy."""
    coordinator = _coordinator()
    timestamp = datetime(2026, 9, 11, 12, 0, tzinfo=UTC)
    data = {
        "energy_electrical_raw": DeviceValue("energy_electrical_raw", 100.0),
        "power": DeviceValue("power", 3600),
    }

    # Keep the device counter unchanged: only integration can increase energy.
    for seconds, expected in ((0, 100.0), (20, 100.02), (40, 100.04)):
        now = timestamp + timedelta(seconds=seconds)
        result = coordinator._energy_calculation(data, now)
        assert result["energy_electrical"].phys_value == pytest.approx(expected)
        coordinator._last_snapshot = CoordinatorSnapshot(result, now)

    assert coordinator._last_stored_energies.data == {}


@pytest.mark.parametrize("stored_is_null", [False, True], ids=["missing", "null"])
@pytest.mark.asyncio
async def test_async_update_saves_first_valid_energy_immediately(
    monkeypatch: pytest.MonkeyPatch, stored_is_null: bool
) -> None:
    """Persist the first valid energy once, before the periodic timer fires."""
    coordinator = _coordinator()
    coordinator.hass = MagicMock()
    coordinator._store = MagicMock()
    coordinator._store.async_save = AsyncMock()
    coordinator._storage_dirty = False
    coordinator._unsub_storage = None
    if stored_is_null:
        coordinator._last_stored_energies = CoordinatorSnapshot(
            {"energy_electrical": DeviceValue("energy_electrical", None)}, None
        )

    coordinator._async_read_raw_pump_data = AsyncMock(
        return_value={5105: "00000064", 5320: "0024"}
    )
    timestamp = datetime(2026, 9, 11, 12, 0, tzinfo=UTC)
    now = MagicMock(return_value=timestamp)
    monkeypatch.setattr(dt_util, "now", now)

    # Exercise decoding, calculation and the real storage flush together.
    result = await coordinator._async_update_data()

    assert result["energy_electrical"].phys_value == 100.0
    coordinator._store.async_save.assert_awaited_once()
    saved = coordinator._store.async_save.await_args.args[0]
    assert saved["timestamp"] == timestamp.isoformat()
    assert saved["energy_electrical"] == {
        "key": "energy_electrical",
        "phys_value": 100.0,
        "raw_value": None,
    }
    assert (
        coordinator._last_stored_energies.data["energy_electrical"].phys_value == 100.0
    )
    assert coordinator._storage_dirty is False

    # Later polls accumulate energy but leave persistence to the timer.
    now.return_value = timestamp + timedelta(seconds=20)
    result = await coordinator._async_update_data()

    assert result["energy_electrical"].phys_value == pytest.approx(100.02)
    assert coordinator._store.async_save.await_count == 1
    assert coordinator._storage_dirty is True


# @pytest.mark.asyncio
# async def test_async_update_preserves_zero_stored_energy(
#     monkeypatch: pytest.MonkeyPatch,
# ) -> None:
#     """Zero is a valid stored counter, not a reason to reseed or save immediately."""
#     coordinator = _coordinator()
#     timestamp = datetime(2026, 9, 11, 12, 0, tzinfo=UTC)
#     coordinator.hass = MagicMock()
#     coordinator._store = MagicMock()
#     coordinator._store.async_save = AsyncMock()
#     coordinator._storage_dirty = False
#     coordinator._unsub_storage = None
#     coordinator._last_stored_energies = CoordinatorSnapshot(
#         {"energy_electrical": DeviceValue("energy_electrical", 0.0)}, timestamp
#     )
#     coordinator._async_read_raw_pump_data = AsyncMock(
#         return_value={5105: "00000064", 5320: "0024"}
#     )
#     now = MagicMock(return_value=timestamp)
#     monkeypatch.setattr(dt_util, "now", now)

#     result = await coordinator._async_update_data()
#     assert result["energy_electrical"].phys_value == 0.0
#     coordinator._store.async_save.assert_not_awaited()

#     now.return_value = timestamp + timedelta(seconds=20)
#     result = await coordinator._async_update_data()
#     assert result["energy_electrical"].phys_value == pytest.approx(0.02)
#     coordinator._store.async_save.assert_not_awaited()


@pytest.mark.parametrize("device_is_null", [False, True], ids=["missing", "null"])
def test_energy_calculation_initializes_when_device_energy_arrives(
    device_is_null: bool,
) -> None:
    """Wait for a usable initial counter, then resume normal accumulation."""
    coordinator = _coordinator()
    timestamp = datetime(2026, 9, 11, 12, 0, tzinfo=UTC)
    data = {"power": DeviceValue("power", 3600)}
    if device_is_null:
        data["energy_electrical_raw"] = DeviceValue("energy_electrical_raw", None)

    result = coordinator._energy_calculation(data, timestamp)
    assert "energy_electrical" not in result
    coordinator._last_snapshot = CoordinatorSnapshot(result, timestamp)

    data["energy_electrical_raw"] = DeviceValue("energy_electrical_raw", 100.0)
    for seconds, expected in ((20, 100.0), (40, 100.02)):
        now = timestamp + timedelta(seconds=seconds)
        result = coordinator._energy_calculation(data, now)
        assert result["energy_electrical"].phys_value == pytest.approx(expected)
        coordinator._last_snapshot = CoordinatorSnapshot(result, now)


@pytest.mark.parametrize("power_is_null", [False, True], ids=["missing", "null"])
def test_energy_calculation_preserves_energy_through_power_gap(
    power_is_null: bool,
) -> None:
    """Keep energy through a gap and integrate only consecutive valid samples."""
    coordinator = _coordinator()
    timestamp = datetime(2026, 9, 11, 12, 0, tzinfo=UTC)
    complete = {
        "energy_electrical_raw": DeviceValue("energy_electrical_raw", 100.0),
        "power": DeviceValue("power", 3600),
    }
    incomplete = {"energy_electrical_raw": DeviceValue("energy_electrical_raw", 100.0)}
    if power_is_null:
        incomplete["power"] = DeviceValue("power", None)

    for seconds, data, expected in (
        (0, complete, 100.0),
        (20, complete, 100.02),
        (40, incomplete, 100.02),
        (60, complete, 100.02),
        (80, complete, 100.04),
    ):
        now = timestamp + timedelta(seconds=seconds)
        result = coordinator._energy_calculation(data, now)
        assert result["energy_electrical"].phys_value == pytest.approx(expected)
        coordinator._last_snapshot = CoordinatorSnapshot(result, now)


@pytest.mark.parametrize("device_is_null", [False, True], ids=["missing", "null"])
def test_energy_calculation_restores_without_device_counter(
    device_is_null: bool,
) -> None:
    """A stored counter remains usable when the device provides only power."""
    coordinator = _coordinator()
    timestamp = datetime(2026, 9, 11, 12, 0, tzinfo=UTC)
    coordinator._last_stored_energies = CoordinatorSnapshot(
        {"energy_electrical": DeviceValue("energy_electrical", 42.0)},
        timestamp - timedelta(hours=1),
    )
    data = {"power": DeviceValue("power", 3600)}
    if device_is_null:
        data["energy_electrical_raw"] = DeviceValue("energy_electrical_raw", None)

    for seconds, expected in ((0, 42.0), (20, 42.02)):
        now = timestamp + timedelta(seconds=seconds)
        result = coordinator._energy_calculation(data, now)
        assert result["energy_electrical"].phys_value == pytest.approx(expected)
        coordinator._last_snapshot = CoordinatorSnapshot(result, now)


@pytest.mark.asyncio
async def test_restart_recovers_energy_since_last_save_from_device_counter() -> None:
    """Use the saved raw counter to recover energy lost before a restart."""
    coordinator = RemkoCoordinator(MagicMock(), _config_entry())
    stored_at = datetime(2026, 9, 11, 12, 0, tzinfo=UTC)
    coordinator._store.async_load = AsyncMock(
        return_value={
            "timestamp": stored_at.isoformat(),
            "energy_electrical": {
                "key": "energy_electrical",
                "phys_value": 100.3,
                "raw_value": None,
            },
            "energy_electrical_raw": {
                "key": "energy_electrical_raw",
                "phys_value": 100.0,
                "raw_value": "00000064",
            },
        }
    )
    await coordinator.async_load_storage()

    result = coordinator._energy_calculation(
        {
            "energy_electrical_raw": DeviceValue("energy_electrical_raw", 102.0),
            "power": DeviceValue("power", 2000),
        },
        stored_at + timedelta(hours=1),
    )

    assert result["energy_electrical"].phys_value == pytest.approx(102.3)


# @pytest.mark.asyncio
# async def test_restart_never_restores_below_last_ha_energy_state() -> None:
#     """A stale disk value must not make a total_increasing sensor fall."""
#     hass = MagicMock()
#     hass.states.get.return_value = SimpleNamespace(state="100.04")
#     coordinator = RemkoCoordinator(hass, _config_entry())
#     stored_at = datetime(2026, 9, 11, 12, 0, tzinfo=UTC)
#     coordinator._store.async_load = AsyncMock(
#         return_value={
#             "timestamp": stored_at.isoformat(),
#             "energy_electrical": {
#                 "key": "energy_electrical",
#                 "phys_value": 100.0,
#                 "raw_value": None,
#             },
#         }
#     )
#     await coordinator.async_load_storage()

#     result = coordinator._energy_calculation(
#         {
#             "energy_electrical_raw": DeviceValue("energy_electrical_raw", 100.0),
#             "power": DeviceValue("power", 0),
#         },
#         stored_at + timedelta(minutes=2),
#     )

#     assert result["energy_electrical"].phys_value >= 100.04


@pytest.mark.parametrize("source", ["device", "storage", "snapshot"])
def test_energy_calculation_does_not_mutate_inputs(source: str) -> None:
    """Results must not modify or share mutable values with their inputs."""
    coordinator = _coordinator()
    timestamp = datetime(2026, 9, 11, 12, 0, tzinfo=UTC)
    data = {
        "energy_electrical_raw": DeviceValue(
            "energy_electrical_raw", 100.0, "00000064"
        ),
        "power": DeviceValue("power", 3600, "0024"),
    }
    if source in ("storage", "snapshot"):
        coordinator._last_stored_energies = CoordinatorSnapshot(
            {"energy_electrical": DeviceValue("energy_electrical", 42.0)}, timestamp
        )
    if source == "snapshot":
        coordinator._last_snapshot = CoordinatorSnapshot(
            {
                "energy_electrical": DeviceValue("energy_electrical", 50.0),
                "power": DeviceValue("power", 3600),
            },
            timestamp - timedelta(seconds=20),
        )

    original_data = deepcopy(data)
    original_stored = deepcopy(coordinator._last_stored_energies)
    original_previous = deepcopy(coordinator._last_snapshot)
    result = coordinator._energy_calculation(data, timestamp)

    expected = {"device": 100.0, "storage": 42.0, "snapshot": 50.02}[source]
    assert result["energy_electrical"].phys_value == pytest.approx(expected)
    assert data == original_data
    assert coordinator._last_stored_energies == original_stored
    assert coordinator._last_snapshot == original_previous

    # A later consumer changing the result must not affect either source.
    result["energy_electrical"].phys_value = -1
    result["power"].phys_value = -1
    result["energy_electrical_raw"].phys_value = -1
    assert data == original_data
    assert coordinator._last_stored_energies == original_stored
    assert coordinator._last_snapshot == original_previous


@pytest.mark.asyncio
async def test_storage_flush_persists_snapshot_and_clears_dirty_flag() -> None:
    """A successful flush persists a copy and marks storage as clean."""
    coordinator = _coordinator()
    coordinator._store = MagicMock()
    coordinator._store.async_save = AsyncMock()
    coordinator._storage_dirty = True
    timestamp = datetime(2026, 9, 11, 12, 0, tzinfo=UTC)
    coordinator._last_snapshot = CoordinatorSnapshot(
        {
            "energy_electrical": DeviceValue("energy_electrical", 42.5),
            "power": DeviceValue("power", 1200),
        },
        timestamp,
    )

    await coordinator._async_storage_flush(timestamp)

    coordinator._store.async_save.assert_awaited_once_with(
        {
            "timestamp": timestamp.isoformat(),
            "energy_electrical": {
                "key": "energy_electrical",
                "phys_value": 42.5,
                "raw_value": None,
            },
        }
    )
    assert set(coordinator._last_stored_energies.data) == {"energy_electrical"}
    assert coordinator._last_stored_energies.timestamp == timestamp
    assert coordinator._storage_dirty is False


@pytest.mark.asyncio
async def test_storage_flush_saves_raw_counter_with_calculated_energy() -> None:
    """A restart needs both counters from the same snapshot for recovery."""
    coordinator = _coordinator()
    coordinator._store = MagicMock()
    coordinator._store.async_save = AsyncMock()
    coordinator._storage_dirty = True
    timestamp = datetime(2026, 9, 11, 12, 0, tzinfo=UTC)
    coordinator._last_snapshot = CoordinatorSnapshot(
        {
            "energy_electrical": DeviceValue("energy_electrical", 100.3),
            "energy_electrical_raw": DeviceValue("energy_electrical_raw", 100.0),
        },
        timestamp,
    )

    await coordinator._async_storage_flush(timestamp)

    saved = coordinator._store.async_save.await_args.args[0]
    assert saved["energy_electrical"]["phys_value"] == pytest.approx(100.3)
    assert saved["energy_electrical_raw"]["phys_value"] == pytest.approx(100.0)


@pytest.mark.asyncio
async def test_storage_flush_keeps_new_snapshot_dirty_during_save() -> None:
    """A poll during disk I/O must leave the newer energy value pending."""
    coordinator = RemkoCoordinator(MagicMock(), _config_entry())
    coordinator._storage_dirty = True
    timestamp = datetime(2026, 9, 11, 12, 0, tzinfo=UTC)
    coordinator._last_snapshot = CoordinatorSnapshot(
        {"energy_electrical": DeviceValue("energy_electrical", 42.0)}, timestamp
    )
    save_started = asyncio.Event()
    finish_save = asyncio.Event()
    saved: list[dict] = []

    async def save(data: dict) -> None:
        saved.append(data)
        if len(saved) == 1:
            save_started.set()
            await finish_save.wait()

    coordinator._store.async_save = save
    flush = asyncio.create_task(coordinator._async_storage_flush(timestamp))
    try:
        await asyncio.wait_for(save_started.wait(), timeout=1)
        coordinator._last_snapshot = CoordinatorSnapshot(
            {"energy_electrical": DeviceValue("energy_electrical", 42.1)},
            timestamp + timedelta(seconds=20),
        )
        coordinator._storage_dirty = True
    finally:
        finish_save.set()
        await flush

    assert saved[0]["energy_electrical"]["phys_value"] == 42.0
    assert coordinator._storage_dirty is True

    await coordinator._async_storage_flush(timestamp + timedelta(seconds=20))
    assert saved[1]["energy_electrical"]["phys_value"] == 42.1
    assert coordinator._storage_dirty is False


@pytest.mark.asyncio
async def test_storage_flush_does_nothing_when_clean_or_without_snapshot() -> None:
    """Avoid unnecessary writes until dirty data and a snapshot both exist."""
    coordinator = _coordinator()
    coordinator._store = MagicMock()
    coordinator._store.async_save = AsyncMock()
    coordinator._storage_dirty = False

    await coordinator._async_storage_flush(datetime.now(UTC))
    coordinator._storage_dirty = True
    await coordinator._async_storage_flush(datetime.now(UTC))

    coordinator._store.async_save.assert_not_awaited()
    assert coordinator._storage_dirty is True


@pytest.mark.asyncio
async def test_storage_flush_keeps_dirty_flag_when_save_fails() -> None:
    """A failed disk write remains pending for a later retry."""
    coordinator = _coordinator()
    coordinator._store = MagicMock()
    coordinator._store.async_save = AsyncMock(side_effect=OSError("disk full"))
    coordinator._storage_dirty = True
    timestamp = datetime(2026, 9, 11, 12, 0, tzinfo=UTC)
    coordinator._last_snapshot = CoordinatorSnapshot(
        {"energy_electrical": DeviceValue("energy_electrical", 42.5)}, timestamp
    )

    with pytest.raises(OSError, match="disk full"):
        await coordinator._async_storage_flush(timestamp)

    assert coordinator._storage_dirty is True


@pytest.mark.asyncio
async def test_load_storage_restores_energy_and_timestamp() -> None:
    """Stored JSON data is reconstructed as a coordinator snapshot."""
    coordinator = _coordinator()
    timestamp = datetime(2026, 9, 11, 12, 0, tzinfo=UTC)
    coordinator._store = MagicMock()
    coordinator._store.async_load = AsyncMock(
        return_value={
            "timestamp": timestamp.isoformat(),
            "energy_electrical": {
                "key": "energy_electrical",
                "phys_value": 12.5,
                "raw_value": None,
            },
        }
    )

    await coordinator.async_load_storage()

    assert coordinator._last_stored_energies == CoordinatorSnapshot(
        {"energy_electrical": DeviceValue("energy_electrical", 12.5)}, timestamp
    )


@pytest.mark.asyncio
async def test_update_registers_storage_timer_only_once(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Repeated updates share one periodic storage callback."""
    coordinator = _coordinator()
    coordinator.hass = MagicMock()
    coordinator._store = MagicMock()
    coordinator._store.async_save = AsyncMock()
    coordinator._storage_dirty = False
    coordinator._unsub_storage = None
    coordinator._last_stored_energies = CoordinatorSnapshot(
        {"energy_electrical": DeviceValue("energy_electrical", 10.0)},
        datetime(2026, 9, 11, 12, 0, tzinfo=UTC),
    )
    coordinator._async_read_raw_pump_data = AsyncMock(
        return_value={5105: "0000000A", 5320: "0001"}
    )
    unsubscribe = MagicMock()
    track = MagicMock(return_value=unsubscribe)
    monkeypatch.setattr(
        "custom_components.remko_http.coordinator.async_track_time_interval", track
    )

    await coordinator._async_update_data()
    await coordinator._async_update_data()

    track.assert_called_once()
    assert coordinator._unsub_storage is unsubscribe


@pytest.mark.asyncio
async def test_shutdown_cancels_timer_and_flushes_dirty_energy() -> None:
    """Unload cancels the timer and persists the latest pending energy."""
    coordinator = _coordinator()
    coordinator._unsub_storage = MagicMock()
    coordinator._storage_dirty = True
    coordinator._async_storage_flush = AsyncMock()

    await coordinator.async_client_shutdown()

    coordinator._async_storage_flush.assert_awaited_once()
    assert coordinator._unsub_storage is None
