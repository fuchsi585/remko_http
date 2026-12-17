"""Remko Select integration."""

import logging

from homeassistant.components.select import SelectEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import SELECTORS
from .coordinator import RemkoCoordinator
from .entity import RemkoBaseEntity
from .models import RemkoSelectDef
from .remko_enums import DeviceValue

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    _hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Remko selectors from a config entry."""
    coordinator: RemkoCoordinator = entry.runtime_data
    entities: list[RemkoSelectEntity] = [
        RemkoSelectEntity(coordinator, definition, entry)
        for definition in SELECTORS
        if not definition.supported_models
        or coordinator.device_info.get("model") in definition.supported_models
    ]

    async_add_entities(entities)


class RemkoSelectEntity(RemkoBaseEntity[RemkoSelectDef], SelectEntity):
    """An Renko number entity."""

    def __init__(
        self,
        coordinator: RemkoCoordinator,
        definition: RemkoSelectDef,
        entry: ConfigEntry,
    ) -> None:
        """Initialize the select entity."""
        super().__init__(coordinator, entry, definition)
        self._attr_current_option = self.native_value

    @callback
    def _handle_coordinator_update(self) -> None:
        """Handle updated data from the coordinator."""
        self._attr_current_option = self.native_value
        self.async_write_ha_state()

    @property
    def native_value(self) -> int | None:
        """Return the current value."""
        mapped_name: DeviceValue | None = (self.coordinator.data or {}).get(
            self._definition.read_key, None
        )
        if mapped_name is None:
            return None

        return mapped_name.phys_value

    async def async_select_option(self, option: str) -> None:
        """Select a new option and write it to the device via HTTP."""
        _LOGGER.debug(
            "Write value for %s with '%s'.", self._definition.read_key, option
        )
        await self.coordinator.async_write_to_pump(self._definition, option)
