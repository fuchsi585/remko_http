"""Sensor base entity for Remko"""

from __future__ import annotations

from typing import Generic, TypeVar

from homeassistant.config_entries import ConfigEntry
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import CONF_HOST, DOMAIN
from .coordinator import RemkoCoordinator
from .models import (
    RemkoBaseDef,
    RemkoNumberDef,
    RemkoRegisterDef,
    RemkoSensorBaseDef,
    RemkoWritableDef,
)
from .utils import normalize_url_host

_DefinitionT = TypeVar("_DefinitionT", bound=RemkoBaseDef)


class RemkoBaseEntity(CoordinatorEntity[RemkoCoordinator], Generic[_DefinitionT]):
    """Define an Remko entity."""

    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: RemkoCoordinator,
        entry: ConfigEntry,
        definition: _DefinitionT,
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
            isinstance(definition, (RemkoNumberDef, RemkoSensorBaseDef))
            and definition.device_class
        ):
            self._attr_device_class = definition.device_class

        if isinstance(definition, RemkoSensorBaseDef):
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
        # Nur verfügbar, wenn die letzte Abfrage erfolgreich war
        # und für diese Entität ein gültiger Messwert vorliegt.
        if not super().available or self.coordinator.data is None:
            return False

        value = self.coordinator.data.get(self._read_key)

        return value is not None and value.phys_value is not None

    @property
    def extra_state_attributes(self) -> dict[str, int | str | None]:
        """Return Remko entity extra state attributes."""
        model = self.coordinator.device_info.get("model")

        http_req = (
            self._definition.resolve_http_req(model)
            if isinstance(self._definition, RemkoRegisterDef)
            else None
        )

        data = self.coordinator.data or {}
        value = data.get(self._read_key)

        return {
            "http_req": http_req,
            "raw_value": value.raw_value if value is not None else None,
        }
