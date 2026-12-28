"""Sensor base entity for Remko."""

from homeassistant.config_entries import ConfigEntry
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import CONF_HOST, DOMAIN
from .coordinator import RemkoCoordinator
from .models import (
    RemkoBaseDef,
    RemkoNumberDef,
    RemkoRegisterDef,
    RemkoSensorDef,
    RemkoWritableDef,
)
from .utils import normalize_url_host


class RemkoBaseEntity[DefinitionT: RemkoBaseDef](CoordinatorEntity[RemkoCoordinator]):
    """Define an Remko entity."""

    _attr_has_entity_name = True

    def __init__(
        self, coordinator: RemkoCoordinator, entry: ConfigEntry, definition: DefinitionT
    ) -> None:
        """Initialize."""
        super().__init__(coordinator)
        self._host = normalize_url_host(entry.data.get(CONF_HOST))
        self._entry_id = entry.entry_id
        self._definition = definition
        self._read_key = (
            definition.read_key
            if isinstance(definition, RemkoWritableDef)
            else definition.key
        )
        self._attr_unique_id = f"{self._entry_id}_{definition.key}"
        self._attr_translation_key = definition.key
        self._attr_entity_registry_visible_default = definition.visible_by_default

        if isinstance(definition, RemkoRegisterDef):
            if definition.icon:
                self._attr_icon = definition.icon
            if definition.unit:
                self._attr_native_unit_of_measurement = definition.unit
            if definition.disabled_by_default:
                self._attr_entity_registry_enabled_default = False
            if definition.option:
                self._attr_options = list(definition.option)

        if (
            isinstance(definition, (RemkoNumberDef, RemkoSensorDef))
            and definition.device_class
        ):
            self._attr_device_class = definition.device_class

        if isinstance(definition, RemkoSensorDef):
            if definition.state_class:
                self._attr_state_class = definition.state_class
            if definition.entity_category:
                self._attr_entity_category = definition.entity_category
            self._attr_suggested_display_precision = definition.display_precision

    @property
    def device_info(self) -> DeviceInfo:
        """Return Home Assistant device info."""
        device_info = self.coordinator.device_info
        info = {
            "identifiers": {(DOMAIN, self._entry_id)},
            "translation_key": "heat_pump",
            "manufacturer": "Remko",
            "configuration_url": f"http://{self._host}/",
            **device_info,
        }

        return DeviceInfo(**info)

    @property
    def available(self) -> bool:
        """Return Remko entity availability."""
        return super().available and self.coordinator.data is not None

    @property
    def extra_state_attributes(self) -> dict[str, int | str | None]:
        """Return the active register ID and raw value as entity attributes.

        Resolve the ID from the entity definition, detected model and current
        coordinator data. This exposes the same state-dependent choice used
        during polling, such as room climate mode register 1088 or 1951.
        Read the raw value from the entity's read key if it exists.

        The returned dictionary contains the stringified register ID, or the
        string 'None' if unavailable, and a raw value that may be None.
        """
        model = self.coordinator.device_info.get("model")

        # REQ-MODEL-006: Das angezeigte Register muss aus denselben aktuellen
        # Zuständen wie der dekodierte Entitätswert ermittelt werden.
        register_id = (
            self._definition.resolve_register_id(model, self.coordinator.data or {})
            if isinstance(self._definition, RemkoRegisterDef)
            else None
        )

        data = self.coordinator.data or {}
        value = data.get(self._read_key)

        return {
            "register_id": str(register_id),  # REMKO-Datenpunkt-ID
            "raw_value": value.raw_value if value is not None else None,
        }
