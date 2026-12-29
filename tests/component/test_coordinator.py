"""Tests for coordinator register access, write verification and storage."""

import asyncio
from dataclasses import replace
from datetime import UTC, datetime, timedelta
import logging
from typing import Any
from unittest.mock import AsyncMock, MagicMock, call

from freezegun.api import FrozenDateTimeFactory
from httpx import HTTPStatusError, InvalidURL, Request, RequestError, Response
import pytest

from custom_components.remko_http.api import RemkoResponseError
from custom_components.remko_http.const import DOMAIN, STORAGE_VERSION
from custom_components.remko_http.coordinator import (
    RemkoCoordinator,
    UpdateFailedUnreachable,
)
from custom_components.remko_http.definitions import (
    INTERNAL_REGISTERS,
    NUMBERS,
    SELECTORS,
)
from custom_components.remko_http.messages import OPERATION_MESSAGES
from custom_components.remko_http.remko_enums import (
    CoordinatorSnapshot,
    DeviceValue,
    ModelType,
    OperatingState,
    RemkoDataType,
    RoomClimateMode,
)
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import (
    ConfigEntryNotReady,
    HomeAssistantError,
    ServiceValidationError,
)
from homeassistant.helpers.update_coordinator import UpdateFailed
from tests.ha_test_helpers import MockConfigEntry

STORAGE_KEY = f"{DOMAIN}.energy_values"
HTTP_REQUEST = Request("POST", "http://192.0.2.1/cgi-bin/webapi.cgi")


@pytest.fixture
def coordinator_http(coordinator: RemkoCoordinator, remko_http: AsyncMock) -> AsyncMock:
    """Attach the simulated CGI client to the coordinator and return its mock.

    Use the shared in-memory register map for writes and verification reads,
    so tests exercise the real API functions without contacting a device.
    """
    coordinator._session = MagicMock(post=remko_http)
    return remko_http


def _assert_write_and_readback_requests(
    post: AsyncMock, url: str, register_id: int, raw_value: str
) -> None:
    """Check that exactly one write and one verification read use the same ID.

    Compare the recorded HTTP calls with the expected endpoint, payloads and
    timeout, including the absence of a values field in the verification read.
    """
    assert post.await_args_list == [
        call(
            url,
            json={
                "SMT_ID": "0" * 16,
                "query_list": [register_id],
                "values": {str(register_id): raw_value},
            },
            timeout=15,
        ),
        call(
            url,
            json={"SMT_ID": "0" * 16, "query_list": [register_id]},
            timeout=15,
        ),
    ]


def _cgi_response(payload: object, *, status_code: int = 200) -> Response:
    """Build a simulated CGI response with an attached request.

    Return an HTTPX response containing the supplied JSON payload and status
    code, so HTTP status and JSON validation use the real response methods.
    """
    return Response(status_code, json=payload, request=HTTP_REQUEST)


@pytest.mark.requirement("REQ-CODEC-009", "REQ-MODEL-021")
@pytest.mark.parametrize(
    ("raw_flag", "expected"),
    [
        pytest.param("00", False, id="disabled"),
        pytest.param("01", True, id="enabled"),
        pytest.param(
            "02",
            None,
            marks=pytest.mark.requirement("REQ-MODEL-020"),
            id="invalid-positive",
        ),
        pytest.param(
            "7F",
            None,
            marks=pytest.mark.requirement("REQ-MODEL-020"),
            id="signed-maximum",
        ),
        pytest.param(
            "FF",
            None,
            marks=pytest.mark.requirement("REQ-MODEL-020"),
            id="negative-one",
        ),
        pytest.param(
            "80",
            None,
            marks=pytest.mark.requirement("REQ-MODEL-020"),
            id="signed-minimum",
        ),
        pytest.param(
            "ZZ", None, marks=pytest.mark.requirement("REQ-MODEL-020"), id="invalid-hex"
        ),
        pytest.param(
            "0001",
            None,
            marks=pytest.mark.requirement("REQ-MODEL-020"),
            id="wrong-width",
        ),
        pytest.param(
            "", None, marks=pytest.mark.requirement("REQ-MODEL-020"), id="empty"
        ),
        pytest.param(
            None, None, marks=pytest.mark.requirement("REQ-MODEL-020"), id="missing"
        ),
    ],
)
def test_decode_cooling_flag(
    coordinator: RemkoCoordinator, raw_flag: str | None, expected: bool | None
) -> None:
    """Decode the signed one-byte cooling flag and reject invalid responses.

    The confirmed codes zero and one must become actual bool values. Invalid
    numeric, malformed, empty and missing responses must leave both the flag
    and the dependent room climate mode unresolved, even if both candidate
    mode registers contain a usable value.
    """
    definition = next(
        definition
        for definition in INTERNAL_REGISTERS
        if definition.key == "cooling_enabled"
    )
    assert definition.register_id == 5763
    assert definition.data_type is RemkoDataType.INT8
    assert definition.as_bool is True
    raw_data = {1088: "01", 1951: "02"}
    if raw_flag is not None:
        raw_data[5763] = raw_flag
    result = coordinator._decode_device_values(raw_data, ModelType.WKF_120_F)
    if expected is None:
        assert "cooling_enabled" not in result
        assert "room_climate_mode" not in result
    else:
        assert result["cooling_enabled"].phys_value is expected
        assert result["cooling_enabled"].raw_value == raw_flag
        assert result["room_climate_mode"].phys_value is (
            RoomClimateMode.AUTO if expected else RoomClimateMode.HEATING
        )


@pytest.mark.requirement("REQ-MODEL-020", "REQ-WRITE-001")
@pytest.mark.parametrize(
    "state",
    [
        pytest.param(None, id="missing"),
        pytest.param(DeviceValue("cooling_enabled", None), id="unknown-value"),
        pytest.param(DeviceValue("cooling_enabled", 1), id="invalid-type"),
    ],
)
async def test_room_mode_write_without_valid_flag(
    coordinator: RemkoCoordinator,
    coordinator_http: AsyncMock,
    state: DeviceValue | None,
) -> None:
    """Reject room mode writes before IO when the cooling flag is unresolved.

    A missing or invalid flag must not cause a fallback to register 1088 or
    1951. Verify the localized error and that both HTTP operations are skipped.
    """
    coordinator._device_info["model"] = ModelType.WKF_120_F
    coordinator.data = {"cooling_enabled": state} if state is not None else {}
    with pytest.raises(HomeAssistantError) as error:
        await coordinator.async_write_to_pump(SELECTORS[0], RoomClimateMode.HEATING)
    assert error.value.translation_key == "register_unavailable"
    assert error.value.translation_placeholders == {
        "key": "set_room_climate_mode",
        "model": str(ModelType.WKF_120_F),
    }
    coordinator_http.assert_not_awaited()


