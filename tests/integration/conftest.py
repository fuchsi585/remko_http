"""Integration test fixtures for registered Home Assistant entities."""

from collections.abc import Callable
from unittest.mock import AsyncMock

import pytest

from custom_components.remko_http.const import DOMAIN
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from tests.ha_fixtures import (
    coordinator as coordinator,
    enable_remko_integration as enable_remko_integration,
    remko_entry as remko_entry,
    remko_http as remko_http,
    remko_registers as remko_registers,
    schedule_reload as schedule_reload,
)
from tests.ha_test_helpers import MockConfigEntry


@pytest.fixture
async def setup_remko(
    hass: HomeAssistant, remko_entry: MockConfigEntry, remko_http: AsyncMock
) -> MockConfigEntry:
    """Set up the integration through Home Assistant using simulated registers.

    Require successful setup of remko_entry with the HTTP mock active, wait
    for scheduled Home Assistant tasks and return the loaded entry.
    """
    assert await hass.config_entries.async_setup(remko_entry.entry_id)
    await hass.async_block_till_done()
    return remko_entry


@pytest.fixture
def remko_entity_id(
    entity_registry: er.EntityRegistry, remko_entry: MockConfigEntry
) -> Callable[[str, str], str]:
    """Provide a resolver for the actual registered ID of a REMKO entity.

    Return a callable that looks up the entity registry using its platform and
    REMKO key together with the configuration entry ID. Assert that the entity
    exists rather than assuming a generated Home Assistant entity ID.
    """

    def resolve(platform: str, key: str) -> str:
        """Return the registered entity ID for the platform and REMKO key.

        For example, use the sensor platform and the room_climate_mode key to
        look up the associated entry in the entity registry.
        """
        entity_id = entity_registry.async_get_entity_id(
            platform, DOMAIN, f"{remko_entry.entry_id}_{key}"
        )
        assert entity_id is not None
        return entity_id

    return resolve
