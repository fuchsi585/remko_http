"""Entity and polled register definitions for the REMKO integration."""

from typing import Final

from homeassistant.components.sensor import SensorDeviceClass, SensorStateClass
from homeassistant.const import (
    EntityCategory,
    UnitOfElectricCurrent,
    UnitOfElectricPotential,
    UnitOfEnergy,
    UnitOfPower,
    UnitOfPressure,
    UnitOfTemperature,
    UnitOfTime,
)

# Conditional import für UnitOfRatio (nur ab HA 2026.7)
try:
    from homeassistant.const import UnitOfRatio

    UNIT_PERCENTAGE = UnitOfRatio.PERCENTAGE
except ImportError:
    # Fallback für ältere HA-Versionen
    UNIT_PERCENTAGE = "%"

from .const import COOLING_ENABLED_KEY
from .messages import MESSAGE_SENSORS
from .models import (
    RemkoButtonDef,
    RemkoClimateDef,
    RemkoEnergySensorDef,
    RemkoHotWaterDef,
    RemkoNumberDef,
    RemkoRegisterDef,
    RemkoSelectDef,
    RemkoSensorDef,
)
from .remko_enums import (
    CirculationDemandState,
    HeatingCircuitStatus,
    HeatPumpLockSignal,
    HeatPumpMode,
    HeatPumpStatus,
    HeatPumpSubStatus,
    HotWaterReqState,
    ModelType,
    OperatingState,
    RemkoDataType,
    RoomClimateMode,
    ScaleType,
    SwitchState,
)
from .utils import temperature_hysterese

# Older Home Assistant versions can expose the Kelvin value without a device class.
TEMPERATURE_DELTA_DEVICE_CLASS: Final = getattr(
    SensorDeviceClass, "TEMPERATURE_DELTA", None
)


BUTTONS: tuple[RemkoButtonDef, ...] = (
    RemkoButtonDef(
        key="action_heat_warm_water",
        read_key="action_heat_warm_water",
        icon="mdi:heat-wave",
        register_id=5693,
        option=SwitchState,
        data_type=RemkoDataType.UINT8,
        reset_delay=1,
        availability=lambda data, previous: (
            data["hot_water_req_state"].phys_value is not None
            and data["hot_water_req_state"].phys_value == HotWaterReqState.STANDBY
            and temperature_hysterese(
                actual=data["water_temp"].phys_value,
                target=data["water_temp_req"].phys_value,
                previous=previous,
                width=0.5,
            )
        ),
    ),
)


SELECTORS: tuple[RemkoSelectDef, ...] = (
    RemkoSelectDef(
        key="set_room_climate_mode",
        read_key="room_climate_mode",
        icon="mdi:home",
        register_id=1088,
        option=RoomClimateMode,
        disabled_by_default=True,
        # REQ-MODEL-009: Bei deaktivierter Kühlung verwendet die Steuerung
        # Register 1951 für die Raumklima-Einstellung.
        register_id_by_state={
            COOLING_ENABLED_KEY: {True: 1088, False: 1951},
        },
        # REQ-CTRL-028: Register 1951 erlaubt laut SMT-Werteübersicht
        # ausschließlich die Codes 1 bis 3; Kühlen ist nur bei 1088 zulässig.
        options_by_register_id={
            1088: tuple(RoomClimateMode),
            1951: (
                RoomClimateMode.AUTO,
                RoomClimateMode.HEATING,
                RoomClimateMode.STANDBY,
            ),
        },
    ),
)