@pytest.mark.requirement("REQ-CTRL-029")
async def test_cooling_write_rejected_after_waiting_for_poll(
    coordinator: RemkoCoordinator,
    coordinator_http: AsyncMock,
) -> None:
    """Reject a queued cooling write when cooling is disabled before execution.

    Simulate a poll holding the lock while a cooling request is queued with
    an initially enabled flag. Update the flag to disabled before releasing
    the lock. The coordinator must reject the request before writing or reading
    back either register, even if the request was valid when queued.
    """
    coordinator._device_info["model"] = ModelType.WKF_120_F
    coordinator.data = {"cooling_enabled": DeviceValue("cooling_enabled", True)}

    async with coordinator._lock:
        writer = asyncio.create_task(
            coordinator.async_write_to_pump(SELECTORS[0], RoomClimateMode.COOLING)
        )
        await asyncio.sleep(0)
        assert not writer.done()
        # REQ-CTRL-029: Die ursprüngliche Aktion wird nach einer Änderung
        # der Kühlfreigabe unzulässig und muss unter der Sperre geprüft werden.
        coordinator.data = {"cooling_enabled": DeviceValue("cooling_enabled", False)}

    with pytest.raises(ServiceValidationError) as error:
        await asyncio.wait_for(writer, timeout=1)
    assert error.value.translation_key == "unsupported_room_climate_mode"
    assert error.value.translation_placeholders == {"hvac_mode": "cooling"}
    coordinator_http.assert_not_awaited()
    assert not coordinator._lock.locked()


@pytest.mark.requirement("REQ-COORD-015")
async def test_poll_logs_cooling_flag_changes(
    coordinator: RemkoCoordinator, caplog: pytest.LogCaptureFixture
) -> None:
    """Log only changes between valid cooling flag values across polls.

    Run a sequence covering initial and repeated readings, missing and invalid
    values, and both transitions. Verify that only the transitions emit an
    informational log and that invalid readings preserve the last valid value.
    """
    coordinator._async_read_all_raw_pump_data = AsyncMock(
        side_effect=[
            {5039: "00FA", 5763: "01"},
            {5039: "00FA", 5763: "01"},
            {5039: "00FA"},
            {5039: "00FA", 5763: "02"},
            {5039: "00FA", 5763: "00"},
            {5039: "00FA", 5763: "00"},
            {5039: "00FA", 5763: "01"},
        ]
    )
    with caplog.at_level(
        logging.INFO, logger="custom_components.remko_http.coordinator"
    ):
        for expected_log_count in (0, 0, 0, 0, 1, 1, 2):
            await coordinator.async_refresh()
            assert coordinator.last_update_success
            flag_logs = [
                record.message
                for record in caplog.records
                if record.message.startswith("Cooling flag changed")
            ]
            assert len(flag_logs) == expected_log_count
    assert flag_logs == [
        "Cooling flag changed from True to False",
        "Cooling flag changed from False to True",
    ]


def _config_entry(
    *, data: dict | None = None, options: dict | None = None
) -> MockConfigEntry:
    """Erzeuge einen Konfigurationseintrag mit den angegebenen Optionen."""
    return MockConfigEntry(
        domain=DOMAIN,
        data=data or {"host": "127.0.0.1"},
        options=options or {},
    )


@pytest.mark.requirement("REQ-COORD-001")
@pytest.mark.parametrize(
    ("data", "options", "expected"),
    [
        ({"host": "127.0.0.1"}, {}, 20),
        ({"host": "127.0.0.1", "scan_interval": 45}, {}, 45),
        ({"host": "127.0.0.1", "scan_interval": 45}, {"scan_interval": 35}, 35),
    ],
    ids=["default", "legacy-data", "saved-option-overrides-legacy-data"],
)
async def test_coordinator_uses_configured_polling_interval(
    hass: HomeAssistant,
    data: dict[str, str | int],
    options: dict[str, int],
    expected: int,
) -> None:
    """Prefer polling options over legacy data and the default interval."""
    coordinator = RemkoCoordinator(hass, _config_entry(data=data, options=options))

    assert coordinator.update_interval == timedelta(seconds=expected)


@pytest.mark.requirement("REQ-HTTP-001", "REQ-HTTP-002")
@pytest.mark.parametrize(
    ("host", "expected"),
    [("192.168.1.50", "192.168.1.50"), ("2001:0db8::1", "[2001:db8::1]")],
)
@pytest.mark.parametrize("stored_normalized_host", [None, "obsolete-host"])
async def test_coordinator_normalizes_url_from_host(
    hass: HomeAssistant, host: str, expected: str, stored_normalized_host: str | None
) -> None:
    """Normalize the host address independently of obsolete fields."""
    data = {"host": host}
    if stored_normalized_host is not None:
        data["normalized_host"] = stored_normalized_host
    coordinator = RemkoCoordinator(hass, _config_entry(data=data))

    assert coordinator._url == f"http://{expected}/cgi-bin/webapi.cgi"


@pytest.mark.requirement("REQ-LIFE-002", "REQ-HTTP-008")
@pytest.mark.asyncio
async def test_setup_client_requests_retry_when_device_is_unreachable(
    coordinator: RemkoCoordinator,
) -> None:
    """Request a setup retry after a failed request to an unreachable device."""
    post = AsyncMock(side_effect=RequestError("Timed out"))
    coordinator._session = MagicMock(post=post)

    with pytest.raises(ConfigEntryNotReady) as error:
        await coordinator.async_setup_client()

    assert error.value.translation_domain == DOMAIN
    assert error.value.translation_key == "cannot_connect"
    assert error.value.translation_placeholders is None
    assert isinstance(error.value.__cause__, RequestError)
    post.assert_awaited_once()


@pytest.mark.requirement("REQ-HTTP-009")
@pytest.mark.asyncio
async def test_setup_client_uses_serial_number_from_device(
    coordinator: RemkoCoordinator,
) -> None:
    """Read the device serial number and firmware during connection setup."""
    response = MagicMock()
    response.json.return_value = {
        "SMT_VERSION": "4.25",
        "values": {"5700": "serial-123"},
    }
    coordinator._session = MagicMock(post=AsyncMock(return_value=response))

    await coordinator.async_setup_client()

    assert coordinator.serial_number == "serial-123"
    assert coordinator.device_info["sw_version"] == "4.25"


@pytest.mark.requirement("REQ-HTTP-007", "REQ-HTTP-015", "REQ-MODEL-001")
@pytest.mark.asyncio
@pytest.mark.parametrize(
    "combined_query_failed", [False, True], ids=["model-reported", "model-retry"]
)
async def test_setup_client_accepts_missing_serial_number(
    coordinator: RemkoCoordinator,
    combined_query_failed: bool,
) -> None:
    """Allow setup even if the device serial number cannot be read."""
    model_response = MagicMock()
    model_response.json.return_value = {"values": {"5198": "09"}}
    responses = [model_response]
    expected_queries = [[5198, 5700]]
    if combined_query_failed:
        unusable_response = MagicMock()
        unusable_response.json.return_value = []
        responses.insert(0, unusable_response)
        expected_queries.append([5198])
    post = AsyncMock(side_effect=responses)
    coordinator._session = MagicMock(post=post)

    await coordinator.async_setup_client()

    assert coordinator.device_info["model"] is ModelType.WKF_120_C
    assert coordinator.serial_number is None
    assert [
        request.kwargs["json"]["query_list"] for request in post.await_args_list
    ] == expected_queries


@pytest.mark.requirement("REQ-CODEC-004", "REQ-NRG-001", "REQ-NRG-019")
def test_decode_device_values(coordinator: RemkoCoordinator) -> None:
    """Check decoding of sensor and energy registers."""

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


