"""Tests for the Remko coordinator."""

import asyncio
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, call

from httpx import HTTPStatusError, RequestError
import pytest

from custom_components.remko_http.const import DOMAIN, NUMBERS
from custom_components.remko_http.coordinator import RemkoCoordinator
from custom_components.remko_http.energy import calculate_energy
from custom_components.remko_http.remko_enums import (
    CoordinatorSnapshot,
    DeviceValue,
    EnergyDiagnostics,
    EnergyReference,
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
    coordinator._diagnostics_store = MagicMock(
        async_load=AsyncMock(return_value=None), async_save=AsyncMock()
    )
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


def test_energy_and_diagnostics_have_distinct_storage_keys(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Keep the old energy file and use an independently versioned diagnostics file."""
    hass = MagicMock()
    stores = MagicMock()
    monkeypatch.setattr("custom_components.remko_http.coordinator.Store", stores)

    RemkoCoordinator(hass, _config_entry())

    assert stores.call_args_list == [
        call(hass, 1, "remko_http.energy_values", atomic_writes=True),
        call(hass, 1, "remko_http.energy_diagnostics", atomic_writes=True),
    ]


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


@pytest.mark.parametrize("stored_is_null", [False, True], ids=["missing", "null"])
@pytest.mark.asyncio
async def test_async_update_saves_first_valid_energy_immediately(
    monkeypatch: pytest.MonkeyPatch, stored_is_null: bool
) -> None:
    """Persist the first valid energy once, before the periodic timer fires."""
    # Beim Start fehlt der gespeicherte Energiewert oder ist None.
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

    # Der erste Geräteabruf liefert 100 kWh und 3600 W.
    # Der initialisierte Zähler muss sofort gespeichert werden.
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

    # Nach 20 s kommen 0,02 kWh hinzu, gespeichert wird erst beim nächsten Timer.
    now.return_value = timestamp + timedelta(seconds=20)
    result = await coordinator._async_update_data()

    assert result["energy_electrical"].phys_value == pytest.approx(100.02)
    assert coordinator._store.async_save.await_count == 1
    assert coordinator._storage_dirty is True


@pytest.mark.parametrize(
    ("stored_device_counter", "device_counter", "expected"),
    [
        pytest.param(100, 100, 100.3, id="unchanged"),
        pytest.param(100, 102, 102.3, id="plausible-increase"),
        pytest.param(100, 1, 100.3, id="device-reset"),
        pytest.param(100, 10000, 100.3, id="implausible-increase"),
        pytest.param(None, 104, 100.3, id="missing-stored-device"),
        pytest.param(None, 10000, 100.3, id="missing-stored-device-large-increase"),
    ],
)
@pytest.mark.asyncio
async def test_restart_restores_saved_energy(
    monkeypatch: pytest.MonkeyPatch,
    stored_device_counter: int | None,
    device_counter: int,
    expected: float,
) -> None:
    """Restore saved energy and recover a plausible counter difference once."""
    # Vor dem Neustart wurden 100,3 kWh berechnete Energie gespeichert.
    # Je nach Testfall ist der gespeicherte Gerätezähler vorhanden oder fehlt.
    coordinator = RemkoCoordinator(MagicMock(), _config_entry())
    stored_at = datetime(2026, 9, 11, 12, 0, tzinfo=UTC)
    stored_data = {
        "timestamp": stored_at.isoformat(),
        "energy_electrical": {
            "key": "energy_electrical",
            "phys_value": 100.3,
            "raw_value": None,
        },
    }
    if stored_device_counter is not None:
        stored_data["energy_electrical_raw"] = {
            "key": "energy_electrical_raw",
            "phys_value": stored_device_counter,
            "raw_value": f"{stored_device_counter:08X}",
        }
    coordinator._store.async_load = AsyncMock(return_value=stored_data)
    coordinator._store.async_save = AsyncMock()
    coordinator._async_read_raw_pump_data = AsyncMock(
        return_value={5105: f"{device_counter:08X}", 5320: "0024"}
    )
    timestamp = stored_at + timedelta(hours=1)
    now = MagicMock(return_value=timestamp)
    monkeypatch.setattr(dt_util, "now", now)

    # Beim ersten Abruf nach einer Stunde wird eine plausible Differenz ergänzt.
    # Bei fehlendem Vergleichswert, Reset oder unplausiblem Anstieg bleiben 100,3 kWh.
    await coordinator.async_load_storage()

    result = await coordinator._async_update_data()

    assert result["energy_electrical"].phys_value == pytest.approx(expected)
    assert result["energy_electrical_raw"].phys_value == device_counter

    # Ein erstmals verfügbarer Gerätezähler wird zusammen mit der Energie gespeichert.
    if stored_device_counter is None:
        coordinator._store.async_save.assert_awaited_once()
        saved = coordinator._store.async_save.await_args.args[0]
        assert saved["energy_electrical"]["phys_value"] == pytest.approx(expected)
        assert saved["energy_electrical_raw"]["phys_value"] == device_counter
    else:
        coordinator._store.async_save.assert_not_awaited()

    # Der nächste Abruf addiert bei 3600 W und 20 s nur die neuen 0,02 kWh.
    # So wird geprüft, dass die wiederhergestellte Differenz nur einmal eingeht.
    now.return_value = timestamp + timedelta(seconds=20)
    result = await coordinator._async_update_data()

    assert result["energy_electrical"].phys_value == pytest.approx(expected + 0.02)
    expected_saves = 1 if stored_device_counter is None else 0
    assert coordinator._store.async_save.await_count == expected_saves


@pytest.mark.asyncio
async def test_storage_flush_persists_snapshot_and_clears_dirty_flag() -> None:
    """A successful flush persists a copy and marks storage as clean."""
    # Ein neuer Snapshot enthält Energie und Leistung, die Energie ist ungespeichert.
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

    # Gespeichert werden Zeitstempel und Energie, da die Leistung kein Speicherwert ist.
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
    # Beide Zähler stammen aus demselben Abruf und werden gemeinsam gespeichert.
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

    # Die beiden Zählerstände dienen beim nächsten Neustart als Referenz.
    saved = coordinator._store.async_save.await_args.args[0]
    assert saved["energy_electrical"]["phys_value"] == pytest.approx(100.3)
    assert saved["energy_electrical_raw"]["phys_value"] == pytest.approx(100.0)


@pytest.mark.asyncio
async def test_storage_flush_keeps_new_snapshot_dirty_during_save() -> None:
    """A poll during disk I/O must leave the newer energy value pending."""
    # Der erste Speichervorgang beginnt mit 42,0 kWh und wird künstlich angehalten.
    coordinator = RemkoCoordinator(MagicMock(), _config_entry())
    coordinator._storage_dirty = True
    timestamp = datetime(2026, 9, 11, 12, 0, tzinfo=UTC)
    coordinator._last_snapshot = CoordinatorSnapshot(
        {"energy_electrical": DeviceValue("energy_electrical", 42.0)},
        timestamp,
        EnergyDiagnostics(gap_count=1),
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
        # Während des Speicherns liefert der nächste Abruf bereits 42,1 kWh.
        coordinator._last_snapshot = CoordinatorSnapshot(
            {"energy_electrical": DeviceValue("energy_electrical", 42.1)},
            timestamp + timedelta(seconds=20),
            EnergyDiagnostics(gap_count=2),
        )
        coordinator._storage_dirty = True
    finally:
        finish_save.set()
        await flush

    # Der neuere Snapshot muss für den folgenden Speichervorgang vorgemerkt bleiben.
    assert saved[0]["energy_electrical"]["phys_value"] == 42.0
    assert coordinator._diagnostics_store.data["energy_snapshot"] == saved[0]
    assert coordinator._diagnostics_store.data["energy_diagnostics"]["gap_count"] == 1
    assert coordinator._storage_dirty is True

    await coordinator._async_storage_flush(timestamp + timedelta(seconds=20))
    assert saved[1]["energy_electrical"]["phys_value"] == 42.1
    assert coordinator._diagnostics_store.data["energy_snapshot"] == saved[1]
    assert coordinator._diagnostics_store.data["energy_diagnostics"]["gap_count"] == 2
    assert coordinator._storage_dirty is False


@pytest.mark.asyncio
async def test_storage_flush_does_nothing_when_clean_or_without_snapshot() -> None:
    """Avoid unnecessary writes until dirty data and a snapshot both exist."""
    # Es gibt zuerst keine Änderungen und anschließend noch keinen gültigen Snapshot.
    coordinator = _coordinator()
    coordinator._store = MagicMock()
    coordinator._store.async_save = AsyncMock()
    coordinator._storage_dirty = False

    await coordinator._async_storage_flush(datetime.now(UTC))
    coordinator._storage_dirty = True
    await coordinator._async_storage_flush(datetime.now(UTC))

    # In beiden Fällen darf kein Speichervorgang ausgelöst werden.
    coordinator._store.async_save.assert_not_awaited()
    assert coordinator._storage_dirty is True


@pytest.mark.asyncio
async def test_storage_flush_keeps_dirty_flag_when_save_fails() -> None:
    """A failed disk write remains pending for a later retry."""
    # Ein fehlgeschlagener Schreibvorgang wird durch einen vollen Datenträger simuliert.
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

    # Der Energiewert muss für einen späteren Speicherversuch vorgemerkt bleiben.
    assert coordinator._storage_dirty is True


@pytest.mark.asyncio
async def test_load_storage_restores_energy_and_timestamp() -> None:
    """Stored JSON data is reconstructed as a coordinator snapshot."""
    # Die gespeicherten JSON-Daten enthalten den Zählerwert und den ISO-Zeitstempel.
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

    # Beim Laden werden Messwert und Zeitstempel wieder zu einem Snapshot aufgebaut.
    assert coordinator._last_stored_energies == CoordinatorSnapshot(
        {"energy_electrical": DeviceValue("energy_electrical", 12.5)}, timestamp
    )


@pytest.mark.asyncio
async def test_storage_restores_diagnostic_reference_and_pending_gap(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Persist the diagnostic window with the same snapshot as the live counter."""
    coordinator = RemkoCoordinator(MagicMock(), _config_entry())
    coordinator._store.async_save = AsyncMock()
    coordinator._async_read_raw_pump_data = AsyncMock(
        return_value={5105: "00000064", 5320: "0024"}
    )
    timestamp = datetime(2026, 9, 11, 12, 0, tzinfo=UTC)
    now = MagicMock(return_value=timestamp)
    monkeypatch.setattr(dt_util, "now", now)
    await coordinator._async_update_data()

    now.return_value = timestamp + timedelta(seconds=20)
    coordinator._async_read_raw_pump_data.return_value[5105] = "00000065"
    await coordinator._async_update_data()
    now.return_value = timestamp + timedelta(seconds=620)
    coordinator._async_read_raw_pump_data.return_value[5105] = "00000066"
    result = await coordinator._async_update_data()
    assert result["energy_electrical"].phys_value == pytest.approx(100.02)
    assert coordinator.energy_diagnostics["current_estimate"][
        "estimated_correction_kwh"
    ] == pytest.approx(1 - 10 * 20 / 3600)

    await coordinator._async_storage_flush(now.return_value)
    saved = coordinator._store.async_save.await_args.args[0]
    saved_diagnostics = coordinator._diagnostics_store.data
    assert set(saved) == {"timestamp", "energy_electrical", "energy_electrical_raw"}
    assert saved_diagnostics["energy_snapshot"] == saved
    assert saved_diagnostics["energy_diagnostics"] == coordinator.energy_diagnostics

    restarted = RemkoCoordinator(MagicMock(), _config_entry())
    restarted._store.async_load = AsyncMock(return_value=saved)
    restarted._diagnostics_store.async_load = AsyncMock(return_value=saved_diagnostics)
    await restarted.async_load_storage()
    assert restarted.energy_diagnostics == coordinator.energy_diagnostics

    restarted._async_read_raw_pump_data = AsyncMock(
        return_value={5105: "00000067", 5320: "0024"}
    )
    now.return_value += timedelta(seconds=600)
    result = await restarted._async_update_data()
    estimate = restarted.energy_diagnostics["current_estimate"]
    assert estimate["reference"] == saved_diagnostics["energy_diagnostics"]["reference"]
    assert estimate["device_delta_kwh"] == 2
    assert estimate["restart_recovery_kwh"] == pytest.approx(1.0)
    assert estimate["remaining_correction_kwh"] == pytest.approx(1 - 10 * 20 / 3600)
    assert result["energy_electrical"].phys_value == pytest.approx(101.02)


@pytest.mark.asyncio
async def test_downgrade_and_upgrade_rebuild_diagnostic_reference(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The beta.3/beta.4 storage contract remains usable after a downgrade."""
    coordinator = RemkoCoordinator(MagicMock(), _config_entry())
    timestamp = datetime(2026, 9, 11, 12, 0, tzinfo=UTC)
    coordinator._last_snapshot = CoordinatorSnapshot(
        {
            "energy_electrical": DeviceValue("energy_electrical", 1288.61),
            "energy_electrical_raw": DeviceValue("energy_electrical_raw", 1320),
        },
        timestamp,
        EnergyDiagnostics(
            reference=EnergyReference(
                timestamp.isoformat(), 1320, 1288.61, 0.05, "counter_step"
            ),
            gap_count=4,
        ),
    )
    coordinator._storage_dirty = True
    await coordinator._async_storage_flush(timestamp)
    energy_data = coordinator._store.data
    stale_diagnostics = coordinator._diagnostics_store.data

    # beta.3 and beta.4 decode all top-level entries except the timestamp.
    legacy_snapshot = CoordinatorSnapshot(
        {
            key: DeviceValue(**value)
            for key, value in energy_data.items()
            if key != "timestamp"
        },
        timestamp,
    )
    assert set(legacy_snapshot.data) == {"energy_electrical", "energy_electrical_raw"}
    assert legacy_snapshot.data["energy_electrical"].phys_value == pytest.approx(
        1288.61
    )

    legacy_time = timestamp + timedelta(hours=1)
    legacy_result = calculate_energy(
        {"energy_electrical_raw": DeviceValue("energy_electrical_raw", 1321)},
        None,
        legacy_snapshot,
        legacy_time,
        20,
    )
    # The older beta saves just the two energy counters and the timestamp.
    legacy_data = {
        "timestamp": legacy_time.isoformat(),
        **{key: asdict(value) for key, value in legacy_result.items()},
    }
    await coordinator._store.async_save(legacy_data)
    assert legacy_data["energy_electrical"]["phys_value"] == pytest.approx(1289.61)

    upgraded = RemkoCoordinator(MagicMock(), _config_entry())
    upgraded._store.async_load = AsyncMock(return_value=legacy_data)
    upgraded._diagnostics_store.async_load = AsyncMock(return_value=stale_diagnostics)
    await upgraded.async_load_storage()
    assert upgraded.energy_diagnostics == {}
    assert upgraded._last_stored_energies.data[
        "energy_electrical"
    ].phys_value == pytest.approx(1289.61)

    now = legacy_time + timedelta(seconds=20)
    monkeypatch.setattr(dt_util, "now", lambda: now)
    upgraded._async_read_raw_pump_data = AsyncMock(
        return_value={5105: f"{1321:08X}", 5320: "0024"}
    )
    result = await upgraded._async_update_data()
    assert result["energy_electrical"].phys_value == pytest.approx(1289.61)
    assert upgraded.energy_diagnostics["reference"]["source"] == "snapshot"
    assert upgraded.energy_diagnostics["reference"]["device_energy_kwh"] == 1321
    assert upgraded.energy_diagnostics["gap_count"] == 1

    await upgraded._async_storage_flush(now)
    assert upgraded._diagnostics_store.data["energy_snapshot"] == upgraded._store.data


@pytest.mark.asyncio
async def test_diagnostics_snapshot_must_match_counter_values() -> None:
    """Even an identical timestamp cannot validate different stored counters."""
    coordinator = RemkoCoordinator(MagicMock(), _config_entry())
    energy_data = {
        "timestamp": datetime(2026, 9, 11, 12, 0, tzinfo=UTC).isoformat(),
        "energy_electrical": asdict(DeviceValue("energy_electrical", 100.3)),
        "energy_electrical_raw": asdict(DeviceValue("energy_electrical_raw", 100)),
    }
    coordinator._store.async_load = AsyncMock(return_value=energy_data)
    coordinator._diagnostics_store.async_load = AsyncMock(
        return_value={
            "energy_snapshot": {
                **energy_data,
                "energy_electrical": asdict(DeviceValue("energy_electrical", 100.2)),
            },
            "energy_diagnostics": asdict(EnergyDiagnostics(gap_count=4)),
        }
    )
    await coordinator.async_load_storage()
    assert coordinator.energy_diagnostics == {}
    assert (
        coordinator._last_stored_energies.data["energy_electrical"].phys_value == 100.3
    )


@pytest.mark.asyncio
async def test_diagnostic_save_failure_preserves_energy(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A failure writing diagnostic metadata does not prevent publishing energy."""
    coordinator = RemkoCoordinator(MagicMock(), _config_entry())
    now = datetime(2026, 9, 11, 12, 0, tzinfo=UTC)
    monkeypatch.setattr(dt_util, "now", lambda: now)
    coordinator._async_read_raw_pump_data = AsyncMock(
        return_value={5105: "00000064", 5320: "0024"}
    )
    coordinator._diagnostics_store.async_save = AsyncMock(
        side_effect=[OSError("disk full"), None]
    )

    result = await coordinator._async_update_data()
    assert result["energy_electrical"].phys_value == 100
    assert coordinator._store.data["energy_electrical"]["phys_value"] == 100
    assert "energy_diagnostics" not in coordinator._store.data
    assert coordinator._storage_dirty is False

    # A subsequent poll saves both files as usual. An optional write error
    # cannot force another write of an already saved main energy snapshot.
    await coordinator._async_storage_flush(now)
    coordinator._diagnostics_store.async_save.assert_awaited_once()
    now += timedelta(seconds=20)
    result = await coordinator._async_update_data()
    assert result["energy_electrical"].phys_value == pytest.approx(100.02)
    await coordinator._async_storage_flush(now)
    coordinator._diagnostics_store.async_save.assert_awaited_with(
        {
            "energy_snapshot": coordinator._store.data,
            "energy_diagnostics": coordinator.energy_diagnostics,
        }
    )
    assert coordinator._storage_dirty is False


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "error",
    [
        OSError("read failed"),
        HomeAssistantError("storage error"),
        KeyError("version"),
        TypeError("invalid storage envelope"),
        ValueError("invalid storage data"),
        NotImplementedError("unknown storage version"),
    ],
    ids=[
        "read-error",
        "ha-error",
        "missing-version",
        "invalid-type",
        "invalid-value",
        "unknown-version",
    ],
)
async def test_diagnostic_load_failure_preserves_energy(error: Exception) -> None:
    """Restore the energy file even if the diagnostic file cannot be read."""
    coordinator = RemkoCoordinator(MagicMock(), _config_entry())
    coordinator._store.data = {
        "timestamp": datetime(2026, 9, 11, 12, 0, tzinfo=UTC).isoformat(),
        "energy_electrical": asdict(DeviceValue("energy_electrical", 100.3)),
    }
    coordinator._diagnostics_store.async_load = AsyncMock(side_effect=error)
    await coordinator.async_load_storage()
    assert (
        coordinator._last_stored_energies.data["energy_electrical"].phys_value == 100.3
    )
    assert coordinator.energy_diagnostics == {}


@pytest.mark.asyncio
async def test_update_registers_storage_timer_only_once(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Repeated updates share one periodic storage callback."""
    # Der Coordinator startet mit einem gespeicherten Energiewert und ohne Timer.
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

    # Zwei erfolgreiche Abrufe dürfen nur einen gemeinsamen Speichertimer anlegen.
    await coordinator._async_update_data()
    await coordinator._async_update_data()

    track.assert_called_once()
    assert coordinator._unsub_storage is unsubscribe


@pytest.mark.asyncio
async def test_shutdown_cancels_timer_and_flushes_dirty_energy() -> None:
    """Unload cancels the timer and persists the latest pending energy."""
    # Beim Beenden ist der Timer aktiv und es gibt noch ungespeicherte Energie.
    coordinator = _coordinator()
    coordinator._unsub_storage = MagicMock()
    coordinator._storage_dirty = True
    coordinator._async_storage_flush = AsyncMock()

    await coordinator.async_client_shutdown()

    # Der letzte Zählerstand wird gespeichert und der Timer abgemeldet.
    coordinator._async_storage_flush.assert_awaited_once()
    assert coordinator._unsub_storage is None
