"""Entity definitions for the Remko Heatpump integration."""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from enum import Enum

from .remko_enums import DeviceValue, ModelType, RemkoDataType, ScaleType


@dataclass(frozen=True)
class RemkoBaseDef:
    """Identify an entity and define its default visibility."""

    key: str
    visible_by_default: bool = field(default=True, kw_only=True)
    disabled_by_default: bool = field(default=False, kw_only=True)
    # Wenn None, dann für alle gültig
    supported_models: tuple[ModelType, ...] | None = None


@dataclass(frozen=True, kw_only=True)
class RemkoRegisterDef(RemkoBaseDef):
    """Describe a heat pump register and how to interpret its values."""

    unit: str | None = None
    icon: str | None = None
    register_id: int | None = None
    option: type[Enum] | None = None
    data_type: RemkoDataType | None = None
    scale_type: ScaleType | None = ScaleType.DEFAULT

    def resolve_register_id(self, model: ModelType | str | None) -> int | None:
        """Return the configured register ID for any heat pump model."""
        return self.register_id


@dataclass(frozen=True, kw_only=True)
class RemkoWritableDef(RemkoRegisterDef):
    """Describe a writable register and the entity key that reflects its value."""

    read_key: str


@dataclass(frozen=True, kw_only=True)
class RemkoButtonDef(RemkoWritableDef):
    """Describe a button action with an optional reset delay and availability check."""

    scale_type: ScaleType | None = None
    reset_delay: int | None = None
    availability: Callable[[dict[str, DeviceValue], bool | None], bool] | None = None


@dataclass(frozen=True, kw_only=True)
class RemkoSelectDef(RemkoWritableDef):
    """Describe a writable register exposed as a list of choices."""

    scale_type: ScaleType = ScaleType.DEFAULT


@dataclass(frozen=True, kw_only=True)
class RemkoNumberDef(RemkoWritableDef):
    """Describe a numeric setting and its allowed range and increment."""

    min_value: float = 0
    max_value: float = 100
    step: float = 1
    device_class: str | None = None
    visible_by_default: bool = False
    data_type: RemkoDataType = RemkoDataType.UINT16
    scale_type: ScaleType = ScaleType.DEFAULT


@dataclass(frozen=True, kw_only=True)
class RemkoSensorBaseDef(RemkoRegisterDef):
    """Define the display and decoding settings shared by REMKO sensors."""

    device_class: str | None = None
    state_class: str | None = None
    entity_category: str | None = None
    display_precision: int = 1
    data_type: RemkoDataType = RemkoDataType.UINT16
    scale_type: ScaleType = ScaleType.DEFAULT


@dataclass(frozen=True, kw_only=True)
class RemkoSensorDef(RemkoSensorBaseDef):
    """Describe a sensor with optional register IDs by heat pump model."""

    register_id_by_model: Mapping[ModelType, int] = field(default_factory=dict)

    def resolve_register_id(self, model: ModelType | str | None) -> int | None:
        """Use the model-specific register ID when set, or the default ID."""
        return self.register_id_by_model.get(model, self.register_id)


@dataclass(frozen=True, kw_only=True)
class RemkoEnergySensorDef(RemkoSensorBaseDef):
    """Describe an energy sensor and its optional power and counter sources."""

    display_precision: int = 2
    data_type: RemkoDataType = RemkoDataType.UINT32
    integrated_power: str | None = None
    source_key: str | None = None
    max_energy_stored_diff: int | None = None


@dataclass(frozen=True, kw_only=True)
class RemkoHotWaterDef(RemkoBaseDef):
    """Link a water heater entity to temperature readings and setpoint control."""

    target_temperature_key: str
    current_temperature_key: str
    set_target_temperature_key: str


@dataclass(frozen=True, kw_only=True)
class RemkoClimateDef(RemkoBaseDef):
    """Link a climate entity to room temperatures, setpoint, and mode controls."""

    target_temperature_key: str
    current_temperature_key: str
    set_target_temperature_key: str
    set_hvac_mode_key: str