@pytest.mark.requirement("REQ-COORD-004")
@pytest.mark.parametrize(
    ("raw_data", "expected"),
    [
        ({5155: "0000"}, DeviceValue("bypass_position", 0, "0000")),
        ({5155: "002D"}, DeviceValue("bypass_position", 45, "002D")),
        ({5155: "0064"}, DeviceValue("bypass_position", 100, "0064")),
        ({}, None),
        ({5155: "ZZ"}, None),
        ({5155: "00"}, None),
    ],
    ids=[
        "closed",
        "partially-open",
        "fully-open",
        "not-reported",
        "invalid-hex",
        "wrong-response-size",
    ],
)
def test_decode_bypass_position(
    coordinator: RemkoCoordinator,
    raw_data: dict[int, str],
    expected: DeviceValue | None,
) -> None:
    """Decode valid registers even when other values are missing or invalid."""
    result = coordinator._decode_device_values(
        {**raw_data, 5320: "0002"}, ModelType.WKF_120_F
    )

    assert result.get("bypass_position") == expected
    assert result["power"] == DeviceValue("power", 200, "0002")


@pytest.mark.requirement("REQ-COORD-004")
def test_decode_device_values_ignores_unknown_values(
    coordinator: RemkoCoordinator,
) -> None:
    """Ignore unknown registers in the device response."""

    result = coordinator._decode_device_values({9999: "0001"}, ModelType.WKF_120_F)

    assert result == {}


@pytest.mark.requirement("REQ-COORD-005", "REQ-COORD-007")
@pytest.mark.asyncio
async def test_update_fails_when_all_register_values_are_invalid(
    coordinator: RemkoCoordinator,
) -> None:
    """Fail an update when no register values can be decoded."""
    coordinator._async_read_all_raw_pump_data = AsyncMock(return_value={5039: "ZZ"})

    with pytest.raises(UpdateFailed):
        await coordinator._async_update_data()

    assert not coordinator._lock.locked()


@pytest.mark.requirement("REQ-COORD-005", "REQ-COORD-007", "REQ-COORD-011")
@pytest.mark.parametrize(
    ("failure", "expected_exception"),
    [
        pytest.param(RequestError("Offline"), UpdateFailedUnreachable, id="offline"),
        pytest.param(
            HTTPStatusError(
                "HTTP error",
                request=Request("POST", "http://192.0.2.1"),
                response=Response(500),
            ),
            UpdateFailed,
            id="http-status-error",
        ),
        pytest.param(
            RemkoResponseError("Invalid values"), UpdateFailed, id="invalid-response"
        ),
    ],
)
async def test_poll_releases_lock_on_update_failure(
    coordinator: RemkoCoordinator,
    failure: Exception,
    expected_exception: type[UpdateFailed],
) -> None:
    """Forward polling errors to Home Assistant and release the lock."""
    coordinator._async_read_all_raw_pump_data = AsyncMock(side_effect=failure)

    with pytest.raises(expected_exception) as error:
        await coordinator._async_update_data()

    assert error.type is expected_exception
    assert error.value.__cause__ is failure
    assert not coordinator._lock.locked()


@pytest.mark.requirement("REQ-MSG-001")
@pytest.mark.parametrize(
    ("summary", "details", "count", "active", "inactive"),
    [
        pytest.param(
            "01",
            {6001: "6B2534A200001771", 6002: "6B2534CA00000000"},
            1,
            (6001,),
            (6002,),
            id="partial-response-with-active-and-inactive-messages",
            marks=pytest.mark.requirement("REQ-MSG-002", "REQ-MSG-003", "REQ-MSG-015"),
        ),
        pytest.param(
            "01",
            {6005: "6B2534A200001775", 6020: "6B2534CA00001784"},
            2,
            (6005, 6020),
            (),
            id="smt-4-24-pump-operation-messages",
            marks=pytest.mark.requirement("REQ-MSG-002", "REQ-MSG-003"),
        ),
        pytest.param(
            "01",
            {6002: "6B2534CA00000000"},
            None,
            None,
            (),
            id="active-summary-with-only-inactive-details",
            marks=pytest.mark.requirement("REQ-MSG-002", "REQ-MSG-004", "REQ-MSG-016"),
        ),
        pytest.param(
            "01",
            {6001: "6B2534A200001772"},
            None,
            None,
            (),
            id="active-summary-with-mismatched-message-id",
            marks=pytest.mark.requirement("REQ-MSG-002", "REQ-MSG-004", "REQ-MSG-016"),
        ),
        pytest.param(
            "00",
            None,
            0,
            (),
            tuple(message.register_id for message in OPERATION_MESSAGES),
            id="cleared-summary-confirms-all-messages-inactive",
            marks=pytest.mark.requirement("REQ-MSG-015", "REQ-MSG-020"),
        ),
        pytest.param(
            "02",
            None,
            None,
            None,
            (),
            id="unknown-summary",
            marks=pytest.mark.requirement("REQ-MSG-004", "REQ-MSG-016"),
        ),
        pytest.param(
            "01",
            {6001: "000000000001"},
            None,
            None,
            (),
            id="invalid-length",
            marks=pytest.mark.requirement(
                "REQ-MSG-002", "REQ-MSG-004", "REQ-MSG-014", "REQ-MSG-016"
            ),
        ),
        pytest.param(
            "01",
            {6001: "ZZ2534A200001771"},
            None,
            None,
            (),
            id="invalid-hex",
            marks=pytest.mark.requirement(
                "REQ-MSG-002", "REQ-MSG-004", "REQ-MSG-014", "REQ-MSG-016"
            ),
        ),
        pytest.param(
            "01",
            {6001: 123},
            None,
            None,
            (),
            id="invalid-type",
            marks=pytest.mark.requirement(
                "REQ-MSG-002", "REQ-MSG-004", "REQ-MSG-014", "REQ-MSG-016"
            ),
        ),
        pytest.param(
            "01",
            None,
            None,
            None,
            (),
            id="missing-details",
            marks=pytest.mark.requirement("REQ-MSG-002", "REQ-MSG-004", "REQ-MSG-016"),
        ),
        pytest.param(
            "01",
            RequestError("Offline"),
            None,
            None,
            (),
            id="details-request-failed",
            marks=pytest.mark.requirement("REQ-MSG-002", "REQ-MSG-004", "REQ-MSG-016"),
        ),
    ],
)
async def test_poll_message_states(
    coordinator: RemkoCoordinator,
    summary: str,
    details: dict[int, str | int] | Exception | None,
    count: int | None,
    active: tuple[int, ...] | None,
    inactive: tuple[int, ...],
) -> None:
    """Publish confirmed message states alongside the other measurements."""
    responses: list[dict[int, str | int] | Exception | None] = [
        {5956: summary, 5039: "00FA"}
    ]
    if summary == "01":
        responses.append(details)
    read = AsyncMock(side_effect=responses)
    coordinator._async_read_all_raw_pump_data = read

    result = await coordinator._async_update_data()

    assert result["operation_messages"] == DeviceValue(
        "operation_messages", count, summary, active, inactive
    )
    assert result["water_temp"] == DeviceValue("water_temp", 25.0, "00FA")
    assert read.await_count == len(responses)


@pytest.mark.requirement("REQ-HTTP-003", "REQ-HTTP-005", "REQ-HTTP-009")
@pytest.mark.asyncio
async def test_async_read_raw_pump_data(coordinator: RemkoCoordinator) -> None:
    """Read raw register data and obtain the firmware from the response."""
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

    response.json.return_value = {
        "SMT_VERSION": "4.26",
        "values": {"5320": "0003"},
    }
    assert await coordinator._async_read_raw_pump_data([5320]) == {5320: "0003"}
    assert coordinator._firmware == "4.25"


