"""Remko room climate integration."""

from typing import Any, Final

from homeassistant.components.climate import (
    ClimateEntity,
    ClimateEntityFeature,
    HVACMode,
)

try:
    from homeassistant.components.climate import ClimateServiceArgument
except ImportError:
    HVAC_MODE_ARGUMENT = "hvac_mode"
else:
    HVAC_MODE_ARGUMENT = ClimateServiceArgument.HVAC_MODE

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import ATTR_TEMPERATURE, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .coordinator import RemkoCoordinator
from .definitions import CLIMATE_SENSORS, NUMBERS, SELECTORS
from .entity import RemkoBaseEntity
from .models import RemkoClimateDef
from .remko_enums import RoomClimateMode

# Smart-Control defines a zero colder/warmer offset as a 20 °C room setpoint.
ROOM_SETPOINT_AT_ZERO_OFFSET: Final = 20.0
ROOM_MODE_TO_HVAC_MODE: Final = {
    RoomClimateMode.AUTO: HVACMode.AUTO,
    RoomClimateMode.HEATING: HVACMode.HEAT,
    RoomClimateMode.STANDBY: HVACMode.OFF,
    RoomClimateMode.COOLING: HVACMode.COOL,
}
HVAC_MODE_TO_ROOM_MODE: Final = {
    hvac_mode: room_mode for room_mode, hvac_mode in ROOM_MODE_TO_HVAC_MODE.items()
}

# Sequenzielle Updates
PARALLEL_UPDATES: Final = 1


async def async_setup_entry(
    _hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Set up Remko room climate entities from a config entry."""
    coordinator: RemkoCoordinator = entry.runtime_data
    entities: list[RemkoClimate] = [
        RemkoClimate(coordinator, definition, entry)
        for definition in CLIMATE_SENSORS
        if definition.supports_model(coordinator.device_info.get("model"))
    ]
    async_add_entities(entities)


class RemkoClimate(RemkoBaseEntity[RemkoClimateDef], ClimateEntity):
    """Control the REMKO room setpoint and operating mode."""

    _attr_native_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_supported_features = ClimateEntityFeature.TARGET_TEMPERATURE

    def __init__(
        self,
        coordinator: RemkoCoordinator,
        definition: RemkoClimateDef,
        entry: ConfigEntry,
    ) -> None:
        """Initialize."""
        super().__init__(coordinator, entry, definition)
        self._temperature_offset = next(
            number
            for number in NUMBERS
            if number.key == definition.set_target_temperature_key
        )
        self._room_mode = next(
            selector
            for selector in SELECTORS
            if selector.key == definition.set_hvac_mode_key
        )
        self._read_key = self._room_mode.read_key
        self._attr_min_temp = (
            ROOM_SETPOINT_AT_ZERO_OFFSET + self._temperature_offset.min_value
        )
        self._attr_max_temp = (
            ROOM_SETPOINT_AT_ZERO_OFFSET + self._temperature_offset.max_value
        )
        self._attr_target_temperature_step = self._temperature_offset.step

    @property
    def extra_state_attributes(self) -> dict[str, int | str | None]:
        """Return no extra state attributes for the climate entity."""
        return {}

    @property
    def native_current_temperature(self) -> float | None:
        """Return the measured room temperature in Celsius."""

        return self._get_temperature(self._definition.current_temperature_key)

    @property
    def native_target_temperature(self) -> float | None:
        """Return the room setpoint represented by the colder/warmer control."""

        offset = self._get_temperature(self._temperature_offset.read_key)
        if offset is not None:
            return ROOM_SETPOINT_AT_ZERO_OFFSET + offset

        return self._get_temperature(self._definition.target_temperature_key)

    if not hasattr(ClimateEntity, "native_temperature_unit"):
        # Older Home Assistant versions use the temperature API without native_.
        _attr_temperature_unit = _attr_native_temperature_unit
        current_temperature = native_current_temperature
        target_temperature = native_target_temperature

    def _get_temperature(self, key: str) -> float | None:
        """Read a numeric temperature from the latest coordinator data."""

        value = (self.coordinator.data or {}).get(key)
        if value is not None and isinstance(value.phys_value, (int, float)):
            return value.phys_value

        return None

    @property
    def hvac_modes(self) -> list[HVACMode]:
        """Return the HVAC modes supported by the currently selected register.

        Resolve the room climate register using the last coordinator poll and
        map its allowed REMKO options to Home Assistant modes. Cooling is only
        offered when the active register supports it. An unresolved register
        returns an empty mode list.
        """

        register_id = self._room_mode.resolve_register_id(
            self.coordinator.device_info.get("model"), self.coordinator.data or {}
        )

        return [
            ROOM_MODE_TO_HVAC_MODE[RoomClimateMode(option)]
            for option in self._room_mode.options_for_register(register_id)
        ]

    @property
    def hvac_mode(self) -> HVACMode | None:
        """Return the current REMKO mode if it is valid for the active register.

        Return None when the mode is missing, unrecognized or not among the
        currently supported HVAC modes, for example cooling without cooling
        permission.
        """

        value = (self.coordinator.data or {}).get(self._room_mode.read_key)
        if value is not None and isinstance(value.phys_value, RoomClimateMode):
            mode = ROOM_MODE_TO_HVAC_MODE[value.phys_value]
            if mode in self.hvac_modes:
                return mode

        return None

    async def async_set_hvac_mode(self, hvac_mode: HVACMode) -> None:
        """Write the corresponding REMKO room climate mode."""

        if (room_mode := HVAC_MODE_TO_ROOM_MODE.get(hvac_mode)) is None:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="unsupported_room_climate_mode",
                translation_placeholders={"hvac_mode": str(hvac_mode)},
            )

        await self.coordinator.async_write_to_pump(self._room_mode, room_mode)

    async def async_set_temperature(self, **kwargs: Any) -> None:
        """Convert the room setpoint to a colder/warmer offset and write it."""

        definition = self._temperature_offset
        offset = kwargs[ATTR_TEMPERATURE] - ROOM_SETPOINT_AT_ZERO_OFFSET
        offset = max(definition.min_value, min(definition.max_value, offset))

        if (hvac_mode := kwargs.get(HVAC_MODE_ARGUMENT)) is not None:
            await self.async_set_hvac_mode(hvac_mode)

        await self.coordinator.async_write_to_pump(definition, offset)
