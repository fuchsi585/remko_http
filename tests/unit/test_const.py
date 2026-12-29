"""Unit tests for constants, protocol data types and enum values."""

import logging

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
    HotWaterReqState,
    IndexedStrEnum,
    MappedStrEnum,
    ModelType,
    OperatingState,
    RemkoDataType,
    RoomClimateMode,
    ScaleType,
    SwitchState,
)
from custom_components.remko_http.utils import decode, encode


@pytest.mark.requirement("REQ-CFG-003", "REQ-ENT-011", "REQ-WRITE-002")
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
    """Decode invalid indexed enum values as None without raising exceptions.

    Exercise negative indices, indices beyond the available members and
    malformed hexadecimal input for each indexed REMKO enumeration.
    """
    assert enum_type.from_hex(raw_value) is None


@pytest.mark.requirement("REQ-CODEC-007")
@pytest.mark.parametrize(
    "enum_type",
    [ModelType, RoomClimateMode, HotWaterReqState, SwitchState, OperatingState],
    ids=lambda enum_type: enum_type.__name__,
)
@pytest.mark.parametrize(
    "raw_value",
    [pytest.param("AB", id="unassigned-code"), pytest.param("ZZ", id="invalid-hex")],
)
def test_mapped_enum_rejects_invalid_values(
    enum_type: type[MappedStrEnum], raw_value: str
) -> None:
    """Return None for unknown raw codes in every explicitly mapped enum.

    Both unassigned hexadecimal codes and malformed hexadecimal strings
    must produce an unknown decoded value without raising an exception.
    """
    assert enum_type.from_hex(raw_value) is None


@pytest.mark.requirement("REQ-CODEC-011")
@pytest.mark.parametrize(
    ("enum_type", "raw_value"),
    [
        pytest.param(OperatingState, "AB", id="mapped-unassigned"),
        pytest.param(OperatingState, "ZZ", id="mapped-invalid-hex"),
        pytest.param(HeatingCircuitStatus, "-1", id="indexed-negative"),
        pytest.param(HeatingCircuitStatus, "FF", id="indexed-out-of-range"),
        pytest.param(HeatingCircuitStatus, "ZZ", id="indexed-invalid-hex"),
    ],
)
def test_invalid_enum_codes_are_logged(
    enum_type: type[MappedStrEnum] | type[IndexedStrEnum],
    raw_value: str,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """Log the original invalid enum code at debug level.

    Cover both enum decoder implementations and each invalid-input path.
    Capture the emitted log records independently of the returned value so
    that missing debug logging is detected even if decoding is incorrect.
    """
    caplog.clear()
    with caplog.at_level(logging.DEBUG, logger="custom_components.remko_http"):
        enum_type.from_hex(raw_value)

    assert any(
        record.name.startswith("custom_components.remko_http")
        and record.levelno == logging.DEBUG
        and raw_value in record.getMessage()
        for record in caplog.records
    )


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
