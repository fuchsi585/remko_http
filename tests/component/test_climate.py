"""Component tests for room climate temperature targets and mode validation."""

from unittest.mock import AsyncMock

import pytest

from custom_components.remko_http.climate import RemkoClimate
from custom_components.remko_http.const import DOMAIN
from custom_components.remko_http.coordinator import RemkoCoordinator
from custom_components.remko_http.definitions import CLIMATE_SENSORS, NUMBERS
from homeassistant.components.climate import HVACMode
from homeassistant.const import ATTR_TEMPERATURE
from homeassistant.exceptions import ServiceValidationError
from tests.ha_test_helpers import MockConfigEntry


@pytest.fixture
def climate(
    coordinator: RemkoCoordinator, remko_entry: MockConfigEntry
) -> RemkoClimate:
    """Erzeuge die Klimaentität für gezielte Tests ihrer Eingabevalidierung."""
    coordinator.async_write_to_pump = AsyncMock()
    return RemkoClimate(coordinator, CLIMATE_SENSORS[0], remko_entry)


@pytest.mark.requirement("REQ-CTRL-001", "REQ-CTRL-007")
@pytest.mark.parametrize(
    ("target", "offset"),
    [(9, -10), (17.5, -2.5), (22.5, 2.5), (31, 10)],
    ids=["unter Minimum", "kälter", "wärmer", "über Maximum"],
)
async def test_climate_writes_the_existing_temperature_offset(
    climate: RemkoClimate, target: float, offset: float
) -> None:
    """Clamp target temperatures and convert them to negative or positive offsets."""
    await climate.async_set_temperature(**{ATTR_TEMPERATURE: target})
    climate.coordinator.async_write_to_pump.assert_awaited_once_with(NUMBERS[0], offset)


@pytest.mark.requirement("REQ-CTRL-009")
async def test_climate_rejects_an_unsupported_mode(climate: RemkoClimate) -> None:
    """Reject an unsupported mode with a translatable error."""
    with pytest.raises(ServiceValidationError) as error:
        await climate.async_set_hvac_mode(HVACMode.DRY)
    assert error.value.translation_domain == DOMAIN
    assert error.value.translation_key == "unsupported_room_climate_mode"
    assert error.value.translation_placeholders == {"hvac_mode": "dry"}
    climate.coordinator.async_write_to_pump.assert_not_awaited()
