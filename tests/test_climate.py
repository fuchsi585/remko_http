"""Tests für Raumklima, Sollwertgrenzen und Klimaaktionen."""

from collections.abc import Callable
from unittest.mock import AsyncMock

import pytest
from pytest_homeassistant.common import MockConfigEntry

from custom_components.remko_http.climate import RemkoClimate
from custom_components.remko_http.const import CLIMATE_SENSORS, DOMAIN, NUMBERS
from custom_components.remko_http.coordinator import RemkoCoordinator
from custom_components.remko_http.remko_enums import DeviceValue, RoomClimateMode
from homeassistant.components.climate import ClimateEntityFeature, HVACMode
from homeassistant.const import (
    ATTR_TEMPERATURE,
    STATE_UNAVAILABLE,
    STATE_UNKNOWN,
    UnitOfTemperature,
)
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError


@pytest.fixture
def climate(
    coordinator: RemkoCoordinator, remko_entry: MockConfigEntry
) -> RemkoClimate:
    """Erzeuge die Klimaentität für gezielte Tests ihrer Eingabevalidierung."""
    coordinator.async_write_to_pump = AsyncMock()
    return RemkoClimate(coordinator, CLIMATE_SENSORS[0], remko_entry)


async def test_climate_displays_room_temperatures_and_controls(
    hass: HomeAssistant,
    setup_remko: MockConfigEntry,
    remko_entity_id: Callable[[str, str], str],
) -> None:
    """Prüfe Temperaturen, Sollwertgrenzen und Verfügbarkeit im Entitätszustand."""
    entity_id = remko_entity_id("climate", "room_temp")
    state = hass.states.get(entity_id)
    assert state.state == HVACMode.AUTO
    assert state.attributes["temperature_unit"] == UnitOfTemperature.CELSIUS
    assert state.attributes["current_temperature"] == 21.3
    assert state.attributes["temperature"] == 21.5
    assert state.attributes["min_temp"] == 10
    assert state.attributes["max_temp"] == 30
    assert state.attributes["target_temp_step"] == 0.5
    assert (
        state.attributes["supported_features"]
        == ClimateEntityFeature.TARGET_TEMPERATURE
    )
    assert set(state.attributes["hvac_modes"]) == {
        HVACMode.AUTO,
        HVACMode.HEAT,
        HVACMode.OFF,
        HVACMode.COOL,
    }

    coordinator = setup_remko.runtime_data
    coordinator.async_set_updated_data(
        {**coordinator.data, "cold_hotter_state": DeviceValue("cold_hotter_state", 2.5)}
    )
    assert hass.states.get(entity_id).attributes["temperature"] == 22.5
    values = dict(coordinator.data)
    del values["cold_hotter_state"]
    coordinator.async_set_updated_data(values)
    assert hass.states.get(entity_id).attributes["temperature"] == 22.0

    coordinator.last_update_success = False
    coordinator.async_update_listeners()
    assert hass.states.get(entity_id).state == STATE_UNAVAILABLE
    coordinator.async_set_updated_data({})
    state = hass.states.get(entity_id)
    assert state.state == STATE_UNKNOWN
    assert state.attributes.get("current_temperature") is None
    assert state.attributes.get("temperature") is None


@pytest.mark.parametrize(
    ("target", "offset"),
    [(9, -10), (17.5, -2.5), (22.5, 2.5), (31, 10)],
    ids=["unter Minimum", "kälter", "wärmer", "über Maximum"],
)
async def test_climate_writes_the_existing_temperature_offset(
    climate: RemkoClimate, target: float, offset: float
) -> None:
    """Begrenze Sollwerte und überführe sie in die negative oder positive Anpassung."""
    await climate.async_set_temperature(**{ATTR_TEMPERATURE: target})
    climate.coordinator.async_write_to_pump.assert_awaited_once_with(NUMBERS[0], offset)


@pytest.mark.parametrize(
    ("room_mode", "hvac_mode"),
    [
        (RoomClimateMode.AUTO, HVACMode.AUTO),
        (RoomClimateMode.HEATING, HVACMode.HEAT),
        (RoomClimateMode.STANDBY, HVACMode.OFF),
        (RoomClimateMode.COOLING, HVACMode.COOL),
    ],
    ids=["Automatik", "Heizen", "Standby", "Kühlen"],
)
async def test_climate_reads_and_writes_the_room_mode(
    hass: HomeAssistant,
    setup_remko: MockConfigEntry,
    remko_entity_id: Callable[[str, str], str],
    remko_http: AsyncMock,
    room_mode: RoomClimateMode,
    hvac_mode: HVACMode,
) -> None:
    """Lies und schreibe die Zuordnung der REMKO- und HA-Betriebsarten."""
    entity_id = remko_entity_id("climate", "room_temp")
    coordinator = setup_remko.runtime_data
    coordinator.async_set_updated_data(
        {
            **coordinator.data,
            "room_climate_mode": DeviceValue("room_climate_mode", room_mode),
        }
    )
    assert hass.states.get(entity_id).state == hvac_mode
    remko_http.reset_mock()

    await hass.services.async_call(
        "climate",
        "set_hvac_mode",
        {"entity_id": entity_id, "hvac_mode": hvac_mode},
        blocking=True,
    )
    assert [
        request.kwargs["json"]["values"]
        for request in remko_http.await_args_list
        if "values" in request.kwargs["json"]
    ] == [{"1088": room_mode.hex_value}]
    assert hass.states.get(entity_id).state == hvac_mode


@pytest.mark.usefixtures("setup_remko")
async def test_climate_set_temperature_can_also_change_mode(
    hass: HomeAssistant,
    remko_entity_id: Callable[[str, str], str],
    remko_http: AsyncMock,
) -> None:
    """Schreibe bei einem Kombiaufruf zuerst die Betriebsart und dann den Sollwert."""
    entity_id = remko_entity_id("climate", "room_temp")
    remko_http.reset_mock()
    await hass.services.async_call(
        "climate",
        "set_temperature",
        {"entity_id": entity_id, "temperature": 21.5, "hvac_mode": HVACMode.HEAT},
        blocking=True,
    )
    assert [
        request.kwargs["json"]["values"]
        for request in remko_http.await_args_list
        if "values" in request.kwargs["json"]
    ] == [{"1088": RoomClimateMode.HEATING.hex_value}, {"1946": "000F"}]
    state = hass.states.get(entity_id)
    assert state.state == HVACMode.HEAT
    assert state.attributes["temperature"] == 21.5


async def test_climate_rejects_an_unsupported_mode(climate: RemkoClimate) -> None:
    """Lehne einen nicht unterstützten Modus mit übersetzbarem Fehler ab."""
    with pytest.raises(ServiceValidationError) as error:
        await climate.async_set_hvac_mode(HVACMode.DRY)
    assert error.value.translation_domain == DOMAIN
    assert error.value.translation_key == "unsupported_room_climate_mode"
    assert error.value.translation_placeholders == {"hvac_mode": "dry"}
    climate.coordinator.async_write_to_pump.assert_not_awaited()
