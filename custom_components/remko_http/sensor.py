"""Remko Sensor integration."""

from typing import Final

from homeassistant.components.logbook import async_log_entry
from homeassistant.components.sensor import SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import Context, HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.translation import async_get_translations

from .const import DOMAIN
from .coordinator import RemkoCoordinator
from .definitions import CALCULATED_ENERGY_SENSORS, ENERGY_SENSORS, SENSORS
from .entity import RemkoBaseEntity
from .messages import EVENT_MESSAGES_CHANGED, MESSAGE_SENSORS
from .models import RemkoMessageSensorDef, RemkoSensorDef
from .remko_enums import DeviceValue

# Coordinator holt Daten zentral, kein Limit nötig
PARALLEL_UPDATES: Final = 0


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    """Set up Remko sensors from a config entry."""
    coordinator: RemkoCoordinator = entry.runtime_data
    translations = await async_get_translations(
        hass, hass.config.language, "entity", {DOMAIN}
    )
    translations.update(
        await async_get_translations(hass, hass.config.language, "common", {DOMAIN})
    )

    entities: list[SensorEntity] = [
        RemkoSensor(coordinator, definition, entry)
        for definition in (*SENSORS, *CALCULATED_ENERGY_SENSORS, *ENERGY_SENSORS)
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
        self._last_active_messages: set[int] | None = None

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

    @property
    def extra_state_attributes(self) -> dict:
        """Return Remko sensor extra state attributes."""
        attributes = super().extra_state_attributes
        if isinstance(self._definition, RemkoMessageSensorDef):
            value: DeviceValue = (self.coordinator.data or {}).get(self._definition.key)
            attributes["active_messages"] = (
                list(value.active_messages)
                if value is not None and value.active_messages is not None
                else None
            )
        return attributes

    def _round_value(self, value: float | str) -> float | int | str:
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

    def _translate_message(self, register_id: int) -> str:
        """Return the translated REMKO message."""
        key = f"component.{DOMAIN}.common.message_{register_id}"

        return self._translations.get(key, str(register_id))

    async def async_added_to_hass(self) -> None:
        """Initialize the current message state."""
        await super().async_added_to_hass()

        if isinstance(self._definition, RemkoMessageSensorDef):
            self._async_log_message_changes()

    @callback
    def _handle_coordinator_update(self) -> None:
        """Handle updated coordinator data."""
        if isinstance(self._definition, RemkoMessageSensorDef):
            self._async_log_message_changes()

        super()._handle_coordinator_update()

    @callback
    def _async_log_message_changes(self) -> None:
        """Log changes to active REMKO messages."""
        # A previous message event must not become the cause of an unrelated update.
        context = Context()
        self.async_set_context(context)

        if not self.available:
            return

        value: DeviceValue = (self.coordinator.data or {}).get(self._definition.key)
        if value is None or value.active_messages is None:
            return

        current = set(value.active_messages)
        inactive = set(value.inactive_messages)
        previous = self._last_active_messages
        if previous is None:
            self._last_active_messages = current
            return

        activated = current - previous
        deactivated = previous & inactive
        self._last_active_messages = (previous - deactivated) | current

        if "logbook" not in self.hass.config.components:
            return

        changes = [
            self._format_log_message(register_id, active=True)
            for register_id in sorted(activated)
        ]
        changes.extend(
            self._format_log_message(register_id, active=False)
            for register_id in sorted(deactivated)
        )
        if changes:
            self.hass.bus.async_fire(
                EVENT_MESSAGES_CHANGED,
                {"description": " · ".join(changes)},
                context=context,
            )
            old_state = self.hass.states.get(self.entity_id)
            new_state = self.native_value
            if (
                old_state is not None
                and isinstance(new_state, str)
                and old_state.state == new_state
            ):
                async_log_entry(
                    self.hass,
                    name=self.name or self._definition.key,
                    message=new_state,
                    domain=DOMAIN,
                    entity_id=self.entity_id,
                    context=context,
                )

    def _format_log_message(self, register_id: int, *, active: bool) -> str:
        """Return a translated REMKO message change."""
        key = "message_activated" if active else "message_deactivated"

        return self._translations[f"component.{DOMAIN}.common.{key}"].format(
            message=self._translate_message(register_id),
        )
