"""Remko Water Heater integration."""

from homeassistant.components.water_heater import (
    WaterHeaterEntity,
    WaterHeaterEntityFeature,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import ATTR_TEMPERATURE, UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import HOT_WATER_SENSORS, NUMBERS
from .coordinator import RemkoCoordinator
from .entity import RemkoBaseEntity
from .models import RemkoHotWaterDef
from .remko_enums import HotWaterReqState


async def async_setup_entry(
    _hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Remko water heater from a config entry."""
    coordinator: RemkoCoordinator = entry.runtime_data
    entities: list[RemkoWaterHeater] = [
        RemkoWaterHeater(coordinator, definition, entry)
        for definition in HOT_WATER_SENSORS
        if not definition.supported_models
        or coordinator.device_info.get("model") in definition.supported_models
    ]
    async_add_entities(entities)


class RemkoWaterHeater(RemkoBaseEntity[RemkoHotWaterDef], WaterHeaterEntity):
    """Remko water heater."""

    _attr_supported_features = WaterHeaterEntityFeature.TARGET_TEMPERATURE
    _attr_native_temperature_unit = UnitOfTemperature.CELSIUS

    def __init__(
        self,
        coordinator: RemkoCoordinator,
        definition: RemkoHotWaterDef,
        entry: ConfigEntry,
    ) -> None:
        """Initialize."""
        super().__init__(coordinator, entry, definition)
        self._target_number = next(
            number
            for number in NUMBERS
            if number.key == definition.set_target_temperature_key
        )
        self._attr_min_temp = self._target_number.min_value
        self._attr_max_temp = self._target_number.max_value
        self._attr_target_temperature_step = self._target_number.step

    @property
    def available(self) -> bool:
        """Return Remko entity availability."""
        return (
            self.coordinator.last_update_success and self.coordinator.data is not None
        )

    @property
    def extra_state_attributes(self) -> dict[str, int | str | None]:
        """Return no extra state attributes for the water heater."""
        return {}

    @property
    def native_current_temperature(self) -> float | None:
        """Return the measured water temperature in Celsius."""
        return self._get_temperature(self._definition.current_temperature_key)

    @property
    def native_target_temperature(self) -> float | None:
        """Return the target water temperature in Celsius."""
        return self._get_temperature(self._definition.target_temperature_key)

    if not hasattr(WaterHeaterEntity, "native_temperature_unit"):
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

    async def async_set_temperature(self, **kwargs) -> None:
        """Set the target temperature within the supported range."""

        definition = self._target_number
        temperature = kwargs[ATTR_TEMPERATURE]
        temperature = max(definition.min_value, min(definition.max_value, temperature))

        await self.coordinator.async_write_to_pump(definition, temperature)

    @property
    def current_operation(self) -> str | None:
        """Return the current hot water request state."""

        value = (self.coordinator.data or {}).get("hot_water_req_state")
        if value is not None and isinstance(value.phys_value, HotWaterReqState):
            return value.phys_value.value

        return None
