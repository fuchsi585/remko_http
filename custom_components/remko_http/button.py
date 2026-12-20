"""Remko Button integration."""

import asyncio
import logging

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import BUTTONS
from .coordinator import RemkoCoordinator
from .entity import RemkoBaseEntity
from .models import RemkoButtonDef
from .remko_enums import SwitchState

_LOGGER = logging.getLogger(__name__)

# Sequenzielle Updates
PARALLEL_UPDATES = 1


async def async_setup_entry(
    _hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Set up Remko buttons from a config entry."""
    coordinator: RemkoCoordinator = entry.runtime_data
    entities: list[RemkoButtonEntity] = [
        RemkoButtonEntity(coordinator, definition, entry)
        for definition in BUTTONS
        if definition.supports_model(coordinator.device_info.get("model"))
    ]

    async_add_entities(entities)


class RemkoButtonEntity(RemkoBaseEntity[RemkoButtonDef], ButtonEntity):
    """An Renko button entity."""

    def __init__(
        self,
        coordinator: RemkoCoordinator,
        definition: RemkoButtonDef,
        entry: ConfigEntry,
    ) -> None:
        """Initialize the button entity."""
        super().__init__(coordinator, entry, definition)
        self._availability_state: bool | None = None

    @property
    def available(self) -> bool:
        """Return whether pump data and the action's conditions allow a press."""
        if not super().available or self.coordinator.data is None:
            return False

        value = self.coordinator.data.get(self._read_key)
        if value is None or value.phys_value is None:
            return False

        if self._definition.availability is None:
            return True

        try:
            self._availability_state = self._definition.availability(
                self.coordinator.data, self._availability_state
            )
        except (ValueError, KeyError):
            # Fehlender Messwert kann sonst die Button-Anzeige stören
            return False

        return self._availability_state

    async def async_press(self) -> None:
        """Handle button press by sending action command."""
        _LOGGER.debug("Button pressed: %s", self._definition.key)

        reset_delay = self._definition.reset_delay
        await self.coordinator.async_write_to_pump(
            self._definition, SwitchState.ON, refresh=reset_delay is None
        )
        if self._definition.reset_delay is not None:
            await asyncio.sleep(self._definition.reset_delay)
            await self.coordinator.async_write_to_pump(
                self._definition, SwitchState.OFF
            )
