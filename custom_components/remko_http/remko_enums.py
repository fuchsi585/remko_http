"""Constants for Remko Heatpump integration."""

from dataclasses import dataclass
from datetime import datetime
from enum import Enum, StrEnum
from typing import Self

from homeassistant.components.sensor import SensorDeviceClass


@dataclass
class DeviceValue:
    """Pair a decoded entity value with its raw register response."""

    key: str
    phys_value: int | float | str | None = None
    raw_value: str | None = None


@dataclass(frozen=True)
class EnergyReference:
    """Counter and calculated energy observed at a common reference point."""

    timestamp: str
    device_energy_kwh: float
    calculated_energy_kwh: float
    uncertainty_kwh: float
    source: str


@dataclass(frozen=True)
class EnergyGapEstimate:
    """Diagnostic estimate for one window containing missing power readings."""

    timestamp: str
    status: str
    reference: EnergyReference | None
    gap_count: int
    gap_seconds: float
    restart_recovery_kwh: float
    device_delta_kwh: float | None = None
    integrated_energy_kwh: float | None = None
    estimated_correction_kwh: float | None = None
    remaining_correction_kwh: float | None = None


@dataclass
class EnergyDiagnostics:
    """Track missing integration intervals and counter-based estimates."""

    reference: EnergyReference | None = None
    last_counter_kwh: float | None = None
    last_counter_at: str | None = None
    gap_count: int = 0
    gap_seconds: float = 0.0
    longest_gap_seconds: float = 0.0
    active_gap_seconds: float = 0.0
    window_gap_count: int = 0
    window_gap_seconds: float = 0.0
    restart_recovery_kwh: float = 0.0
    current_estimate: EnergyGapEstimate | None = None
    last_estimate: EnergyGapEstimate | None = None


@dataclass
class CoordinatorSnapshot:
    """Hold a set of coordinator values and the time they were recorded."""

    data: dict[str, DeviceValue]
    timestamp: datetime | None
    energy_diagnostics: EnergyDiagnostics | None = None


class MappedStrEnum(StrEnum):
    """Represent enum values with explicit register codes."""

    _hex_value: str

    def __new__(cls, value: str, hex_value: str) -> Self:
        """Create a string enum member with its register code."""
        member = str.__new__(cls, value)
        member._value_ = value
        member._hex_value = hex_value
        return member

    @property
    def hex_value(self) -> str:
        """Return the hexadecimal register code."""
        return self._hex_value

    @classmethod
    def from_hex(cls, value: str) -> Self | str:
        """Decode a register value or return an unknown-status message."""
        for member in cls:
            if member.hex_value == value:
                return member

        return f"Status N/A: {value}"


class ModelType(MappedStrEnum):
    """Identify the heat pump model reported by the controller."""

    CODING_ERROR = ("error", "00")
    HTS_130 = ("HTS 130", "11")
    WKF_70_F = ("WKF 70 (F)", "06")
    WKF_85_A = ("WKF 85 (A)", "07")
    WKF_180_C = ("WKF 180 (C)", "08")
    WKF_120_C = ("WKF 120 (C)", "09")
    WKF_180_F = ("WKF 180 (F)", "0A")
    WKF_120_F = ("WKF 120 (F)", "0B")
    WKF_120_DUO = ("WKF 120 Duo", "FD")
    WKF_180_DUO = ("WKF 180 Duo", "FE")
    NO_NAME = ("Unknown Model", "FF")


class RemkoDataType(Enum):
    """Define the width and signedness of a register integer."""

    UINT8 = (1, False)
    INT8 = (1, True)
    UINT16 = (2, False)
    INT16 = (2, True)
    UINT32 = (4, False)
    INT32 = (4, True)

    @property
    def response_size(self) -> int:
        """Return the register response size in bytes."""
        return self.value[0]

    @property
    def signed(self) -> bool:
        """Return whether the register integer is signed."""
        return self.value[1]