@pytest.mark.requirement("REQ-HTTP-006")
@pytest.mark.asyncio
async def test_async_read_raw_pump_data_without_session(
    coordinator: RemkoCoordinator,
) -> None:
    """Return None when reading registers without an HTTP session."""

    assert await coordinator._async_read_raw_pump_data([5320]) is None


@pytest.mark.requirement("REQ-HTTP-006")
@pytest.mark.asyncio
async def test_async_read_raw_pump_data_without_queries(
    coordinator: RemkoCoordinator,
) -> None:
    """Skip the HTTP request when the register list is empty."""
    coordinator._session = MagicMock()

    assert await coordinator._async_read_raw_pump_data([]) is None
    coordinator._session.post.assert_not_called()


@pytest.mark.requirement("REQ-HTTP-004")
@pytest.mark.asyncio
async def test_async_read_raw_pump_data_http_error(
    coordinator: RemkoCoordinator,
) -> None:
    """Propagate HTTP errors encountered during register reads to the caller."""
    response = MagicMock()
    response.raise_for_status.side_effect = HTTPStatusError(
        "boom", request=Request("POST", "http://192.0.2.1"), response=Response(500)
    )

    session = MagicMock()
    session.post = AsyncMock(return_value=response)
    coordinator._session = session

    with pytest.raises(HTTPStatusError):
        await coordinator._async_read_raw_pump_data([5320])


@pytest.mark.requirement("REQ-HTTP-013")
@pytest.mark.asyncio
async def test_async_read_raw_pump_data_requires_requested_value_by_default(
    coordinator: RemkoCoordinator,
) -> None:
    """Reject a readback without the requested register."""
    response = MagicMock()
    response.json.return_value = {"values": {}}
    coordinator._session = MagicMock(post=AsyncMock(return_value=response))

    assert await coordinator._async_read_raw_pump_data([5320]) is None


@pytest.mark.requirement(
    "REQ-HTTP-005", "REQ-COORD-002", "REQ-COORD-003", "REQ-COORD-010"
)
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
    ],
)
async def test_chunked_poll_handles_empty_register_blocks(
    coordinator: RemkoCoordinator,
    values_by_chunk: list[dict[str, str | None] | None],
    expected: dict[int, str] | None,
    requested_chunks: int,
) -> None:
    """Continue a chunked poll after a valid empty response."""
    responses = []
    for values in values_by_chunk:
        response = MagicMock()
        response.json.return_value = {"values": values}
        responses.append(response)
    post = AsyncMock(side_effect=responses)
    coordinator._session = MagicMock(post=post)

    result = await coordinator.async_read_all_raw_pump_data(
        [5034, 5039, 5581], chunk_size=1
    )

    assert result == expected
    assert post.await_count == requested_chunks


@pytest.mark.requirement("REQ-HTTP-004")
@pytest.mark.asyncio
async def test_chunked_poll_propagates_invalid_values_field(
    coordinator: RemkoCoordinator,
) -> None:
    """Propagate an invalid values field as a response error."""
    response = MagicMock()
    response.json.return_value = {"values": None}
    coordinator._session = MagicMock(post=AsyncMock(return_value=response))

    with pytest.raises(RemkoResponseError):
        await coordinator.async_read_all_raw_pump_data([5034], chunk_size=1)


@pytest.mark.requirement(
    "REQ-CODEC-005",
    "REQ-WRITE-002",
    "REQ-WRITE-003",
    "REQ-WRITE-004",
    "REQ-WRITE-011",
    "REQ-WRITE-013",
    "REQ-WRITE-014",
)
@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("model", "supported_models", "overrides", "expected_id"),
    [
        (ModelType.HTS_130, None, {}, 1082),
        (ModelType.HTS_130, (ModelType.HTS_130,), {ModelType.HTS_130: 65001}, 65001),
        (ModelType.WKF_120_F, None, {ModelType.HTS_130: 65001}, 1082),
        (None, None, {ModelType.HTS_130: 65001}, 1082),
    ],
    ids=["default-id", "matching-override", "fallback-id", "missing-model"],
)
async def test_write_and_readback_use_model_register_id(
    coordinator: RemkoCoordinator,
    coordinator_http: AsyncMock,
    model: ModelType | None,
    supported_models: tuple[ModelType, ...] | None,
    overrides: dict[ModelType, int],
    expected_id: int,
) -> None:
    """Use the same resolved register ID when writing and reading back."""
    coordinator.data = {"water_temp": DeviceValue("water_temp", 25.0, "00FA")}
    if model is not None:
        coordinator._device_info["model"] = model
    definition = replace(
        NUMBERS[1],
        supported_models=supported_models,
        register_id_by_model=overrides,
    )
    coordinator.async_request_refresh = AsyncMock()
    listener = MagicMock()
    unsubscribe = coordinator.async_add_listener(listener)
    scheduled_refresh = coordinator._unsub_refresh

    try:
        await coordinator.async_write_to_pump(definition, 40.0)
        listener.assert_called_once_with()
        assert coordinator._unsub_refresh is scheduled_refresh
    finally:
        unsubscribe()

    _assert_write_and_readback_requests(
        coordinator_http, coordinator._url, expected_id, "0190"
    )
    coordinator.async_request_refresh.assert_not_awaited()
    assert coordinator.data == {
        "water_temp": DeviceValue("water_temp", 25.0, "00FA"),
        definition.read_key: DeviceValue(definition.read_key, 40.0, "0190"),
    }


@pytest.mark.requirement("REQ-HTTP-009")
@pytest.mark.parametrize("firmware", [None, "4.24"], ids=["unknown", "existing"])
async def test_write_does_not_update_firmware(
    coordinator: RemkoCoordinator, coordinator_http: AsyncMock, firmware: str | None
) -> None:
    """Keep the firmware version independent of write verification responses.

    The simulated CGI client returns firmware 4.25. Verify that the firmware
    value remains unchanged, whether or not a version is already present.
    """
    coordinator._firmware = firmware

    await coordinator.async_write_to_pump(NUMBERS[1], 40.0)

    _assert_write_and_readback_requests(
        coordinator_http, coordinator._url, 1082, "0190"
    )
    assert coordinator._firmware == firmware


@pytest.mark.requirement("REQ-WRITE-005", "REQ-WRITE-012", "REQ-WRITE-013")
@pytest.mark.parametrize(
    ("publish", "update_success", "has_data"),
    [
        pytest.param(False, True, True, id="publication-disabled"),
        pytest.param(True, False, True, id="failed-update"),
        pytest.param(True, True, False, id="no-data"),
    ],
)
async def test_verified_write_skips_publication_when_unavailable_or_disabled(
    coordinator: RemkoCoordinator,
    coordinator_http: AsyncMock,
    publish: bool,
    update_success: bool,
    has_data: bool,
) -> None:
    """Publish a verified write only when enabled and the poll is valid."""
    coordinator.data = (
        {"water_temp_req": DeviceValue("water_temp_req", 50, "01F4")}
        if has_data
        else None
    )
    coordinator.last_update_success = update_success
    coordinator.async_update_listeners = MagicMock()
    coordinator.async_request_refresh = AsyncMock()

    await coordinator.async_write_to_pump(NUMBERS[1], 40.0, publish=publish)

    _assert_write_and_readback_requests(
        coordinator_http, coordinator._url, 1082, "0190"
    )
    coordinator.async_update_listeners.assert_not_called()
    coordinator.async_request_refresh.assert_not_awaited()
    assert coordinator.data == (
        {"water_temp_req": DeviceValue("water_temp_req", 50, "01F4")}
        if has_data
        else None
    )
    assert coordinator.last_update_success is update_success


