"""Remko Sensor integration."""

from homeassistant.components.sensor import SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN, ENERGY_SENSORS, ENERGY_SENSORS_DEVICE_RAW, SENSORS
from .coordinator import RemkoCoordinator
from .entity import RemkoBaseEntity
from .models import RemkoSensorBaseDef
from .remko_enums import DeviceValue


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Remko sensors from a config entry."""
    coordinator: RemkoCoordinator = hass.data[DOMAIN][entry.entry_id]
    entities: list[SensorEntity] = []

    entities: list[SensorEntity] = [
        RemkoSensor(coordinator, definition, entry)
        for definition in (*SENSORS, *ENERGY_SENSORS, *ENERGY_SENSORS_DEVICE_RAW)
        if not definition.supported_models
        or coordinator.device_info.get("model") in definition.supported_models
    ]

    async_add_entities(entities)


class RemkoSensor(RemkoBaseEntity[RemkoSensorBaseDef], SensorEntity):
    """Expose a decoded REMKO measurement or state as a Home Assistant sensor."""

    def __init__(
        self,
        coordinator: RemkoCoordinator,
        definition: RemkoSensorBaseDef,
        entry: ConfigEntry,
    ) -> None:
        """Initialize the sensor from its definition and config entry."""
        super().__init__(coordinator, entry, definition)

    @property
    def native_value(self):
        """Return the latest decoded value rounded to the configured precision."""
        if self.coordinator.data is None:
            return None

        value: DeviceValue | None = self.coordinator.data.get(
            self._definition.key, None
        )
        if value is None or value.phys_value is None:
            return None

        return self._round_value(value.phys_value)

    def _round_value(self, value: float | int | str) -> float | int | str:
        """Round numeric values based on display_precision."""
        precision = self._definition.display_precision
        if precision is None or not isinstance(value, (int, float)):
            return value
        return round(value, precision) if precision > 0 else int(round(value, 0))
