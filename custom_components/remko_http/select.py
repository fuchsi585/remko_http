"""Remko Select integration."""

import logging
from typing import Final

from homeassistant.components.select import SelectEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .coordinator import RemkoCoordinator
from .definitions import SELECTORS
from .entity import RemkoBaseEntity
from .models import RemkoSelectDef
from .remko_enums import DeviceValue

_LOGGER = logging.getLogger(__name__)

# Sequenzielle Updates
PARALLEL_UPDATES: Final = 1


async def async_setup_entry(
    _hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Set up Remko selectors from a config entry."""
    coordinator: RemkoCoordinator = entry.runtime_data
    entities: list[RemkoSelectEntity] = [
        RemkoSelectEntity(coordinator, definition, entry)
        for definition in SELECTORS
        if definition.supports_model(coordinator.device_info.get("model"))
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
    def options(self) -> list[str]:
        """Return the available choices for the currently resolved register.

        Reevaluate the register from the latest coordinator data whenever
        Home Assistant reads the options. If the cooling flag is disabled,
        the room climate selector offers auto, heating and standby only.
        """

        register_id = self._definition.resolve_register_id(
            self.coordinator.device_info.get("model"), self.coordinator.data or {}
        )

        return self._definition.options_for_register(register_id)

    @property
    def native_value(self) -> str | None:
        """Return the current option when it belongs to the available choices.

        Return None for missing or invalid values, including values excluded
        by a change in the active room climate register.
        """
        mapped_name: DeviceValue | None = (self.coordinator.data or {}).get(
            self._definition.read_key, None
        )

        if (
            mapped_name is not None
            and isinstance(mapped_name.phys_value, str)
            and mapped_name.phys_value in self.options
        ):
            return mapped_name.phys_value

        return None

    async def async_select_option(self, option: str) -> None:
        """Select a new option and write it to the device via HTTP."""

        await self.coordinator.async_write_to_pump(self._definition, option)
