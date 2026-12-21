"""Remko Sensor integration."""

from homeassistant.components.sensor import SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.translation import async_get_translations

from .const import (
    DOMAIN,
    ENERGY_SENSORS,
    ENERGY_SENSORS_DEVICE_RAW,
    MESSAGE_SENSORS,
    SENSORS,
    RemkoMessageSensorDef,
)
from .coordinator import RemkoCoordinator
from .entity import RemkoBaseEntity
from .models import RemkoSensorDef
from .remko_enums import DeviceValue

# Coordinator holt Daten zentral, kein Limit nötig
PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Set up Remko sensors from a config entry."""
    coordinator: RemkoCoordinator = entry.runtime_data
    translations = await async_get_translations(
        hass, hass.config.language, "entity", {DOMAIN}
    )
    entities: list[SensorEntity] = [
        RemkoSensor(coordinator, definition, entry)
        for definition in (*SENSORS, *ENERGY_SENSORS, *ENERGY_SENSORS_DEVICE_RAW)
        if definition.supports_model(coordinator.device_info.get("model"))
    ]

    entities.extend(
        RemkoSensor(coordinator, definition, entry, translations=translations)
        for definition in MESSAGE_SENSORS
        if definition.supports_model(coordinator.device_info.get("model"))
    )

    async_add_entities(entities)


class RemkoSensor(RemkoBaseEntity[RemkoSensorDef], SensorEntity):
    """Expose a decoded REMKO measurement or state as a Home Assistant sensor."""

    def __init__(
        self,
        coordinator: RemkoCoordinator,
        definition: RemkoSensorDef,
        entry: ConfigEntry,
        *,
        translations: dict[str, str] | None = None,
    ) -> None:
        """Initialize the sensor from its definition and config entry."""
        super().__init__(coordinator, entry, definition)
        self._translations = translations if translations is not None else {}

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

        if isinstance(self._definition, RemkoMessageSensorDef):
            return self._format_message_count(int(value.phys_value))

        return self._round_value(value.phys_value)

    def _round_value(self, value: float | int | str) -> float | int | str:
        """Round numeric values based on display_precision."""
        precision = self._definition.display_precision
        if precision is None or not isinstance(value, (int, float)):
            return value
        return round(value, precision) if precision > 0 else int(round(value, 0))

    def _format_message_count(self, count: int) -> str:
        """Return the translated message count."""
        definition = self._definition
        prefix = f"component.{DOMAIN}.entity.sensor.{definition.key}.state."

        if count == 0:
            return self._translations[prefix + definition.zero_translation_key]

        key = (
            definition.singular_translation_key
            if count == 1
            else definition.plural_translation_key
        )

        return f"{count} {self._translations[prefix + key]}"