class ScaleType(StrEnum):
    """Define multipliers for converting raw integers to physical values."""

    TEMPERATURE = SensorDeviceClass.TEMPERATURE
    POWER = SensorDeviceClass.POWER
    TENTH = "tenth"
    HUNDREDTH = "hundredth"
    TEN_THOUSANDTH = "ten_thousandth"
    DEFAULT = "default"

    @property
    def scale(self) -> int | float:
        """Return the multiplier for converting the raw value."""
        return {
            "default": 1,
            "tenth": 0.1,
            "hundredth": 0.01,
            "ten_thousandth": 0.0001,
            SensorDeviceClass.TEMPERATURE: 0.1,
            SensorDeviceClass.POWER: 100,
        }[self]


class RoomClimateMode(MappedStrEnum):
    """Represent the selectable modes of the room climate control."""

    AUTO = ("auto", "01")
    HEATING = ("heating", "02")
    STANDBY = ("standby", "03")
    COOLING = ("cooling", "04")


class HotWaterReqState(MappedStrEnum):
    """Indicate whether domestic hot water is being requested."""

    STANDBY = ("standby", "00")
    ACTIVE = ("active", "01")


class SwitchState(MappedStrEnum):
    """Represent the on and off values of a binary register."""

    OFF = ("off", "00")
    ON = ("on", "01")


class OperatingState(MappedStrEnum):
    """Represent the current operating state reported by the controller."""

    UNKNOWN = ("unknown", "00")
    FAULT = ("fault", "01")
    DEFROST = ("defrosting", "02")
    DEFROSTBUFFER = ("defrost_buffer", "03")
    DHWBUFFER = ("dhw_buffer", "04")
    ENERGYSTORAGE = ("energy_storage", "05")
    HEATING = ("heating", "06")
    COOLING = ("cooling", "07")
    CIRCULATION = ("circulation", "09")
    STANDBY = ("standby", "0A")
    FROSTPROTECT = ("frost_protection", "0C")
    READY = ("ready", "40")


class IndexedStrEnum(StrEnum):
    """Represent enum values using their zero-based register index."""

    @property
    def hex_value(self) -> str:
        """Return the hexadecimal register code."""
        return f"{list(type(self)).index(self):02X}"

    @classmethod
    def from_hex(cls, value: str) -> Self | str:
        """Decode a register value or return an unknown-status message."""
        try:
            index = int(value, 16)
        except ValueError:
            return f"Status N/A: {value}"

        if 0 <= index < len(cls):
            return list(cls)[index]

        return f"Status N/A: {value}"


class HeatingCircuitStatus(IndexedStrEnum):
    """Represent the operating status of a heating circuit."""

    AUTO = "auto"
    COMFORT = "comfort"
    STANDBY = "standby"
    ECO = "eco"
    PROTECTION = "protection"


class HeatPumpStatus(IndexedStrEnum):
    """Represent the main status of the heat pump."""

    READY = "ready"
    LEAD_TIME = "lead_time"
    BLOCKED = "blocked"
    LOCKOUT_TIME = "lockout_time"
    LOCKED = "locked"
    DISABLED = "disabled"


class HeatPumpSubStatus(IndexedStrEnum):
    """Represent the detailed operating status of the heat pump."""

    OFF = "off"
    COOLING = "cooling"
    HEATING = "heating"
    ALARM = "alarm"
    TRANSITION_TO_COOLING = "transition_to_cooling"
    DEFROSTING = "defrosting"
    WAITING = "waiting"
    STANDBY = "standby"
    TRANSITION_TO_HEATING = "transition_to_heating"
    STOP = "stop"
    MANUAL = "manual"
    START = "start"
    EVU_BLOCK = "evu_block"


class HeatPumpMode(IndexedStrEnum):
    """Distinguish the heat pump's heating and cooling modes."""

    COOLING = "cooling"
    HEATING = "heating"


class HeatPumpLockSignal(IndexedStrEnum):
    """Indicate whether the heat pump is blocked or released."""

    BLOCKED = "blocked"
    RELEASED = "released"


class CirculationDemandState(IndexedStrEnum):
    """Represent the state of the domestic hot water circulation request."""

    STANDBY = "standby"
    ACTIVE = "active"
    BLOCKED = "blocked"
