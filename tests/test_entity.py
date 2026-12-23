"""Tests für Anzeige, Sollwerte und Verfügbarkeit der REMKO-Entitäten."""

from collections.abc import Callable
from dataclasses import replace
from unittest.mock import AsyncMock

import pytest

from custom_components.remko_http.button import RemkoButtonEntity
from custom_components.remko_http.const import (
    BUTTONS,
    DOMAIN,
    ENERGY_SENSORS,
    EVENT_MESSAGES_CHANGED,
    HOT_WATER_SENSORS,
    NUMBERS,
    SELECTORS,
    SENSORS,
)
from custom_components.remko_http.coordinator import RemkoCoordinator
from custom_components.remko_http.entity import RemkoBaseEntity
from custom_components.remko_http.models import RemkoBaseDef, RemkoSensorDef
from custom_components.remko_http.number import RemkoNumber
from custom_components.remko_http.remko_enums import DeviceValue, HotWaterReqState
from custom_components.remko_http.select import RemkoSelectEntity
from custom_components.remko_http.sensor import RemkoSensor
from custom_components.remko_http.water_heater import RemkoWaterHeater
from homeassistant.const import (
    ATTR_TEMPERATURE,
    EVENT_LOGBOOK_ENTRY,
    STATE_UNAVAILABLE,
    STATE_UNKNOWN,
    UnitOfTemperature,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from tests.ha_test_helpers import MockConfigEntry, async_capture_events


@pytest.mark.parametrize(
    ("entity_class", "definition", "visible"),
    [
        pytest.param(RemkoButtonEntity, BUTTONS[0], True, id="button"),
        pytest.param(RemkoSelectEntity, SELECTORS[0], True, id="select"),
        pytest.param(RemkoNumber, NUMBERS[0], False, id="number"),
        pytest.param(RemkoSensor, SENSORS[0], True, id="sensor"),
        pytest.param(RemkoSensor, ENERGY_SENSORS[0], True, id="energy_sensor"),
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
    """Übernimm die definierte Sichtbarkeit und erlaube abweichende Vorgaben."""
    entity = entity_class(coordinator, definition, remko_entry)
    override = replace(definition, visible_by_default=not visible)
    overridden_entity = entity_class(coordinator, override, remko_entry)

    assert entity.entity_registry_visible_default is visible
    assert overridden_entity.entity_registry_visible_default is (not visible)


@pytest.mark.parametrize("definition", [SENSORS[0], ENERGY_SENSORS[0]])
def test_sensor_uses_zero_display_precision(
    coordinator: RemkoCoordinator,
    remko_entry: MockConfigEntry,
    definition: RemkoSensorDef,
) -> None:
    """Übermittle eine konfigurierte Anzeigegenauigkeit von null Nachkommastellen."""
    entity = RemkoSensor(
        coordinator, replace(definition, display_precision=0), remko_entry
    )

    assert entity.suggested_display_precision == 0


async def test_message_changes_share_the_sensor_state_context(
    hass: HomeAssistant,
    setup_remko: MockConfigEntry,
    remko_entity_id: Callable[[str, str], str],
) -> None:
    """Ordne Meldungsänderungen dem Zustandswechsel der Entität zu."""
    hass.config.components.add("logbook")
    coordinator: RemkoCoordinator = setup_remko.runtime_data
    key = "operation_messages"
    entity_id = remko_entity_id("sensor", key)
    events = async_capture_events(hass, EVENT_MESSAGES_CHANGED)
    direct_log_entries = async_capture_events(hass, EVENT_LOGBOOK_ENTRY)

    coordinator.async_set_updated_data({key: DeviceValue(key, 0, "00", ())})
    await hass.async_block_till_done()
    assert not events

    active = DeviceValue(key, 2, "01", (6001, 6002))
    coordinator.async_set_updated_data({key: active})
    await hass.async_block_till_done()

    assert len(events) == 1
    assert events[0].data == {
        "description": (
            "DHW demand (6001) - active · Heat pump compressor start (6002) - active"
        )
    }
    state = hass.states.get(entity_id)
    assert state.state == "2 messages"
    assert state.context.id == events[0].context.id

    coordinator.async_set_updated_data({key: active})
    await hass.async_block_till_done()
    assert len(events) == 1

    coordinator.async_set_updated_data(
        {key: DeviceValue(key, 0, "00", (), (6001, 6002))}
    )
    await hass.async_block_till_done()
    assert len(events) == 2
    assert events[1].data == {
        "description": (
            "DHW demand (6001) - no longer active · "
            "Heat pump compressor start (6002) - no longer active"
        )
    }
    state = hass.states.get(entity_id)
    assert state.state == "No messages"
    assert state.context.id == events[1].context.id
    assert events[1].context.id != events[0].context.id

    coordinator.async_set_updated_data({key: DeviceValue(key, None, "02")})
    await hass.async_block_till_done()
    assert len(events) == 2
    state = hass.states.get(entity_id)
    assert state.state == STATE_UNKNOWN
    assert state.context.id != events[1].context.id
    assert not direct_log_entries


async def test_message_changes_with_unchanged_count_create_logbook_entry(
    hass: HomeAssistant,
    setup_remko: MockConfigEntry,
    remko_entity_id: Callable[[str, str], str],
) -> None:
    """Protokolliere einen Meldungswechsel trotz unverändertem Sensorzustand."""
    hass.config.components.add("logbook")
    coordinator: RemkoCoordinator = setup_remko.runtime_data
    key = "operation_messages"
    entity_id = remko_entity_id("sensor", key)
    events = async_capture_events(hass, EVENT_MESSAGES_CHANGED)
    direct_log_entries = async_capture_events(hass, EVENT_LOGBOOK_ENTRY)

    coordinator.async_set_updated_data({key: DeviceValue(key, 1, "01", (6001,))})
    await hass.async_block_till_done()

    assert hass.states.get(entity_id).state == "1 message"
    assert not events
    assert not direct_log_entries

    replacement = DeviceValue(key, 1, "01", (6002,), (6001,))
    coordinator.async_set_updated_data({key: replacement})
    await hass.async_block_till_done()

    assert len(events) == 1
    assert events[0].data == {
        "description": (
            "Heat pump compressor start (6002) - active · "
            "DHW demand (6001) - no longer active"
        )
    }

    assert len(direct_log_entries) == 1
    log_entry = direct_log_entries[0]
    assert log_entry.data["entity_id"] == entity_id
    assert log_entry.data["domain"] == DOMAIN
    assert log_entry.data["message"] == "1 message"

    state = hass.states.get(entity_id)
    assert state.state == "1 message"
    assert state.attributes["active_messages"] == [6002]
    assert log_entry.context.id == events[0].context.id == state.context.id

    coordinator.async_set_updated_data({key: replacement})
    await hass.async_block_till_done()
    assert len(events) == 1
    assert len(direct_log_entries) == 1


async def test_water_heater_exposes_temperatures_at_setup(
    hass: HomeAssistant,
    setup_remko: MockConfigEntry,
    entity_registry: er.EntityRegistry,
    remko_http: AsyncMock,
) -> None:
    """Prüfe Sollwert, Istwert und Betriebszustand der registrierten Entität."""
    entity_id = entity_registry.async_get_entity_id(
        "water_heater", DOMAIN, f"{setup_remko.entry_id}_hot_water"
    )
    assert entity_id is not None
    state = hass.states.get(entity_id)
    assert state.state == "standby"
    assert state.attributes["min_temp"] == 35
    assert state.attributes["max_temp"] == 80
    assert state.attributes["target_temp_step"] == 0.5
    assert state.attributes["current_temperature"] == 25.0
    assert state.attributes["temperature"] == 50

    remko_http.reset_mock()
    await hass.services.async_call(
        "water_heater",
        "set_temperature",
        {"entity_id": entity_id, "temperature": 53.5},
        blocking=True,
    )
    assert [
        request.kwargs["json"]["values"]
        for request in remko_http.await_args_list
        if "values" in request.kwargs["json"]
    ] == [{"1082": "0217"}]
    assert hass.states.get(entity_id).attributes["temperature"] == 53.5

    coordinator = setup_remko.runtime_data
    coordinator.async_set_updated_data(
        {
            "water_temp": DeviceValue("water_temp", 44.1),
            "water_temp_req": DeviceValue("water_temp_req", 50),
            "hot_water_req_state": DeviceValue(
                "hot_water_req_state", HotWaterReqState.ACTIVE
            ),
        }
    )
    state = hass.states.get(entity_id)
    assert state.state == "active"
    assert state.attributes["current_temperature"] == 44.1
    coordinator.async_set_updated_data(None)
    assert hass.states.get(entity_id).state == STATE_UNAVAILABLE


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
    """Begrenze den Warmwassersollwert auf die zulässigen Registerwerte."""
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
    """Bestimme die Verfügbarkeit aus Abfrageerfolg und eigenem Messwert."""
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
    """Liefere bei fehlendem aktuellem Messwert keinen alten Messwert."""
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
        (50.0, 40.0, HotWaterReqState.STANDBY, True),
        (50.0, 49.8, HotWaterReqState.STANDBY, True),
        (50.0, 49.5, HotWaterReqState.STANDBY, True),
        (50.0, 49.8, HotWaterReqState.ACTIVE, False),
        (50.0, 50.0, HotWaterReqState.STANDBY, False),
        (50.0, 60.0, HotWaterReqState.STANDBY, False),
        (50.0, 40.0, HotWaterReqState.ACTIVE, False),
        (None, 40.0, HotWaterReqState.STANDBY, False),
        (50.0, None, HotWaterReqState.STANDBY, False),
        (50.0, 40.0, None, False),
    ],
)
def test_heat_warm_water_button_availability(
    heat_warm_water_button,
    target_temperature,
    actual_temperature,
    request_state,
    expected,
) -> None:
    """Bestimme die anfängliche Button-Verfügbarkeit anhand des Sollwerts."""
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


def test_heat_warm_water_button_hysteresis(heat_warm_water_button) -> None:
    """Erhalte die vorherige Button-Verfügbarkeit innerhalb der Hysterese."""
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


@pytest.mark.parametrize("request_state", [HotWaterReqState.ACTIVE, None])
def test_heat_warm_water_button_request_resets_availability(
    heat_warm_water_button, request_state
) -> None:
    """Gib den Button erst an der unteren Hystereseschwelle wieder frei."""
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


@pytest.mark.parametrize("previous", [True, False])
@pytest.mark.parametrize(
    "interruption",
    ["failed_update", "missing_data", "missing_temperature", "null_temperature"],
)
def test_heat_warm_water_button_preserves_availability_after_data_interruption(
    heat_warm_water_button, previous: bool, interruption: str
) -> None:
    """Erhalte den Hysteresezustand bei vorübergehend fehlenden Messwerten."""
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


@pytest.mark.parametrize(
    "missing_key",
    ["action_heat_warm_water", "water_temp_req", "water_temp", "hot_water_req_state"],
)
def test_heat_warm_water_button_unavailable_when_dependency_is_missing(
    heat_warm_water_button, missing_key: str
) -> None:
    """Setze die Verfügbarkeit bei fehlenden benötigten Messwerten auf falsch."""
    coordinator, entity = heat_warm_water_button
    del coordinator.data[missing_key]

    assert entity.available is False


def test_heat_warm_water_button_unavailable_when_action_value_is_unknown(
    heat_warm_water_button,
) -> None:
    """Setze den Button ohne bekannten Aktionswert auf nicht verfügbar."""
    coordinator, entity = heat_warm_water_button
    coordinator.data["action_heat_warm_water"] = DeviceValue(
        "action_heat_warm_water", None
    )

    assert entity.available is False


@pytest.mark.parametrize(
    ("host", "expected"),
    [("192.168.1.50", "192.168.1.50"), ("2001:0db8::1", "[2001:db8::1]")],
)
def test_entity_configuration_url_uses_normalized_host(
    coordinator: RemkoCoordinator, host: str, expected: str
) -> None:
    """Nutze für den Gerätelink dieselbe normalisierte IP wie der CGI-Client."""
    entry = MockConfigEntry(domain=DOMAIN, data={"host": host})
    entity = RemkoSensor(coordinator, SENSORS[0], entry)

    device_info = entity.device_info
    configuration_url = (
        device_info["configuration_url"]
        if isinstance(device_info, dict)
        else device_info.configuration_url
    )

    assert configuration_url == f"http://{expected}/"
