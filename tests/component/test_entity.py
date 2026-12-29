"""Component tests for entity display, target values and availability."""

from dataclasses import replace
from unittest.mock import AsyncMock

import pytest

from custom_components.remko_http.button import RemkoButtonEntity
from custom_components.remko_http.const import DOMAIN
from custom_components.remko_http.coordinator import RemkoCoordinator
from custom_components.remko_http.definitions import (
    BUTTONS,
    CALCULATED_ENERGY_SENSORS,
    ENERGY_SENSORS,
    HOT_WATER_SENSORS,
    NUMBERS,
    SELECTORS,
    SENSORS,
)
from custom_components.remko_http.entity import RemkoBaseEntity
from custom_components.remko_http.messages import MESSAGE_SENSORS
from custom_components.remko_http.models import RemkoBaseDef, RemkoSensorDef
from custom_components.remko_http.number import RemkoNumber
from custom_components.remko_http.remko_enums import DeviceValue, HotWaterReqState
from custom_components.remko_http.select import RemkoSelectEntity
from custom_components.remko_http.sensor import RemkoSensor
from custom_components.remko_http.water_heater import RemkoWaterHeater
from homeassistant.const import ATTR_TEMPERATURE
from tests.ha_test_helpers import MockConfigEntry


@pytest.mark.requirement("REQ-ENT-004")
@pytest.mark.parametrize(
    ("entity_class", "definition", "visible"),
    [
        pytest.param(RemkoButtonEntity, BUTTONS[0], True, id="button"),
        pytest.param(RemkoSelectEntity, SELECTORS[0], True, id="select"),
        pytest.param(RemkoNumber, NUMBERS[0], False, id="number"),
        pytest.param(RemkoSensor, SENSORS[0], True, id="sensor"),
        pytest.param(
            RemkoSensor, CALCULATED_ENERGY_SENSORS[0], True, id="calculated_energy"
        ),
        pytest.param(RemkoSensor, ENERGY_SENSORS[0], True, id="device_energy"),
        pytest.param(RemkoWaterHeater, HOT_WATER_SENSORS[0], True, id="water_heater"),
    ],
)
def test_entity_registry_visibility_default(
    coordinator: RemkoCoordinator,
    remko_entry: MockConfigEntry,
    entity_class: type[RemkoBaseEntity],
    definition: RemkoBaseDef,
    visible: bool,
) -> None:
    """Apply the defined default visibility and allow overrides."""
    entity = entity_class(coordinator, definition, remko_entry)
    override = replace(definition, visible_by_default=not visible)
    overridden_entity = entity_class(coordinator, override, remko_entry)

    assert entity.entity_registry_visible_default is visible
    assert overridden_entity.entity_registry_visible_default is (not visible)


@pytest.mark.requirement("REQ-ENT-014")
@pytest.mark.parametrize(
    "definition",
    [
        pytest.param(SENSORS[0], id="sensor"),
        pytest.param(CALCULATED_ENERGY_SENSORS[0], id="calculated_energy"),
        pytest.param(ENERGY_SENSORS[0], id="device_energy"),
    ],
)
def test_sensor_uses_zero_display_precision(
    coordinator: RemkoCoordinator,
    remko_entry: MockConfigEntry,
    definition: RemkoSensorDef,
) -> None:
    """Pass through a configured display precision of zero decimal places."""
    entity = RemkoSensor(
        coordinator, replace(definition, display_precision=0), remko_entry
    )

    assert entity.suggested_display_precision == 0