NUMBERS: tuple[RemkoNumberDef, ...] = (
    RemkoNumberDef(
        key="set_cold_hotter",
        read_key="cold_hotter_state",
        device_class=SensorDeviceClass.TEMPERATURE,
        unit=UnitOfTemperature.KELVIN,
        icon="mdi:home-thermometer",
        min_value=-10,
        max_value=10,
        step=0.5,
        register_id=1946,
        data_type=RemkoDataType.INT16,
        scale_type=ScaleType.TEMPERATURE,
        disabled_by_default=True,
    ),
    RemkoNumberDef(
        key="set_water_temp_req",
        read_key="water_temp_req",
        device_class=SensorDeviceClass.TEMPERATURE,
        unit=UnitOfTemperature.CELSIUS,
        icon="mdi:thermometer-water",
        min_value=35,
        max_value=80,
        step=0.5,
        register_id=1082,
        data_type=RemkoDataType.INT16,
        scale_type=ScaleType.TEMPERATURE,
        disabled_by_default=True,
    ),
)


def _temperature_sensor(
    key: str,
    register_id: int,
    supported_models: tuple[ModelType, ...] | None = None,
) -> RemkoSensorDef:
    return RemkoSensorDef(
        key=key,
        unit=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:thermometer",
        register_id=register_id,
        data_type=RemkoDataType.INT16,
        scale_type=ScaleType.TEMPERATURE,
        supported_models=supported_models,
    )


def _switch_sensor(
    key: str,
    register_id: int,
    icon: str = "mdi:toggle-switch",
    supported_models: tuple[ModelType, ...] | None = None,
) -> RemkoSensorDef:
    return RemkoSensorDef(
        key=key,
        device_class=SensorDeviceClass.ENUM,
        icon=icon,
        register_id=register_id,
        option=SwitchState,
        data_type=RemkoDataType.INT8,
        supported_models=supported_models,
    )


def _measurement_sensor(
    key: str,
    register_id: int,
    unit: str | None = None,
    *,
    data_type: RemkoDataType = RemkoDataType.UINT16,
    scale_type: ScaleType = ScaleType.DEFAULT,
    display_precision: int = 0,
    icon: str | None = None,
    supported_models: tuple[ModelType, ...] | None = None,
) -> RemkoSensorDef:
    return RemkoSensorDef(
        key=key,
        unit=unit,
        state_class=SensorStateClass.MEASUREMENT,
        icon=icon,
        register_id=register_id,
        data_type=data_type,
        scale_type=scale_type,
        display_precision=display_precision,
        supported_models=supported_models,
    )


