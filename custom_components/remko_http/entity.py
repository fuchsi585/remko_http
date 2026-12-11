"""Sensor base entity for Remko"""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import (
    CONF_HOST,
    DOMAIN,
    RemkoEnergySensorDef,
    RemkoHotWaterDef,
    RemkoNumberDef,
    RemkoSelectDef,
    RemkoSensorDef,
)
from .coordinator import RemkoCoordinator
from .utils import normalize_url_host


class RemkoBaseEntity(CoordinatorEntity[RemkoCoordinator]):
    """Define an Remko entity."""

    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: RemkoCoordinator,
        entry: ConfigEntry,
        definition: RemkoSensorDef
        | RemkoSelectDef
        | RemkoNumberDef
        | RemkoHotWaterDef
        | RemkoEnergySensorDef,
    ) -> None:
        """Initialize."""
        super().__init__(coordinator)
        self._host = normalize_url_host(entry.data.get(CONF_HOST))
        self._entry_id = entry.entry_id
        self._definition = definition
        self._attr_unique_id = f"{self._entry_id}_{self._definition.key}"
        self._attr_translation_key = self._definition.key

        if icon := getattr(self._definition, "icon", None):
            self._attr_icon = icon

        if unit := getattr(self._definition, "unit", None):
            self._attr_native_unit_of_measurement = unit

        if device_class := getattr(self._definition, "device_class", None):
            self._attr_device_class = device_class

        if state_class := getattr(self._definition, "state_class", None):
            self._attr_state_class = state_class

        if entity_category := getattr(self._definition, "entity_category", None):
            self._attr_entity_category = entity_category

        if disabled_by_default := getattr(
            self._definition, "disabled_by_default", None
        ):
            self._attr_entity_registry_enabled_default = disabled_by_default

        if display_precision := getattr(self._definition, "display_precision", None):
            self._attr_suggested_display_precision = display_precision

        if option := getattr(self._definition, "option", None):
            self._attr_options = list(option)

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
        # Nur verfügbar, wenn die letzte Abfrage erfolgreich war
        # und für diese Entität ein gültiger Messwert vorliegt.
        if not super().available or self.coordinator.data is None:
            return False

        key = getattr(self._definition, "read_key", self._definition.key)
        value = self.coordinator.data.get(key)

        return value is not None and value.phys_value is not None

    @property
    def extra_state_attributes(self) -> dict[str, int | str | None]:
        """Return Remko entity extra state attributes."""
        model = self.coordinator.device_info.get("model")

        http_req = (
            self._definition.resolve_http_req(model)
            if isinstance(self._definition, RemkoSensorDef)
            else self._definition.http_req
        )

        key = getattr(self._definition, "read_key", self._definition.key)
        data = self.coordinator.data or {}
        value = data.get(key)

        return {
            "http_req": http_req,
            "raw_value": value.raw_value if value is not None else None,
        }