@pytest.mark.requirement("REQ-ENT-018", "REQ-ENT-021")
@pytest.mark.parametrize(
    "definition",
    [
        pytest.param(definition, id=definition.key)
        for definition in (
            *SENSORS,
            *CALCULATED_ENERGY_SENSORS,
            *ENERGY_SENSORS,
            *MESSAGE_SENSORS,
        )
    ],
)
def test_sensor_device_and_state_class(
    coordinator: RemkoCoordinator,
    remko_entry: MockConfigEntry,
    definition: RemkoSensorDef,
) -> None:
    """Verify sensor device and state classes against their definitions.

    Construct each configured sensor with the mock coordinator and config
    entry. Check both class properties, including definitions that omit one
    or both classes and therefore expect None.
    """
    entity = RemkoSensor(coordinator, definition, remko_entry)

    assert entity.device_class == definition.device_class
    assert entity.state_class == definition.state_class


@pytest.mark.requirement("REQ-CTRL-002", "REQ-CTRL-012")
@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("temperature", "expected"), [(30, 35), (53.5, 53.5), (85, 80)]
)
async def test_water_heater_sets_target_temperature(
    coordinator: RemkoCoordinator,
    remko_entry: MockConfigEntry,
    temperature: float,
    expected: float,
) -> None:
    """Clamp the hot water target temperature to the allowed register values."""
    coordinator.async_write_to_pump = AsyncMock()
    entity = RemkoWaterHeater(coordinator, HOT_WATER_SENSORS[0], remko_entry)
    number = next(number for number in NUMBERS if number.key == "set_water_temp_req")

    await entity.async_set_temperature(**{ATTR_TEMPERATURE: temperature})

    coordinator.async_write_to_pump.assert_awaited_once_with(number, expected)


@pytest.fixture
def heat_warm_water_button(
    coordinator: RemkoCoordinator, remko_entry: MockConfigEntry
) -> tuple[RemkoCoordinator, RemkoButtonEntity]:
    """Erzeuge den Warmwasserbutton mit gültigen Messwerten und 50 °C Sollwert."""
    coordinator.data = {
        "action_heat_warm_water": DeviceValue("action_heat_warm_water", 0),
        "water_temp_req": DeviceValue("water_temp_req", 50.0),
        "water_temp": DeviceValue("water_temp", 49.8),
        "hot_water_req_state": DeviceValue(
            "hot_water_req_state", HotWaterReqState.STANDBY
        ),
    }
    entity = RemkoButtonEntity(
        coordinator,
        BUTTONS[0],
        remko_entry,
    )
    return coordinator, entity


@pytest.mark.requirement("REQ-ENT-006")
@pytest.mark.parametrize(
    ("entity_class", "definition", "key"),
    [
        (RemkoSensor, SENSORS[0], "cold_hotter_state"),
        (RemkoNumber, NUMBERS[0], "cold_hotter_state"),
        (RemkoSelectEntity, SELECTORS[0], "room_climate_mode"),
    ],
    ids=["sensor", "number", "select"],
)
def test_entity_availability_requires_successful_update(
    coordinator: RemkoCoordinator,
    remko_entry: MockConfigEntry,
    entity_class: type[RemkoBaseEntity],
    definition: RemkoBaseDef,
    key: str,
) -> None:
    """Require a successful update and coordinator data for entity availability."""
    coordinator.data = {key: DeviceValue(key, 0)}
    entity = entity_class(coordinator, definition, remko_entry)

    assert entity.available is True

    coordinator.last_update_success = False
    assert entity.available is False

    coordinator.last_update_success = True
    coordinator.data = {}
    assert entity.available is True

    coordinator.data = {key: DeviceValue(key, None)}
    assert entity.available is True

    coordinator.data = None
    assert entity.available is False


@pytest.mark.requirement("REQ-ENT-007", "REQ-ENT-010")
@pytest.mark.parametrize(
    ("entity_class", "definition", "key"),
    [
        (RemkoSensor, SENSORS[0], "cold_hotter_state"),
        (RemkoNumber, NUMBERS[0], "cold_hotter_state"),
    ],
    ids=["sensor", "number"],
)
def test_numeric_entity_returns_none_when_current_value_is_missing(
    coordinator: RemkoCoordinator,
    remko_entry: MockConfigEntry,
    entity_class: type[RemkoBaseEntity],
    definition: RemkoBaseDef,
    key: str,
) -> None:
    """Return no stale measurement when the current sensor value is missing."""
    coordinator.data = {key: DeviceValue(key, 12.5)}
    entity = entity_class(
        coordinator,
        definition,
        remko_entry,
    )

    assert entity.native_value is not None

    coordinator.data = {}
    assert entity.native_value is None

    coordinator.data = None
    assert entity.native_value is None