SENSORS: tuple[RemkoSensorDef, ...] = (
    # Übersicht
    RemkoSensorDef(
        key="cold_hotter_state",
        unit=UnitOfTemperature.KELVIN,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:thermometer",
        register_id=1946,
        data_type=RemkoDataType.INT16,
        scale_type=ScaleType.TEMPERATURE,
    ),
    RemkoSensorDef(
        key="room_climate_mode",
        device_class=SensorDeviceClass.ENUM,
        icon="mdi:state-machine",
        register_id=1088,
        # REQ-MODEL-023: Die Lese- und Einstellentität müssen abhängig vom
        # Kühlflag dasselbe Register verwenden.
        register_id_by_state={
            COOLING_ENABLED_KEY: {True: 1088, False: 1951},
        },
        option=RoomClimateMode,
        data_type=RemkoDataType.UINT8,
    ),
    RemkoSensorDef(
        key="operating_status",
        device_class=SensorDeviceClass.ENUM,
        icon="mdi:state-machine",
        register_id=5001,
        option=OperatingState,
        data_type=RemkoDataType.INT8,
    ),
    # Warmwasser
    RemkoSensorDef(
        key="water_temp_req",
        unit=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:thermometer-water",
        register_id=1082,
        data_type=RemkoDataType.INT16,
        scale_type=ScaleType.TEMPERATURE,
        disabled_by_default=True,
    ),
    _temperature_sensor("hot_water_target_temperature", 5038),
    RemkoSensorDef(
        key="water_temp",
        unit=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:thermometer-water",
        register_id=5039,
        data_type=RemkoDataType.INT16,
        scale_type=ScaleType.TEMPERATURE,
    ),
    RemkoSensorDef(
        key="hot_water_req_state",
        device_class=SensorDeviceClass.ENUM,
        icon="mdi:water-boiler",
        # entity_category=EntityCategory.DIAGNOSTIC,
        register_id=5064,
        option=HotWaterReqState,
        data_type=RemkoDataType.INT8,
    ),
    _switch_sensor("hot_water_diverter_valve", 5162, "mdi:valve"),
    RemkoSensorDef(
        key="hot_water_hygiene_function",
        device_class=SensorDeviceClass.ENUM,
        icon="mdi:water-check",
        register_id=5803,
        option=HotWaterReqState,
        data_type=RemkoDataType.INT8,
    ),
    RemkoSensorDef(
        key="hot_water_circulation_demand",
        device_class=SensorDeviceClass.ENUM,
        icon="mdi:pump",
        register_id=5133,
        option=CirculationDemandState,
        data_type=RemkoDataType.INT8,
    ),
    _temperature_sensor("hot_water_circulation_target_temperature", 5041),
    RemkoSensorDef(
        key="circulation_temp",
        unit=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:thermometer-water",
        register_id=5027,
        data_type=RemkoDataType.INT16,
        scale_type=ScaleType.TEMPERATURE,
    ),
    RemkoSensorDef(
        key="circulation_pump_state",
        device_class=SensorDeviceClass.ENUM,
        icon="mdi:pump",
        register_id=5151,
        option=SwitchState,
        data_type=RemkoDataType.INT8,
    ),
    # Hydraulik
    RemkoSensorDef(
        key="hydraulics_demand",
        device_class=SensorDeviceClass.ENUM,
        icon="mdi:hvac",
        register_id=5040,
        option=RoomClimateMode,
        data_type=RemkoDataType.UINT8,
    ),
    RemkoSensorDef(
        key="heating_req_temp",
        unit=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:thermometer-water",
        register_id=5085,
        data_type=RemkoDataType.INT16,
        scale_type=ScaleType.TEMPERATURE,
    ),
    RemkoSensorDef(
        key="heating_actual_temp",
        unit=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:thermometer-water",
        register_id=5190,
        data_type=RemkoDataType.INT16,
        scale_type=ScaleType.TEMPERATURE,
    ),
    RemkoSensorDef(
        key="hydraulics_thermal_power",
        unit=UnitOfPower.WATT,
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        register_id=5232,
        scale_type=ScaleType.POWER,
        display_precision=0,
    ),
    RemkoSensorDef(
        key="mixed_flow_temp",
        unit=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:thermometer-water",
        register_id=5741,
        data_type=RemkoDataType.INT16,
        scale_type=ScaleType.TEMPERATURE,
    ),
    RemkoSensorDef(
        key="mixed_return_temp",
        unit=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:thermometer-water",
        register_id=5476,
        register_id_by_model={
            ModelType.HTS_130: 5581,
            ModelType.WKF_70_F: 5581,
        },
        data_type=RemkoDataType.INT16,
        scale_type=ScaleType.TEMPERATURE,
    ),
    _measurement_sensor(
        "hydraulics_target_flow_rate",
        5073,
        "l/min",
        scale_type=ScaleType.TENTH,
        display_precision=1,
        icon="mdi:water",
    ),
    _measurement_sensor(
        "hydraulics_actual_flow_rate",
        5582,
        "l/min",
        scale_type=ScaleType.TENTH,
        display_precision=1,
        icon="mdi:water",
    ),
    _measurement_sensor(
        "hydraulics_actual_flow_rate_mixed",
        5740,
        "l/min",
        scale_type=ScaleType.TENTH,
        display_precision=1,
        icon="mdi:water",
    ),
    _measurement_sensor(
        "hydraulics_pump_speed", 5575, UNIT_PERCENTAGE, icon="mdi:pump"
    ),
    _measurement_sensor("bypass_position", 5155, UNIT_PERCENTAGE, icon="mdi:valve"),
    _switch_sensor("hydraulics_cooling_diverter_valve", 5166, "mdi:valve"),
    RemkoSensorDef(
        key="out_temp",
        unit=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:thermometer",
        register_id=5032,
        data_type=RemkoDataType.INT16,
        scale_type=ScaleType.TEMPERATURE,
    ),
    # Allgemeine Heizkreiswerte
    RemkoSensorDef(
        key="mixed_temp",
        unit=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:thermometer",
        register_id=5055,
        data_type=RemkoDataType.INT16,
        scale_type=ScaleType.TEMPERATURE,
    ),
    RemkoSensorDef(
        key="room_temp_req",
        unit=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:thermometer",
        register_id=5075,
        data_type=RemkoDataType.INT16,
        scale_type=ScaleType.TEMPERATURE,
    ),
    RemkoSensorDef(
        key="room_temp_act",
        unit=UnitOfTemperature.CELSIUS,
        device_class=SensorDeviceClass.TEMPERATURE,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:thermometer",
        register_id=5050,
        data_type=RemkoDataType.INT16,
        scale_type=ScaleType.TEMPERATURE,
    ),
    RemkoSensorDef(
        key="room_humidity",
        unit=UNIT_PERCENTAGE,
        device_class=SensorDeviceClass.HUMIDITY,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:cloud-percent",
        register_id=5066,
        display_precision=0,
    ),
    RemkoSensorDef(
        key="pump_speed",
        unit=UNIT_PERCENTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:pump",
        register_id=5576,  # 5043 - abs in rpm?
        display_precision=0,
    ),
    # Ungemischter Heizkreis
    RemkoSensorDef(
        key="heating_circuit_unmixed_operating_mode",
        device_class=SensorDeviceClass.ENUM,
        icon="mdi:hvac",
        register_id=5069,
        option=RoomClimateMode,
        data_type=RemkoDataType.UINT8,
    ),
    _temperature_sensor("heating_circuit_unmixed_target_temperature", 5033),
    _temperature_sensor("heating_circuit_unmixed_actual_temperature", 5034),
    _temperature_sensor("heating_circuit_unmixed_dew_point", 5070),
    RemkoSensorDef(
        key="heating_circuit_unmixed_status",
        device_class=SensorDeviceClass.ENUM,
        icon="mdi:state-machine",
        register_id=5710,
        option=HeatingCircuitStatus,
        data_type=RemkoDataType.UINT8,
    ),
    _temperature_sensor("heating_circuit_unmixed_setpoint_adjustment", 5717),
    # Wärmepumpe / Außengerät
    RemkoSensorDef(
        key="heat_pump_status",
        device_class=SensorDeviceClass.ENUM,
        icon="mdi:heat-pump",
        register_id=5049,
        option=HeatPumpStatus,
        data_type=RemkoDataType.UINT8,
    ),
    RemkoSensorDef(
        key="heat_pump_sub_status",
        device_class=SensorDeviceClass.ENUM,
        icon="mdi:state-machine",
        register_id=5473,
        option=HeatPumpSubStatus,
        data_type=RemkoDataType.UINT8,
    ),
    RemkoSensorDef(
        key="heat_pump_mode",
        device_class=SensorDeviceClass.ENUM,
        icon="mdi:hvac",
        register_id=5006,
        option=HeatPumpMode,
        data_type=RemkoDataType.INT8,
    ),
    _measurement_sensor(
        "heat_pump_lockout_time",
        5572,
        UnitOfTime.MINUTES,
        icon="mdi:timer-outline",
    ),
    _switch_sensor("heat_pump_defrost_status", 5626, "mdi:snowflake-melt"),
    _switch_sensor("heat_pump_compressor_status", 5625, "mdi:engine"),
    _switch_sensor("heat_pump_error_status", 5002, "mdi:alert-circle"),
    _switch_sensor("heat_pump_enable_signal", 5004, "mdi:check-circle"),
    _switch_sensor("heat_pump_compressor_lock", 5005, "mdi:lock"),
    RemkoSensorDef(
        key="heat_pump_lock_signal",
        device_class=SensorDeviceClass.ENUM,
        icon="mdi:lock-alert",
        register_id=5174,
        option=HeatPumpLockSignal,
        data_type=RemkoDataType.INT8,
    ),
    _measurement_sensor(
        "heat_pump_compressor_frequency", 5205, "Hz", icon="mdi:sine-wave"
    ),
    RemkoSensorDef(
        key="heat_pump_current",
        unit=UnitOfElectricCurrent.AMPERE,
        device_class=SensorDeviceClass.CURRENT,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:current-ac",
        entity_category=EntityCategory.DIAGNOSTIC,
        display_precision=1,
        register_id=5138,
        data_type=RemkoDataType.INT16,
        scale_type=ScaleType.TENTH,
    ),
    RemkoSensorDef(
        key="auxiliary_heat_generator_mains_voltage",
        unit=UnitOfElectricPotential.VOLT,
        device_class=SensorDeviceClass.VOLTAGE,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:sine-wave",
        entity_category=EntityCategory.DIAGNOSTIC,
        display_precision=2,
        register_id=5796,
        data_type=RemkoDataType.UINT16,
        scale_type=ScaleType.HUNDREDTH,
        disabled_by_default=True,
    ),
    RemkoSensorDef(
        key="fan_state",
        device_class=SensorDeviceClass.ENUM,
        icon="mdi:fan",
        register_id=5135,
        option=SwitchState,
        data_type=RemkoDataType.INT8,
    ),
    _temperature_sensor("heat_pump_hot_gas_temperature", 5146),
    _temperature_sensor("heat_pump_refrigerant_temperature", 5139),
    _temperature_sensor("heat_pump_register_temperature", 5200),
    _measurement_sensor(
        "heat_pump_expansion_valve_opening", 5615, UNIT_PERCENTAGE, icon="mdi:valve"
    ),
    RemkoSensorDef(
        key="power",
        unit=UnitOfPower.WATT,
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:transmission-tower",
        display_precision=0,
        register_id=5320,
        scale_type=ScaleType.POWER,
    ),
    RemkoSensorDef(
        key="power_input",
        unit=UnitOfPower.WATT,
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:transmission-tower",
        entity_category=EntityCategory.DIAGNOSTIC,
        display_precision=2,
        register_id=5579,
        data_type=RemkoDataType.UINT32,
        scale_type=ScaleType.HUNDREDTH,
        disabled_by_default=True,
    ),
    RemkoSensorDef(
        key="power_thermal",
        unit=UnitOfPower.WATT,
        device_class=SensorDeviceClass.POWER,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:fire",
        display_precision=0,
        register_id=5321,
        scale_type=ScaleType.POWER,
    ),
    RemkoSensorDef(
        key="compressor_starts",
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:counter",
        display_precision=0,
        register_id=5822,
    ),
    _measurement_sensor(
        "heat_pump_runtime_minutes",
        5823,
        UnitOfTime.MINUTES,
        icon="mdi:timer-outline",
    ),
    RemkoSensorDef(
        key="runtime_hours",
        unit=UnitOfTime.HOURS,
        device_class=SensorDeviceClass.DURATION,
        state_class=SensorStateClass.TOTAL_INCREASING,
        icon="mdi:timer-outline",
        display_precision=0,
        register_id=5824,
    ),
    _switch_sensor("heat_pump_four_way_valve", 5136, "mdi:valve"),
    RemkoSensorDef(
        key="heat_pump_meter_pulse_count",
        icon="mdi:counter",
        entity_category=EntityCategory.DIAGNOSTIC,
        display_precision=0,
        register_id=5108,
        data_type=RemkoDataType.UINT16,
        disabled_by_default=True,
    ),
    RemkoSensorDef(
        key="heat_pump_meter_constant_code",
        icon="mdi:counter",
        entity_category=EntityCategory.DIAGNOSTIC,
        display_precision=0,
        register_id=1848,
        data_type=RemkoDataType.INT8,
        disabled_by_default=True,
    ),
    # Kältekreis
    _temperature_sensor("heat_pump_outdoor_unit_air_temp", 5145),
    # HTS 80, HTS 90, HTS 110, HTS 130, HTS 200, HTS 260
    # WSP 80, WSP 110, WSP 140, WSP 180
    # aktuell nur HTS 130 integriert
    _temperature_sensor(
        "heat_pump_suction_gas_temp", 5612, supported_models=(ModelType.HTS_130,)
    ),
    _temperature_sensor(
        "heat_pump_evaporation_temp", 5627, supported_models=(ModelType.HTS_130,)
    ),
    _temperature_sensor(
        "heat_pump_condensation_temp", 5611, supported_models=(ModelType.HTS_130,)
    ),
    RemkoSensorDef(
        key="heat_pump_superheat",
        unit=UnitOfTemperature.KELVIN,
        device_class=TEMPERATURE_DELTA_DEVICE_CLASS,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:thermometer",
        register_id=5619,
        data_type=RemkoDataType.INT16,
        scale_type=ScaleType.TENTH,
        supported_models=(ModelType.HTS_130,),
    ),
    RemkoSensorDef(
        key="heat_pump_superheat_target",
        unit=UnitOfTemperature.KELVIN,
        device_class=TEMPERATURE_DELTA_DEVICE_CLASS,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:thermometer",
        register_id=5621,
        data_type=RemkoDataType.INT16,
        scale_type=ScaleType.TENTH,
        supported_models=(ModelType.HTS_130,),
    ),
    RemkoSensorDef(
        key="heat_pump_evaporation_pressure",
        unit=UnitOfPressure.BAR,
        device_class=SensorDeviceClass.PRESSURE,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:gauge-low",
        display_precision=1,
        register_id=5613,
        data_type=RemkoDataType.INT16,
        scale_type=ScaleType.TENTH,
        supported_models=(ModelType.HTS_130,),
    ),
    RemkoSensorDef(
        key="heat_pump_condensation_pressure",
        unit=UnitOfPressure.BAR,
        device_class=SensorDeviceClass.PRESSURE,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:gauge",
        display_precision=1,
        register_id=5614,
        data_type=RemkoDataType.INT16,
        scale_type=ScaleType.TENTH,
        supported_models=(ModelType.HTS_130,),
    ),
)

