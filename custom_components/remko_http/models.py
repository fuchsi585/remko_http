"""Entity definitions for the Remko Heatpump integration."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from enum import Enum

from .remko_enums import DeviceValue, ModelType, RemkoDataType, ScaleType


@dataclass(frozen=True)
class RemkoBaseDef:
    key: str
    visible_by_default: bool = field(default=True, kw_only=True)


@dataclass(frozen=True, kw_only=True)
class RemkoRegisterDef(RemkoBaseDef):
    unit: str | None = None
    icon: str | None = None
    http_req: int | None = None
    option: type[Enum] | None = None
    disabled_by_default: bool = False
    data_type: RemkoDataType | None = None
    scale_type: ScaleType | None = ScaleType.DEFAULT

    def resolve_http_req(self, model: ModelType | str | None) -> int | None:
        return self.http_req


@dataclass(frozen=True, kw_only=True)
class RemkoWritableDef(RemkoRegisterDef):
    read_key: str


@dataclass(frozen=True, kw_only=True)
class RemkoButtonDef(RemkoWritableDef):
    scale_type: ScaleType | None = None
    reset_delay: int | None = None
    availability: Callable[[dict[str, DeviceValue], bool | None], bool] | None = None


@dataclass(frozen=True, kw_only=True)
class RemkoSelectDef(RemkoWritableDef):
    scale_type: ScaleType = ScaleType.DEFAULT


@dataclass(frozen=True, kw_only=True)
class RemkoNumberDef(RemkoWritableDef):
    min_value: float = 0
    max_value: float = 100
    step: float = 1
    device_class: str | None = None
    visible_by_default: bool = False
    data_type: RemkoDataType = RemkoDataType.UINT16
    scale_type: ScaleType = ScaleType.DEFAULT


@dataclass(frozen=True, kw_only=True)
class RemkoSensorBaseDef(RemkoRegisterDef):
    device_class: str | None = None
    state_class: str | None = None
    entity_category: str | None = None
    display_precision: int = 1
    data_type: RemkoDataType = RemkoDataType.UINT16
    scale_type: ScaleType = ScaleType.DEFAULT


@dataclass(frozen=True, kw_only=True)
class RemkoSensorDef(RemkoSensorBaseDef):
    http_req_by_model: Mapping[ModelType, int] = field(default_factory=dict)

    def resolve_http_req(self, model: ModelType | str | None) -> int | None:
        return self.http_req_by_model.get(model, self.http_req)


@dataclass(frozen=True, kw_only=True)
class RemkoEnergySensorDef(RemkoSensorBaseDef):
    display_precision: int = 2
    data_type: RemkoDataType = RemkoDataType.UINT32
    integrated_power: str | None = None
    source_key: str | None = None
    max_energy_stored_diff: int | None = None


@dataclass(frozen=True, kw_only=True)
class RemkoHotWaterDef(RemkoBaseDef):
    target_temperature_key: str
    current_temperature_key: str
    set_target_temperature_key: str


@dataclass(frozen=True, kw_only=True)
class RemkoClimateDef(RemkoBaseDef):
    target_temperature_key: str
    current_temperature_key: str
    set_target_temperature_key: str
    set_hvac_mode_key: str