@pytest.mark.requirement("REQ-WRITE-001")
@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("model", "supported_models", "register_id"),
    [
        (ModelType.HTS_130, (), 1082),
        (ModelType.WKF_120_F, (ModelType.HTS_130,), 1082),
        (None, (ModelType.HTS_130,), 1082),
        (ModelType.WKF_70_F, None, None),
    ],
    ids=["empty-models", "unsupported-model", "missing-model", "missing-register"],
)
async def test_unavailable_register_prevents_write_and_readback(
    coordinator: RemkoCoordinator,
    coordinator_http: AsyncMock,
    model: ModelType | None,
    supported_models: tuple[ModelType, ...] | None,
    register_id: int | None,
) -> None:
    """Reject unavailable registers before issuing any HTTP request."""
    coordinator.data = {}
    if model is not None:
        coordinator._device_info["model"] = model
    definition = replace(
        NUMBERS[1],
        register_id=register_id,
        supported_models=supported_models,
        register_id_by_model={ModelType.HTS_130: 65001, ModelType.WKF_120_F: 65002},
    )
    coordinator.async_request_refresh = AsyncMock()
    coordinator.async_update_listeners = MagicMock()

    with pytest.raises(HomeAssistantError) as error:
        await coordinator.async_write_to_pump(definition, 40.0)

    assert error.value.translation_domain == DOMAIN
    assert error.value.translation_key == "register_unavailable"
    assert error.value.translation_placeholders == {
        "key": definition.key,
        "model": str(model),
    }
    coordinator_http.assert_not_awaited()
    coordinator.async_request_refresh.assert_not_awaited()
    coordinator.async_update_listeners.assert_not_called()
    assert coordinator.data == {}


@pytest.mark.requirement(
    "REQ-HTTP-011", "REQ-COORD-013", "REQ-WRITE-003", "REQ-WRITE-006"
)
@pytest.mark.parametrize(
    "write_result",
    [
        pytest.param(None, id="no-session"),
        pytest.param(RequestError("Timed out"), id="connection-error"),
        pytest.param(InvalidURL("Invalid URL"), id="url-error"),
        pytest.param(_cgi_response({}, status_code=503), id="http-error"),
        pytest.param(
            Response(200, content=b"not-json", request=HTTP_REQUEST),
            id="malformed-json",
        ),
        pytest.param(_cgi_response([]), id="non-object"),
        pytest.param(_cgi_response({"values": []}), id="invalid-values"),
    ],
)
async def test_http_write_failure(
    coordinator: RemkoCoordinator, write_result: Response | Exception | None
) -> None:
    """Reject unsuccessful write responses without reading back or publishing.

    Use a real API call with a simulated HTTP result, or omit the client when
    no session is available. Verify the translated failure, absence of further
    requests and publication, and release of the pump lock in every case.
    """
    coordinator.data = {}
    post = AsyncMock(side_effect=[write_result])
    if write_result is not None:
        coordinator._session = MagicMock(post=post)
    coordinator.async_request_refresh = AsyncMock()
    coordinator.async_update_listeners = MagicMock()

    with pytest.raises(HomeAssistantError) as error:
        await coordinator.async_write_to_pump(NUMBERS[1], 40.0)

    assert error.value.translation_domain == DOMAIN
    assert error.value.translation_key == "write_failed"
    assert error.value.translation_placeholders == {
        "register_id": "1082",
        "key": "set_water_temp_req",
    }
    if write_result is None:
        post.assert_not_awaited()
    else:
        post.assert_awaited_once()
    coordinator.async_request_refresh.assert_not_awaited()
    coordinator.async_update_listeners.assert_not_called()
    assert coordinator.data == {}
    assert not coordinator._lock.locked()


@pytest.mark.requirement("REQ-WRITE-003", "REQ-COORD-013")
@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("readback", "translation_key", "placeholders"),
    [
        pytest.param(
            _cgi_response({"values": {}}),
            "readback_missing",
            {"register_id": "1082"},
            id="missing-readback",
            marks=pytest.mark.requirement("REQ-WRITE-007"),
        ),
        pytest.param(
            _cgi_response({"values": {"1082": ""}}),
            "readback_missing",
            {"register_id": "1082"},
            id="empty-readback",
            marks=pytest.mark.requirement("REQ-WRITE-007"),
        ),
        pytest.param(
            _cgi_response({"values": {"1082": 400}}),
            "readback_missing",
            {"register_id": "1082"},
            id="nontext-readback",
            marks=pytest.mark.requirement("REQ-WRITE-007"),
        ),
        pytest.param(
            _cgi_response({"values": {"1082": "ZZ"}}),
            "readback_invalid",
            {"register_id": "1082", "value": "ZZ"},
            id="invalid-readback",
            marks=pytest.mark.requirement("REQ-WRITE-010"),
        ),
        pytest.param(
            _cgi_response({"values": {"1082": "0000"}}),
            "readback_mismatch",
            {
                "register_id": "1082",
                "key": "set_water_temp_req",
                "requested": "40.0",
                "actual": "0.0",
            },
            id="different-readback",
            marks=pytest.mark.requirement("REQ-WRITE-008"),
        ),
        pytest.param(
            _cgi_response({"values": {"1082": "01 90"}}),
            "readback_mismatch",
            {
                "register_id": "1082",
                "key": "set_water_temp_req",
                "requested": "40.0",
                "actual": "40.0",
            },
            id="different-raw-same-physical-value",
            marks=pytest.mark.requirement("REQ-WRITE-008"),
        ),
        pytest.param(
            RequestError("Timed out"),
            "cannot_connect",
            None,
            id="readback-connection-error",
            marks=pytest.mark.requirement("REQ-WRITE-009"),
        ),
        pytest.param(
            InvalidURL("Invalid URL"),
            "cannot_connect",
            None,
            id="readback-url-error",
            marks=pytest.mark.requirement("REQ-WRITE-009"),
        ),
        pytest.param(
            _cgi_response({}, status_code=503),
            "cannot_connect",
            None,
            id="readback-http-error",
            marks=pytest.mark.requirement("REQ-WRITE-009"),
        ),
        pytest.param(
            Response(200, content=b"not-json", request=HTTP_REQUEST),
            "cannot_connect",
            None,
            id="readback-malformed-json",
            marks=pytest.mark.requirement("REQ-WRITE-009"),
        ),
        pytest.param(
            _cgi_response({"values": []}),
            "cannot_connect",
            None,
            id="readback-invalid-values",
            marks=pytest.mark.requirement("REQ-WRITE-009"),
        ),
    ],
)
async def test_write_failures_are_translatable(
    coordinator: RemkoCoordinator,
    monkeypatch: pytest.MonkeyPatch,
    readback: Response | Exception,
    translation_key: str,
    placeholders: dict[str, str] | None,
) -> None:
    """Report failed verification of a successful write as a translated error.

    Simulate a successful write followed by a missing, invalid, mismatched or
    failed readback. Verify the translation, absence of publication and refresh,
    and release of the device lock.
    """
    coordinator.data = {}
    definition = NUMBERS[1]
    post = AsyncMock(
        side_effect=[_cgi_response({"values": {"1082": "0190"}}), readback]
    )
    coordinator._session = MagicMock(post=post)
    coordinator.async_request_refresh = AsyncMock()
    coordinator.async_update_listeners = MagicMock()
    monkeypatch.setattr("custom_components.remko_http.api.SLEEP_TIME_AFTER_SET_REQ", 0)

    with pytest.raises(HomeAssistantError) as error:
        await coordinator.async_write_to_pump(definition, 40.0)

    assert error.value.translation_domain == DOMAIN
    assert error.value.translation_key == translation_key
    assert error.value.translation_placeholders == placeholders
    _assert_write_and_readback_requests(post, coordinator._url, 1082, "0190")
    coordinator.async_request_refresh.assert_not_awaited()
    coordinator.async_update_listeners.assert_not_called()
    assert coordinator.data == {}
    assert not coordinator._lock.locked()