# binary_sensor:
#   5051 - "heat_gen_status": ["Heat generator status", "Wärmeerzeuger Status"]


CALCULATED_ENERGY_SENSORS: tuple[RemkoEnergySensorDef, ...] = (
    RemkoEnergySensorDef(
        key="energy_electrical",
        unit=UnitOfEnergy.KILO_WATT_HOUR,
        device_class=SensorDeviceClass.ENERGY,
        state_class=SensorStateClass.TOTAL_INCREASING,
        icon="mdi:transmission-tower",
        register_id=5105,
        data_type=RemkoDataType.UINT32,
        integrated_power="power",
        source_key="energy_electrical_raw",
    ),
)

ENERGY_SENSORS: tuple[RemkoEnergySensorDef, ...] = (
    RemkoEnergySensorDef(
        key="energy_electrical_raw",
        unit=UnitOfEnergy.KILO_WATT_HOUR,
        device_class=SensorDeviceClass.ENERGY,
        state_class=SensorStateClass.TOTAL_INCREASING,
        icon="mdi:transmission-tower",
        entity_category=EntityCategory.DIAGNOSTIC,
        display_precision=2,
        register_id=5105,
        data_type=RemkoDataType.UINT32,
        disabled_by_default=True,
    ),
    RemkoEnergySensorDef(
        key="hot_water_energy",
        unit=UnitOfEnergy.KILO_WATT_HOUR,
        device_class=SensorDeviceClass.ENERGY,
        state_class=SensorStateClass.TOTAL_INCREASING,
        icon="mdi:water-boiler",
        display_precision=0,
        register_id=5376,
        data_type=RemkoDataType.UINT32,
    ),
    RemkoEnergySensorDef(
        key="hydraulics_heating_energy",
        unit=UnitOfEnergy.KILO_WATT_HOUR,
        device_class=SensorDeviceClass.ENERGY,
        state_class=SensorStateClass.TOTAL_INCREASING,
        display_precision=0,
        register_id=5374,
        data_type=RemkoDataType.UINT32,
    ),
    RemkoEnergySensorDef(
        key="hydraulics_cooling_energy",
        unit=UnitOfEnergy.KILO_WATT_HOUR,
        device_class=SensorDeviceClass.ENERGY,
        state_class=SensorStateClass.TOTAL_INCREASING,
        display_precision=0,
        register_id=5010,
        data_type=RemkoDataType.UINT32,
    ),
    # Elektrische Energie nach Zeitraum
    RemkoEnergySensorDef(
        key="energy_electrical_hour",
        unit=UnitOfEnergy.KILO_WATT_HOUR,
        device_class=SensorDeviceClass.ENERGY,
        state_class=SensorStateClass.TOTAL_INCREASING,
        icon="mdi:lightning-bolt",
        display_precision=0,
        register_id=5388,
        data_type=RemkoDataType.UINT32,
    ),
    RemkoEnergySensorDef(
        key="energy_electrical_day",
        unit=UnitOfEnergy.KILO_WATT_HOUR,
        device_class=SensorDeviceClass.ENERGY,
        state_class=SensorStateClass.TOTAL_INCREASING,
        icon="mdi:lightning-bolt",
        display_precision=0,
        register_id=5293,
        data_type=RemkoDataType.UINT32,
    ),
    RemkoEnergySensorDef(
        key="energy_electrical_week",
        unit=UnitOfEnergy.KILO_WATT_HOUR,
        device_class=SensorDeviceClass.ENERGY,
        state_class=SensorStateClass.TOTAL_INCREASING,
        icon="mdi:lightning-bolt",
        display_precision=0,
        register_id=5294,
        data_type=RemkoDataType.UINT32,
    ),
    RemkoEnergySensorDef(
        key="energy_electrical_month",
        unit=UnitOfEnergy.KILO_WATT_HOUR,
        device_class=SensorDeviceClass.ENERGY,
        state_class=SensorStateClass.TOTAL_INCREASING,
        icon="mdi:lightning-bolt",
        display_precision=0,
        register_id=5295,
        data_type=RemkoDataType.UINT32,
    ),
    RemkoEnergySensorDef(
        key="energy_electrical_year",
        unit=UnitOfEnergy.KILO_WATT_HOUR,
        device_class=SensorDeviceClass.ENERGY,
        state_class=SensorStateClass.TOTAL_INCREASING,
        icon="mdi:lightning-bolt",
        display_precision=0,
        register_id=5296,
        data_type=RemkoDataType.UINT32,
    ),
    RemkoEnergySensorDef(
        key="energy_electrical_hour_temporary",
        unit=UnitOfEnergy.KILO_WATT_HOUR,
        device_class=SensorDeviceClass.ENERGY,
        state_class=SensorStateClass.TOTAL,
        icon="mdi:lightning-bolt",
        entity_category=EntityCategory.DIAGNOSTIC,
        display_precision=4,
        register_id=5389,
        data_type=RemkoDataType.UINT32,
        scale_type=ScaleType.TEN_THOUSANDTH,
    ),
    RemkoEnergySensorDef(
        key="energy_electrical_day_temporary",
        unit=UnitOfEnergy.KILO_WATT_HOUR,
        device_class=SensorDeviceClass.ENERGY,
        icon="mdi:lightning-bolt",
        entity_category=EntityCategory.DIAGNOSTIC,
        display_precision=4,
        register_id=5332,
        data_type=RemkoDataType.UINT32,
        scale_type=ScaleType.TEN_THOUSANDTH,
        disabled_by_default=True,
    ),
    RemkoEnergySensorDef(
        key="energy_electrical_hour_average",
        unit=UnitOfEnergy.KILO_WATT_HOUR,
        device_class=SensorDeviceClass.ENERGY,
        icon="mdi:lightning-bolt",
        entity_category=EntityCategory.DIAGNOSTIC,
        display_precision=4,
        register_id=5685,
        data_type=RemkoDataType.UINT32,
        scale_type=ScaleType.TEN_THOUSANDTH,
        disabled_by_default=True,
    ),
    RemkoEnergySensorDef(
        key="energy_electrical_day_average",
        unit=UnitOfEnergy.KILO_WATT_HOUR,
        device_class=SensorDeviceClass.ENERGY,
        icon="mdi:lightning-bolt",
        entity_category=EntityCategory.DIAGNOSTIC,
        display_precision=4,
        register_id=5686,
        data_type=RemkoDataType.UINT32,
        scale_type=ScaleType.TEN_THOUSANDTH,
        disabled_by_default=True,
    ),
)


