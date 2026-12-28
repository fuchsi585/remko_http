"""Unit tests for constants, protocol data types and enum values."""

import pytest

from custom_components.remko_http.const import (
    CONF_HOST,
    CONF_SCAN_INTERVAL,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    HTTP_REQ_SERIAL_NUMBER,
    SLEEP_TIME_AFTER_SET_REQ,
)
from custom_components.remko_http.remko_enums import (
    CirculationDemandState,
    HeatingCircuitStatus,
    HeatPumpLockSignal,
    HeatPumpMode,
    HeatPumpStatus,
    HeatPumpSubStatus,
    IndexedStrEnum,
    RemkoDataType,
    ScaleType,
)
from custom_components.remko_http.utils import decode, encode


@pytest.mark.requirement("REQ-CFG-003", "REQ-ENT-011", "REQ-WRITE-003")
def test_constants() -> None:
    """Check the integration's constant values."""
    assert CONF_HOST == "host"
    assert CONF_SCAN_INTERVAL == "scan_interval"
    assert DOMAIN == "remko_http"
    assert DEFAULT_SCAN_INTERVAL == 20
    assert SLEEP_TIME_AFTER_SET_REQ == 0.4
    assert HTTP_REQ_SERIAL_NUMBER == 5700


@pytest.mark.requirement("REQ-CODEC-001")
def test_all_protocol_data_types() -> None:
    """Check byte width and signedness of every protocol data type."""
    assert {
        data_type: (data_type.response_size, data_type.signed)
        for data_type in RemkoDataType
    } == {
        RemkoDataType.UINT8: (1, False),
        RemkoDataType.INT8: (1, True),
        RemkoDataType.UINT16: (2, False),
        RemkoDataType.INT16: (2, True),
        RemkoDataType.UINT32: (4, False),
        RemkoDataType.INT32: (4, True),
    }


@pytest.mark.requirement("REQ-CODEC-001", "REQ-CODEC-003")
@pytest.mark.parametrize(
    "data_type", list(RemkoDataType), ids=lambda data_type: data_type.name
)
def test_all_protocol_data_types_round_trip(data_type: RemkoDataType) -> None:
    """Check encoding and decoding at the limits of every data type."""
    bits = data_type.response_size * 8
    minimum = -(2 ** (bits - 1)) if data_type.signed else 0
    maximum = 2 ** (bits - int(data_type.signed)) - 1
    for value in (minimum, 0, maximum):
        assert decode(encode(value, data_type), data_type) == value


@pytest.mark.requirement("REQ-CODEC-004")
def test_all_scaling_factors() -> None:
    """Check scaling factors for physical measurements."""
    assert {scale_type: scale_type.scale for scale_type in ScaleType} == {
        ScaleType.DEFAULT: 1,
        ScaleType.TENTH: 0.1,
        ScaleType.HUNDREDTH: 0.01,
        ScaleType.TEN_THOUSANDTH: 0.0001,
        ScaleType.TEMPERATURE: 0.1,
        ScaleType.POWER: 100,
    }


@pytest.mark.requirement("REQ-CODEC-007")
@pytest.mark.parametrize(
    "enum_type",
    [
        HeatingCircuitStatus,
        HeatPumpStatus,
        HeatPumpSubStatus,
        HeatPumpMode,
        HeatPumpLockSignal,
        CirculationDemandState,
    ],
    ids=lambda enum_type: enum_type.__name__,
)
@pytest.mark.parametrize(
    "raw_value",
    ["-1", "FF", "ZZ"],
    ids=["negative-index", "out-of-range", "invalid-hex"],
)
def test_indexed_enum_rejects_invalid_values(
    enum_type: type[IndexedStrEnum], raw_value: str
) -> None:
    """Reject invalid register values when converting to an enum."""
    assert enum_type.from_hex(raw_value) == f"Status N/A: {raw_value}"


@pytest.mark.requirement("REQ-CODEC-008")
def test_heat_pump_operating_states_match_remko_protocol() -> None:
    """Check all documented operating states of REMKO register 5473."""
    assert {member.hex_value: member.value for member in HeatPumpSubStatus} == {
        "00": "off",
        "01": "cooling",
        "02": "heating",
        "03": "alarm",
        "04": "transition_to_cooling",
        "05": "defrosting",
        "06": "waiting",
        "07": "standby",
        "08": "transition_to_heating",
        "09": "stop",
        "0A": "manual",
        "0B": "start",
        "0C": "evu_block",
    }