@pytest.mark.parametrize(
    ("target_temperature", "actual_temperature", "request_state", "expected"),
    [
        pytest.param(
            50.0,
            40.0,
            HotWaterReqState.STANDBY,
            True,
            marks=pytest.mark.requirement("REQ-CTRL-013", "REQ-CTRL-014"),
        ),
        pytest.param(
            50.0,
            49.8,
            HotWaterReqState.STANDBY,
            True,
            marks=pytest.mark.requirement("REQ-CTRL-013", "REQ-CTRL-014"),
        ),
        pytest.param(
            50.0,
            49.5,
            HotWaterReqState.STANDBY,
            True,
            marks=pytest.mark.requirement("REQ-CTRL-013", "REQ-CTRL-014"),
        ),
        pytest.param(
            50.0,
            49.8,
            HotWaterReqState.ACTIVE,
            False,
            marks=pytest.mark.requirement("REQ-CTRL-015"),
        ),
        pytest.param(
            50.0,
            50.0,
            HotWaterReqState.STANDBY,
            False,
            marks=pytest.mark.requirement("REQ-CTRL-014"),
        ),
        pytest.param(
            50.0,
            60.0,
            HotWaterReqState.STANDBY,
            False,
            marks=pytest.mark.requirement("REQ-CTRL-014"),
        ),
        pytest.param(
            50.0,
            40.0,
            HotWaterReqState.ACTIVE,
            False,
            marks=pytest.mark.requirement("REQ-CTRL-015"),
        ),
        pytest.param(
            None,
            40.0,
            HotWaterReqState.STANDBY,
            False,
            marks=pytest.mark.requirement("REQ-CTRL-013"),
        ),
        pytest.param(
            50.0,
            None,
            HotWaterReqState.STANDBY,
            False,
            marks=pytest.mark.requirement("REQ-CTRL-013"),
        ),
        pytest.param(
            50.0,
            40.0,
            None,
            False,
            marks=pytest.mark.requirement("REQ-CTRL-013", "REQ-CTRL-015"),
        ),
    ],
)
def test_heat_warm_water_button_availability(
    heat_warm_water_button,
    target_temperature,
    actual_temperature,
    request_state,
    expected,
) -> None:
    """Determine initial button availability using the target temperature."""
    coordinator, entity = heat_warm_water_button
    coordinator.data["water_temp_req"].phys_value = target_temperature
    coordinator.data["water_temp"].phys_value = actual_temperature
    coordinator.data["hot_water_req_state"].phys_value = request_state

    assert entity.available is expected
    assert entity.available is expected

    coordinator.last_update_success = False
    assert entity.available is False

    coordinator.data = None
    assert entity.available is False


@pytest.mark.requirement("REQ-CTRL-014")
def test_heat_warm_water_button_hysteresis(heat_warm_water_button) -> None:
    """Preserve the previous button availability within the hysteresis band."""
    coordinator, entity = heat_warm_water_button

    for actual, expected in [
        (49.8, True),
        (50.0, False),
        (50.1, False),
        (49.8, False),
        (49.6, False),
        (49.5, True),
        (49.4, True),
        (49.8, True),
        (50.0, False),
    ]:
        coordinator.data["water_temp"].phys_value = actual

        assert entity.available is expected, f"Unexpected availability at {actual} °C"
        assert entity.available is expected, "Repeated reads must remain stable"