HOT_WATER_SENSORS: tuple[RemkoHotWaterDef, ...] = (
    RemkoHotWaterDef(
        key="hot_water",
        icon="mdi:water-boiler",
        target_temperature_key="water_temp_req",
        current_temperature_key="water_temp",
        set_target_temperature_key="set_water_temp_req",
    ),
)

CLIMATE_SENSORS: tuple[RemkoClimateDef, ...] = (
    RemkoClimateDef(
        key="room_temp",
        target_temperature_key="room_temp_req",
        current_temperature_key="room_temp_act",
        set_target_temperature_key="set_cold_hotter",
        set_hvac_mode_key="set_room_climate_mode",
    ),
)

# REQ-MODEL-012: Interne Register liefern Hilfswerte für die Integration,
# ohne eigene Home-Assistant-Entitäten zu erzeugen.
INTERNAL_REGISTERS: tuple[RemkoRegisterDef, ...] = (
    RemkoRegisterDef(
        key=COOLING_ENABLED_KEY,
        register_id=5763,
        data_type=RemkoDataType.INT8,
        as_bool=True,
    ),
    RemkoRegisterDef(
        key="room_temperature_base",
        register_id=1800,
        data_type=RemkoDataType.INT16,
        scale_type=ScaleType.TEMPERATURE,
    ),
)


READABLE_REGISTERS = (
    *BUTTONS,
    *SENSORS,
    *ENERGY_SENSORS,
    *MESSAGE_SENSORS,
    *INTERNAL_REGISTERS,
)


def get_register_ids(model: ModelType | str | None = None) -> list[int]:
    """Return all register IDs needed to poll the specified model.

    Include the supported readable and internal definitions, their resolved
    model-specific IDs and every state-dependent candidate. For example, both
    room climate mode registers 1088 and 1951 must be requested even before
    the cooling flag is known. Definitions without a model-specific or default
    ID are skipped.

    Return a sorted list of unique protocol IDs. When model is None, only
    definitions supporting an unspecified model are considered.
    """
    queries: set[int] = set()

    for definition in READABLE_REGISTERS:
        register_id = definition.get_register_id_for_model(model)

        if register_id is None:
            continue

        queries.add(register_id)
        # REQ-MODEL-005: Alle zustandsabhängigen Kandidaten müssen schon in
        # der Abfrage vorliegen, weil der aktuelle Zustand erst danach feststeht.
        for mapping in definition.register_id_by_state.values():
            queries.update(mapping.values())

    return sorted(queries)


# "heating_circ_mode": 1972,  # switch