@pytest.mark.requirement("REQ-COORD-002", "REQ-COORD-006", "REQ-COORD-010")
@pytest.mark.asyncio
async def test_chunked_poll_holds_lock_for_complete_request(
    coordinator: RemkoCoordinator,
) -> None:
    """Hold the lock throughout a complete chunked poll."""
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
        coordinator.async_read_all_raw_pump_data([1, 2], chunk_size=1)
    )
    await first_chunk_started.wait()
    writer_task = asyncio.create_task(competing_writer())
    await asyncio.sleep(0)

    assert call_order == ["read-1"]

    release_first_chunk.set()
    assert await poll_task == {1: "0001", 2: "0001"}
    await writer_task
    assert call_order == ["read-1", "read-2", "write"]


@pytest.mark.requirement("REQ-COORD-012", "REQ-WRITE-002", "REQ-WRITE-011")
@pytest.mark.asyncio
async def test_write_holds_lock_through_readback(
    coordinator: RemkoCoordinator,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Hold the lock through readback and publication."""
    coordinator.data = {}
    write_started = asyncio.Event()
    release_write = asyncio.Event()
    competitor_acquired = asyncio.Event()
    written_value: str | None = None
    call_order: list[str] = []

    async def post(_url: str, *, json: dict[str, Any], timeout: int) -> Response:
        """Simulate the write and read requests while checking the device lock.

        Keep the write waiting until the competing poll has started, then
        return the written register during the separate verification request.
        """
        nonlocal written_value
        assert coordinator._lock.locked()
        if "values" in json:
            call_order.append("write")
            written_value = next(iter(json["values"].values()))
            write_started.set()
            await release_write.wait()
            return _cgi_response({"values": json["values"]})

        call_order.append("readback")
        assert written_value is not None
        return _cgi_response({"values": {str(json["query_list"][0]): written_value}})

    async def competing_poll() -> None:
        async with coordinator._lock:
            call_order.append("poll")
            competitor_acquired.set()

    def publish_data() -> None:
        assert coordinator._lock.locked()
        assert coordinator.data["water_temp_req"] == DeviceValue(
            "water_temp_req", 40.0, "0190"
        )
        call_order.append("publish")

    coordinator._session = MagicMock(post=AsyncMock(side_effect=post))
    coordinator.async_update_listeners = publish_data
    monkeypatch.setattr("custom_components.remko_http.api.SLEEP_TIME_AFTER_SET_REQ", 0)

    write_task = asyncio.create_task(coordinator.async_write_to_pump(NUMBERS[1], 40.0))
    await asyncio.wait_for(write_started.wait(), timeout=1)
    poll_task = asyncio.create_task(competing_poll())
    await asyncio.sleep(0)

    assert not competitor_acquired.is_set()

    release_write.set()
    await asyncio.wait_for(write_task, timeout=1)
    await asyncio.wait_for(poll_task, timeout=1)
    assert call_order == ["write", "readback", "publish", "poll"]


@pytest.mark.requirement("REQ-COORD-008", "REQ-COORD-009", "REQ-COORD-014")
@pytest.mark.asyncio
async def test_write_waits_for_poll_publication_during_storage_save(
    coordinator: RemkoCoordinator,
    coordinator_http: AsyncMock,
) -> None:
    """Prevent an older poll from overwriting a verified write."""
    coordinator.data = {"water_temp_req": DeviceValue("water_temp_req", 50.0, "01F4")}
    coordinator._async_read_all_raw_pump_data = AsyncMock(
        return_value={1082: "01F4", 5105: "00000064"}
    )
    save_started = asyncio.Event()
    finish_save = asyncio.Event()

    async def save(_data: dict[str, Any]) -> None:
        save_started.set()
        await finish_save.wait()

    coordinator._store.async_save = save
    poll_task = asyncio.create_task(coordinator.async_refresh())
    await asyncio.wait_for(save_started.wait(), timeout=1)
    write_task = asyncio.create_task(coordinator.async_write_to_pump(NUMBERS[1], 40.0))
    try:
        await asyncio.sleep(0)
        coordinator_http.assert_not_awaited()
    finally:
        finish_save.set()
        await asyncio.wait_for(asyncio.gather(poll_task, write_task), timeout=1)

    _assert_write_and_readback_requests(
        coordinator_http, coordinator._url, 1082, "0190"
    )
    assert coordinator.data["water_temp_req"] == DeviceValue(
        "water_temp_req", 40.0, "0190"
    )
    assert coordinator.last_snapshot is not None
    assert coordinator.last_snapshot.data["water_temp_req"].phys_value == 50.0
    assert not coordinator._lock.locked()


@pytest.mark.requirement(
    "REQ-CODEC-009",
    "REQ-MODEL-009",
    "REQ-MODEL-010",
    "REQ-MODEL-011",
    "REQ-MODEL-021",
    "REQ-WRITE-011",
)
@pytest.mark.parametrize(
    ("old_cooling_enabled", "new_cooling_enabled", "register_id", "poll_mode"),
    [
        pytest.param(True, False, 1951, RoomClimateMode.STANDBY, id="cooling-disabled"),
        pytest.param(False, True, 1088, RoomClimateMode.AUTO, id="cooling-enabled"),
    ],
)
@pytest.mark.asyncio
async def test_write_resolves_room_mode_after_waiting_for_poll(
    coordinator: RemkoCoordinator,
    coordinator_http: AsyncMock,
    old_cooling_enabled: bool,
    new_cooling_enabled: bool,
    register_id: int,
    poll_mode: RoomClimateMode,
) -> None:
    """Resolve a pending room mode write using the new cooling flag.

    Start a poll while the coordinator still has the old flag, then queue a
    write behind the pump lock. Complete the poll with the opposite flag and
    different values for registers 1088 and 1951. Verify that the poll snapshot
    contains the newly selected room mode and the write and readback use the
    corresponding register, even though the writer started with stale data.
    """
    coordinator._device_info["model"] = ModelType.WKF_120_F
    coordinator.data = {
        "cooling_enabled": DeviceValue(
            "cooling_enabled",
            old_cooling_enabled,
            "01" if old_cooling_enabled else "00",
        ),
    }
    new_flag_raw = "01" if new_cooling_enabled else "00"
    poll_started = asyncio.Event()
    finish_poll = asyncio.Event()
    written_mode = RoomClimateMode.HEATING

    async def read_poll(_queries: list[int]) -> dict[int, str]:
        """Pause the simulated poll until the competing write has started.

        Signal that the coordinator holds the poll lock, wait for the test to
        release it and return the new flag and different mode register values.
        """
        poll_started.set()
        await finish_poll.wait()
        return {
            5763: new_flag_raw,
            1088: RoomClimateMode.AUTO.hex_value,
            1951: RoomClimateMode.STANDBY.hex_value,
        }

    coordinator._async_read_all_raw_pump_data = AsyncMock(side_effect=read_poll)

    poll_task = asyncio.create_task(coordinator.async_refresh())
    await asyncio.wait_for(poll_started.wait(), timeout=1)
    assert coordinator._lock.locked()
    write_task = asyncio.create_task(
        coordinator.async_write_to_pump(SELECTORS[0], written_mode)
    )
    try:
        # REQ-MODEL-011: Der Schreibauftrag muss bereits laufen, während
        # der Poll die Sperre hält und das alte Kühlflag noch gültig ist.
        await asyncio.sleep(0)
        assert not write_task.done()
        assert coordinator.data["cooling_enabled"].phys_value is old_cooling_enabled
        coordinator_http.assert_not_awaited()
    finally:
        finish_poll.set()
        await asyncio.wait_for(asyncio.gather(poll_task, write_task), timeout=1)

    assert coordinator.last_snapshot is not None
    snapshot = coordinator.last_snapshot.data
    assert snapshot["cooling_enabled"].phys_value is new_cooling_enabled
    assert snapshot["cooling_enabled"].raw_value == new_flag_raw
    assert snapshot["room_climate_mode"] == DeviceValue(
        "room_climate_mode", poll_mode, poll_mode.hex_value
    )
    _assert_write_and_readback_requests(
        coordinator_http, coordinator._url, register_id, written_mode.hex_value
    )
    assert coordinator.data["room_climate_mode"] == DeviceValue(
        "room_climate_mode", written_mode, written_mode.hex_value
    )
    assert not coordinator._lock.locked()


@pytest.mark.requirement("REQ-COORD-009", "REQ-NRG-011", "REQ-NRG-021", "REQ-NRG-023")
@pytest.mark.parametrize("stored_is_null", [False, True], ids=["missing", "null"])
@pytest.mark.asyncio
async def test_async_update_saves_first_valid_energy_immediately(
    coordinator: RemkoCoordinator,
    hass_storage: dict[str, Any],
    freezer: FrozenDateTimeFactory,
    stored_is_null: bool,
) -> None:
    """Save the first valid energy value immediately and later values periodically."""
    # Beim Start fehlt der gespeicherte Energiewert oder ist None.
    if stored_is_null:
        coordinator._last_stored_energies = CoordinatorSnapshot(
            {"energy_electrical": DeviceValue("energy_electrical", None)}, None
        )

    coordinator._async_read_raw_pump_data = AsyncMock(
        return_value={5105: "00000064", 5320: "0024"}
    )
    timestamp = datetime(2026, 9, 11, 12, 0, tzinfo=UTC)
    freezer.move_to(timestamp)

    # Der erste Geräteabruf liefert 100 kWh und 3600 W.
    # Der initialisierte Zähler muss sofort gespeichert werden.
    result = await coordinator._async_update_data()

    assert result["energy_electrical"].phys_value == 100.0
    saved = hass_storage[STORAGE_KEY]["data"]
    assert datetime.fromisoformat(saved["timestamp"]) == timestamp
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
    freezer.move_to(timestamp + timedelta(seconds=20))
    result = await coordinator._async_update_data()

    assert result["energy_electrical"].phys_value == pytest.approx(100.02)
    assert hass_storage[STORAGE_KEY]["data"] == saved
    assert coordinator._storage_dirty is True


@pytest.mark.requirement("REQ-LIFE-013", "REQ-NRG-016", "REQ-NRG-019")
@pytest.mark.parametrize(
    ("stored_device_counter", "device_counter", "expected"),
    [
        pytest.param(
            100,
            100,
            100.3,
            id="unchanged",
            marks=pytest.mark.requirement("REQ-NRG-008"),
        ),
        pytest.param(
            100,
            102,
            102.3,
            id="plausible-increase",
            marks=pytest.mark.requirement("REQ-NRG-008"),
        ),
        pytest.param(
            100,
            1,
            100.3,
            id="device-reset",
            marks=pytest.mark.requirement("REQ-NRG-008"),
        ),
        pytest.param(
            100,
            10000,
            100.3,
            id="implausible-increase",
            marks=pytest.mark.requirement("REQ-NRG-008"),
        ),
        pytest.param(
            None,
            104,
            100.3,
            id="missing-stored-device",
            marks=pytest.mark.requirement("REQ-NRG-007", "REQ-NRG-011"),
        ),
        pytest.param(
            None,
            10000,
            100.3,
            id="missing-stored-device-large-increase",
            marks=pytest.mark.requirement("REQ-NRG-007", "REQ-NRG-011"),
        ),
    ],
)
@pytest.mark.asyncio
async def test_restart_restores_saved_energy(
    coordinator: RemkoCoordinator,
    hass_storage: dict[str, Any],
    freezer: FrozenDateTimeFactory,
    stored_device_counter: int | None,
    device_counter: int,
    expected: float,
) -> None:
    """Restore energy and add a plausible counter difference once."""
    # Vor dem Neustart wurden 100,3 kWh berechnete Energie gespeichert.
    # Je nach Testfall ist der gespeicherte Gerätezähler vorhanden oder fehlt.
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
    hass_storage[STORAGE_KEY] = {"version": STORAGE_VERSION, "data": stored_data}
    coordinator._async_read_raw_pump_data = AsyncMock(
        return_value={5105: f"{device_counter:08X}", 5320: "0024"}
    )
    timestamp = stored_at + timedelta(hours=1)
    freezer.move_to(timestamp)

    # Beim ersten Abruf nach einer Stunde wird eine plausible Differenz ergänzt.
    # Bei fehlendem Vergleichswert, Reset oder unplausiblem Anstieg bleiben 100,3 kWh.
    await coordinator.async_load_storage()

    result = await coordinator._async_update_data()

    assert result["energy_electrical"].phys_value == pytest.approx(expected)
    assert result["energy_electrical_raw"].phys_value == device_counter

    # Ein erstmals verfügbarer Gerätezähler wird zusammen mit der Energie gespeichert.
    saved = hass_storage[STORAGE_KEY]["data"]
    if stored_device_counter is None:
        assert saved["energy_electrical"]["phys_value"] == pytest.approx(expected)
        assert saved["energy_electrical_raw"]["phys_value"] == device_counter
        assert datetime.fromisoformat(saved["timestamp"]) == timestamp
    else:
        assert saved == stored_data

    # Der nächste Abruf addiert bei 3600 W und 20 s nur die neuen 0,02 kWh.
    # So wird geprüft, dass die wiederhergestellte Differenz nur einmal eingeht.
    freezer.move_to(timestamp + timedelta(seconds=20))
    result = await coordinator._async_update_data()

    assert result["energy_electrical"].phys_value == pytest.approx(expected + 0.02)
    assert hass_storage[STORAGE_KEY]["data"] == saved


@pytest.mark.requirement("REQ-NRG-013", "REQ-NRG-023", "REQ-NRG-026")
@pytest.mark.asyncio
@pytest.mark.parametrize(
    "raw_counter", [None, 42], ids=["nur Energie", "mit Gerätezähler"]
)
async def test_storage_flush_persists_snapshot_and_clears_dirty_flag(
    coordinator: RemkoCoordinator,
    hass_storage: dict[str, Any],
    raw_counter: int | None,
) -> None:
    """Save a copy of the snapshot and mark storage as current."""
    # Ein neuer Snapshot enthält Energie und Leistung, die Energie ist ungespeichert.
    coordinator._storage_dirty = True
    timestamp = datetime(2026, 9, 11, 12, 0, tzinfo=UTC)
    data = {
        "energy_electrical": DeviceValue("energy_electrical", 42.5),
        "power": DeviceValue("power", 1200),
    }
    if raw_counter is not None:
        data["energy_electrical_raw"] = DeviceValue(
            "energy_electrical_raw", raw_counter
        )
    coordinator.last_snapshot = CoordinatorSnapshot(data, timestamp)

    await coordinator._async_storage_flush(timestamp)

    # Gespeichert werden Zeitstempel und Energie, da die Leistung kein Speicherwert ist.
    expected = {
        "timestamp": timestamp.isoformat(),
        "energy_electrical": {
            "key": "energy_electrical",
            "phys_value": 42.5,
            "raw_value": None,
        },
    }
    if raw_counter is not None:
        expected["energy_electrical_raw"] = {
            "key": "energy_electrical_raw",
            "phys_value": raw_counter,
            "raw_value": None,
        }
    assert hass_storage[STORAGE_KEY]["data"] == expected
    assert set(coordinator._last_stored_energies.data) == set(expected) - {"timestamp"}
    assert coordinator._last_stored_energies.timestamp == timestamp
    assert coordinator._storage_dirty is False


@pytest.mark.requirement("REQ-NRG-026")
@pytest.mark.asyncio
async def test_storage_flush_keeps_new_snapshot_dirty_during_save(
    coordinator: RemkoCoordinator,
) -> None:
    """Keep newer measurements pending when they arrive during a save."""
    # Der erste Speichervorgang beginnt mit 42,0 kWh und wird künstlich angehalten.
    coordinator._storage_dirty = True
    timestamp = datetime(2026, 9, 11, 12, 0, tzinfo=UTC)
    coordinator.last_snapshot = CoordinatorSnapshot(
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
        # Während des Speicherns liefert der nächste Abruf bereits 42,1 kWh.
        coordinator.last_snapshot = CoordinatorSnapshot(
            {"energy_electrical": DeviceValue("energy_electrical", 42.1)},
            timestamp + timedelta(seconds=20),
        )
        coordinator._storage_dirty = True
    finally:
        finish_save.set()
        await flush

    # Der neuere Snapshot muss für den folgenden Speichervorgang vorgemerkt bleiben.
    assert saved[0]["energy_electrical"]["phys_value"] == 42.0
    assert coordinator._storage_dirty is True

    await coordinator._async_storage_flush(timestamp + timedelta(seconds=20))
    assert saved[1]["energy_electrical"]["phys_value"] == 42.1
    assert coordinator._storage_dirty is False


@pytest.mark.requirement("REQ-NRG-014")
@pytest.mark.asyncio
async def test_storage_flush_does_nothing_when_clean_or_without_snapshot(
    coordinator: RemkoCoordinator,
    hass_storage: dict[str, Any],
) -> None:
    """Save only an existing snapshot with unsaved changes."""
    # Es gibt zuerst keine Änderungen und anschließend noch keinen gültigen Snapshot.
    coordinator._storage_dirty = False

    await coordinator._async_storage_flush(datetime.now(UTC))
    coordinator._storage_dirty = True
    await coordinator._async_storage_flush(datetime.now(UTC))

    # In beiden Fällen darf kein Speichervorgang ausgelöst werden.
    assert STORAGE_KEY not in hass_storage
    assert coordinator._storage_dirty is True


@pytest.mark.requirement("REQ-NRG-015")
@pytest.mark.asyncio
async def test_storage_flush_keeps_dirty_flag_when_save_fails(
    coordinator: RemkoCoordinator,
) -> None:
    """Keep an unsuccessful save pending for the next attempt."""
    # Ein fehlgeschlagener Schreibvorgang wird durch einen vollen Datenträger simuliert.
    coordinator._store.async_save = AsyncMock(side_effect=OSError("disk full"))
    coordinator._storage_dirty = True
    timestamp = datetime(2026, 9, 11, 12, 0, tzinfo=UTC)
    coordinator.last_snapshot = CoordinatorSnapshot(
        {"energy_electrical": DeviceValue("energy_electrical", 42.5)}, timestamp
    )

    with pytest.raises(OSError, match="disk full"):
        await coordinator._async_storage_flush(timestamp)

    # Der Energiewert muss für einen späteren Speicherversuch vorgemerkt bleiben.
    assert coordinator._storage_dirty is True


@pytest.mark.requirement("REQ-NRG-016")
@pytest.mark.asyncio
async def test_load_storage_restores_energy_and_timestamp(
    coordinator: RemkoCoordinator,
    hass_storage: dict[str, Any],
) -> None:
    """Load the saved counter and timestamp into a snapshot."""
    # Die gespeicherten JSON-Daten enthalten den Zählerwert und den ISO-Zeitstempel.
    timestamp = datetime(2026, 9, 11, 12, 0, tzinfo=UTC)
    hass_storage[STORAGE_KEY] = {
        "version": STORAGE_VERSION,
        "data": {
            "timestamp": timestamp.isoformat(),
            "energy_electrical": {
                "key": "energy_electrical",
                "phys_value": 12.5,
                "raw_value": None,
            },
        },
    }

    await coordinator.async_load_storage()

    # Beim Laden werden Messwert und Zeitstempel wieder zu einem Snapshot aufgebaut.
    assert coordinator._last_stored_energies == CoordinatorSnapshot(
        {"energy_electrical": DeviceValue("energy_electrical", 12.5)}, timestamp
    )


@pytest.mark.requirement("REQ-NRG-012")
@pytest.mark.asyncio
async def test_update_registers_storage_timer_only_once(
    coordinator: RemkoCoordinator,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Create a single shared storage timer across multiple polls."""
    # Der Coordinator startet mit einem gespeicherten Energiewert und ohne Timer.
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


@pytest.mark.requirement("REQ-NRG-017", "REQ-NRG-025")
@pytest.mark.asyncio
async def test_shutdown_cancels_timer_and_flushes_dirty_energy(
    coordinator: RemkoCoordinator,
) -> None:
    """Cancel the timer and save the last energy value during unload."""
    # Beim Beenden ist der Timer aktiv und es gibt noch ungespeicherte Energie.
    coordinator._unsub_storage = MagicMock()
    coordinator._storage_dirty = True
    coordinator._async_storage_flush = AsyncMock()

    await coordinator.async_client_shutdown()

    # Der letzte Zählerstand wird gespeichert und der Timer abgemeldet.
    coordinator._async_storage_flush.assert_awaited_once()
    assert coordinator._unsub_storage is None
