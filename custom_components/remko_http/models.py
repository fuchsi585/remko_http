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

    def supports_model(self, model: ModelType | str | None) -> bool:
        """Return whether the given heat pump model is supported.

        - ``supported_models=None`` supports all models, including unknown or
          missing models.
        - ``supported_models=()`` supports no models.
        - A non-empty tuple supports only the listed models.

        For example, ``supported_models=(ModelType.HTS_130,)`` returns True
        for ``ModelType.HTS_130`` and False for ``ModelType.WKF_70_F``.
        """
        return self.supported_models is None or model in self.supported_models


@dataclass(frozen=True, kw_only=True)
class RemkoRegisterDef(RemkoBaseDef):
    """Describe a heat pump register and how to interpret its values.

    Model-specific overrides and state mappings select the protocol register
    ID. The data type, scale and optional enum or boolean flag describe how
    the raw values should be decoded.
    """

    unit: str | None = None
    icon: str | None = None
    register_id: int | None = None
    register_id_by_model: Mapping[ModelType, int] = field(default_factory=dict)
    register_id_by_state: Mapping[str, Mapping[bool, int]] = field(default_factory=dict)
    option: type[Enum] | None = None
    data_type: RemkoDataType | None = None
    scale_type: ScaleType | None = ScaleType.DEFAULT
    as_bool: bool = False

    def get_register_id_for_model(self, model: ModelType | str | None) -> int | None:
        """Return the model-specific or default register ID for a supported model.

        - ``supported_models=None`` allows all models, including unknown or
          missing models. An empty tuple allows none, and a non-empty tuple
          allows only the listed models.
        - Return None for an unsupported model, even if it has an override.
        - Use the matching entry in ``register_id_by_model`` when available.
        - With an empty mapping or no matching entry, return ``register_id``.
          If no default ID is configured, return None.

        For example, with ``register_id=5476``, ``supported_models=None`` and
        ``register_id_by_model={ModelType.HTS_130: 5581, ModelType.WKF_70_F: 5581}``,
        HTS 130 and WKF 70 resolve to 5581. WKF 120 resolves to 5476.
        Setting ``supported_models=(ModelType.HTS_130,)`` makes WKF 70
        resolve to None despite its override.

        Polling, decoding, entity attributes, writing and verification reads
        use this resolution so they address the same register for a given model.
        """
        if not self.supports_model(model):
            return None

        return self.register_id_by_model.get(model, self.register_id)

    def resolve_register_id(
        self, model: ModelType | str | None, data: Mapping[str, DeviceValue]
    ) -> int | None:
        """Resolve the register ID using the model and current device states.

        Start with the model-specific or default ID and evaluate each configured
        state mapping using the physical value of its DeviceValue in data.
        Return None if the model has no available register or any required
        state is missing, is not a boolean or has no entry in its mapping.

        For example, a mapping for cooling_enabled selects register 1088 when
        its physical value is True and register 1951 when it is False. A
        definition without state mappings returns the model-specific result.
        """
        register_id = self.get_register_id_for_model(model)
        if register_id is None:
            return None

        for key, mapping in self.register_id_by_state.items():
            value = data.get(key)
            # REQ-MODEL-020: Ohne den benötigten Zustand ist die sichere
            # Registerauswahl noch nicht möglich.
            if value is None or not isinstance(value.phys_value, bool):
                return None

            register_id = mapping.get(value.phys_value)
            if register_id is None:
                return None

        return register_id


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
    options_by_register_id: Mapping[int, tuple[str, ...]] = field(default_factory=dict)

    def options_for_register(self, register_id: int | None) -> list[str]:
        """Return the supported options for the resolved protocol register.

        When register-specific options are configured, use only the options
        explicitly defined for the supplied register. If no such restrictions
        exist, return the configured enum values. An unavailable register or
        an unknown register in a restricted definition offers no options.

        For example, room climate register 1951 accepts auto, heating and
        standby, while 1088 additionally accepts cooling.
        """
        if register_id is None or self.option is None:
            return []

        if self.options_by_register_id:
            return list(self.options_by_register_id.get(register_id, ()))

        return [option.value for option in self.option]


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
class RemkoSensorDef(RemkoRegisterDef):
    """Describe a directly polled sensor using the shared register definition."""

    device_class: str | None = None
    state_class: str | None = None
    entity_category: str | None = None
    display_precision: int = 1
    data_type: RemkoDataType = RemkoDataType.UINT16
    scale_type: ScaleType = ScaleType.DEFAULT


@dataclass(frozen=True, kw_only=True)
class RemkoEnergySensorDef(RemkoSensorDef):
    """Describe an energy sensor and its optional power and counter sources."""

    display_precision: int = 2
    data_type: RemkoDataType = RemkoDataType.UINT32
    integrated_power: str | None = None
    source_key: str | None = None


@dataclass(frozen=True, kw_only=True)
class RemkoHotWaterDef(RemkoBaseDef):
    """Link a water heater entity to temperature readings and setpoint control."""

    target_temperature_key: str
    current_temperature_key: str
    set_target_temperature_key: str
    icon: str | None = None


@dataclass(frozen=True, kw_only=True)
class RemkoClimateDef(RemkoBaseDef):
    """Link a climate entity to room temperatures, setpoint, and mode controls."""

    target_temperature_key: str
    current_temperature_key: str
    set_target_temperature_key: str
    set_hvac_mode_key: str


@dataclass(frozen=True)
class RemkoMessageDef:
    """Define one REMKO message register."""

    register_id: int

    @property
    def translation_key(self) -> str:
        """Return the translation key derived from the register ID."""
        return f"message_{self.register_id}"


@dataclass(frozen=True, kw_only=True)
class RemkoMessageSensorDef(RemkoSensorDef):
    """Describe a sensor that counts active messages."""

    messages: tuple[RemkoMessageDef, ...]
    zero_translation_key: str
    singular_translation_key: str
    plural_translation_key: str
    display_precision: int | None = None