@pytest.mark.requirement("REQ-CTRL-014", "REQ-CTRL-015")
@pytest.mark.parametrize("request_state", [HotWaterReqState.ACTIVE, None])
def test_heat_warm_water_button_request_resets_availability(
    heat_warm_water_button, request_state
) -> None:
    """Enable the button again only at the lower hysteresis threshold."""
    coordinator, entity = heat_warm_water_button
    assert entity.available is True

    coordinator.data["hot_water_req_state"].phys_value = request_state
    assert entity.available is False

    coordinator.data["hot_water_req_state"].phys_value = HotWaterReqState.STANDBY
    assert entity.available is False
    assert entity.available is False

    coordinator.data["water_temp"].phys_value = 49.5
    assert entity.available is True

    coordinator.data["water_temp"].phys_value = 49.8
    assert entity.available is True


@pytest.mark.requirement("REQ-CTRL-013", "REQ-CTRL-016")
@pytest.mark.parametrize("previous", [True, False])
@pytest.mark.parametrize(
    "interruption",
    ["failed_update", "missing_data", "missing_temperature", "null_temperature"],
)
def test_heat_warm_water_button_preserves_availability_after_data_interruption(
    heat_warm_water_button, previous: bool, interruption: str
) -> None:
    """Preserve the hysteresis state when measurements are temporarily missing."""
    coordinator, entity = heat_warm_water_button
    coordinator.data["water_temp"].phys_value = 49.8 if previous else 50.0
    assert entity.available is previous
    healthy_data = dict(coordinator.data)

    if interruption == "failed_update":
        coordinator.last_update_success = False
    elif interruption == "missing_data":
        coordinator.data = None
    elif interruption == "missing_temperature":
        del coordinator.data["water_temp"]
    else:
        coordinator.data["water_temp"] = DeviceValue("water_temp", None)

    assert entity.available is False
    assert entity.available is False

    coordinator.last_update_success = True
    coordinator.data = healthy_data
    coordinator.data["water_temp"].phys_value = 49.8
    assert entity.available is previous
    assert entity.available is previous


@pytest.mark.requirement("REQ-CTRL-013", "REQ-CTRL-016")
@pytest.mark.parametrize(
    "missing_key",
    ["action_heat_warm_water", "water_temp_req", "water_temp", "hot_water_req_state"],
)
def test_heat_warm_water_button_unavailable_when_dependency_is_missing(
    heat_warm_water_button, missing_key: str
) -> None:
    """Mark the button unavailable when required measurements are missing."""
    coordinator, entity = heat_warm_water_button
    del coordinator.data[missing_key]

    assert entity.available is False


@pytest.mark.requirement("REQ-CTRL-013", "REQ-CTRL-016")
def test_heat_warm_water_button_unavailable_when_action_value_is_unknown(
    heat_warm_water_button,
) -> None:
    """Mark the button unavailable when its action value is unknown."""
    coordinator, entity = heat_warm_water_button
    coordinator.data["action_heat_warm_water"] = DeviceValue(
        "action_heat_warm_water", None
    )

    assert entity.available is False


@pytest.mark.requirement("REQ-HTTP-001", "REQ-ENT-003")
@pytest.mark.parametrize(
    ("host", "expected"),
    [("192.168.1.50", "192.168.1.50"), ("2001:0db8::1", "[2001:db8::1]")],
)
def test_entity_configuration_url_uses_normalized_host(
    coordinator: RemkoCoordinator, host: str, expected: str
) -> None:
    """Use the same normalized IP address in the device link and CGI client."""
    entry = MockConfigEntry(domain=DOMAIN, data={"host": host})
    entity = RemkoSensor(coordinator, SENSORS[0], entry)

    device_info = entity.device_info
    configuration_url = (
        device_info["configuration_url"]
        if isinstance(device_info, dict)
        else device_info.configuration_url
    )

    assert configuration_url == f"http://{expected}/"
