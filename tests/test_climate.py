"""Tests for the REMKO room climate platform."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, call

import pytest
import pytest_asyncio

from custom_components.remko_http.climate import RemkoClimate, async_setup_entry
from custom_components.remko_http.const import DOMAIN, NUMBERS, SELECTORS
from custom_components.remko_http.remko_enums import DeviceValue, RoomClimateMode
from homeassistant.components.climate import (
    ATTR_HVAC_MODE,
    ClimateEntityFeature,
    HVACMode,
)
from homeassistant.const import ATTR_TEMPERATURE, UnitOfTemperature
from homeassistant.exceptions import ServiceValidationError


@pytest_asyncio.fixture
async def climate() -> tuple[SimpleNamespace, RemkoClimate]:
    """Set up the climate entity with a recent REMKO response."""
    coordinator = SimpleNamespace(
        data={
            "room_temp_act": DeviceValue("room_temp_act", 21.3),
            "room_temp_req": DeviceValue("room_temp_req", 22.0),
            "cold_hotter_state": DeviceValue("cold_hotter_state", 1.5),
            "room_climate_mode": DeviceValue("room_climate_mode", RoomClimateMode.AUTO),
        },
        last_update_success=True,
        async_write_to_pump=AsyncMock(),
    )
    entry = SimpleNamespace(
        entry_id="remko", data={"host": "192.168.1.50"}, runtime_data=coordinator
    )
    entities = []

    await async_setup_entry(SimpleNamespace(), entry, entities.extend)

    (entity,) = entities
    return coordinator, entity


@pytest.mark.asyncio
async def test_climate_displays_room_temperatures_and_controls(climate) -> None:
    """Verify temperatures, supported controls, and availability with missing data."""
    coordinator, entity = climate

    assert entity.available
    assert entity.native_temperature_unit == UnitOfTemperature.CELSIUS
    assert entity.native_current_temperature == 21.3
    assert entity.native_target_temperature == 21.5
    assert (entity.min_temp, entity.max_temp, entity.target_temperature_step) == (
        10,
        30,
        0.5,
    )
    assert entity.supported_features == ClimateEntityFeature.TARGET_TEMPERATURE
    assert set(entity.hvac_modes) == {
        HVACMode.AUTO,
        HVACMode.HEAT,
        HVACMode.OFF,
        HVACMode.COOL,
    }

    coordinator.data["cold_hotter_state"].phys_value = 2.5
    assert entity.native_target_temperature == 22.5

    del coordinator.data["cold_hotter_state"]
    assert entity.native_target_temperature == 22.0

    coordinator.last_update_success = False
    assert not entity.available

    coordinator.last_update_success = True
    coordinator.data = {}
    assert entity.available
    assert entity.native_current_temperature is None
    assert entity.native_target_temperature is None
    assert entity.hvac_mode is None


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("target", "offset"), [(9, -10), (17.5, -2.5), (22.5, 2.5), (31, 10)]
)
async def test_climate_writes_the_existing_temperature_offset(climate, target, offset):
    """Verify that requested setpoints are clamped and written as offsets."""
    coordinator, entity = climate
    number = next(number for number in NUMBERS if number.key == "set_cold_hotter")

    await entity.async_set_temperature(**{ATTR_TEMPERATURE: target})

    coordinator.async_write_to_pump.assert_awaited_once_with(number, offset)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("room_mode", "hvac_mode"),
    [
        (RoomClimateMode.AUTO, HVACMode.AUTO),
        (RoomClimateMode.HEATING, HVACMode.HEAT),
        (RoomClimateMode.STANDBY, HVACMode.OFF),
        (RoomClimateMode.COOLING, HVACMode.COOL),
    ],
)
async def test_climate_reads_and_writes_the_room_mode(climate, room_mode, hvac_mode):
    """Verify the mapping between the REMKO room mode and the HVAC mode."""
    coordinator, entity = climate
    selector = next(
        selector for selector in SELECTORS if selector.key == "set_room_climate_mode"
    )
    coordinator.data["room_climate_mode"].phys_value = room_mode

    assert entity.hvac_mode is hvac_mode

    await entity.async_set_hvac_mode(hvac_mode)

    coordinator.async_write_to_pump.assert_awaited_once_with(selector, room_mode)


@pytest.mark.asyncio
async def test_climate_set_temperature_can_also_change_mode(climate) -> None:
    """Verify that a combined request writes the mode before the setpoint."""
    coordinator, entity = climate

    await entity.async_set_temperature(
        **{ATTR_TEMPERATURE: 21.5, ATTR_HVAC_MODE: HVACMode.HEAT}
    )

    assert coordinator.async_write_to_pump.await_args_list == [
        call(SELECTORS[0], RoomClimateMode.HEATING),
        call(NUMBERS[0], 1.5),
    ]


@pytest.mark.asyncio
async def test_climate_rejects_an_unsupported_mode(
    climate: tuple[SimpleNamespace, RemkoClimate],
) -> None:
    """Verify that an unsupported HVAC mode is rejected before any write."""
    coordinator, entity = climate

    with pytest.raises(ServiceValidationError) as error:
        await entity.async_set_hvac_mode(HVACMode.DRY)

    assert error.value.translation_domain == DOMAIN
    assert error.value.translation_key == "unsupported_room_climate_mode"
    assert error.value.translation_placeholders == {"hvac_mode": "dry"}
    coordinator.async_write_to_pump.assert_not_awaited()
