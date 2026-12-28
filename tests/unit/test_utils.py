"""Tests for addresses, register codecs and timestamps."""

import pytest

from custom_components.remko_http.remko_enums import RemkoDataType, ScaleType
from custom_components.remko_http.utils import (
    decode,
    encode,
    normalize_url_host,
    parse_datetime,
    round_number,
)


@pytest.mark.requirement("REQ-HTTP-001")
@pytest.mark.parametrize(
    ("host", "expected"),
    [
        ("192.168.1.50", "192.168.1.50"),
        ("2001:db8::1", "[2001:db8::1]"),
        ("2001:0db8:0000:0000:0000:0000:0000:0001", "[2001:db8::1]"),
        ("::1", "[::1]"),
    ],
)
def test_normalize_url_host(host: str, expected: str) -> None:
    """Normalize IPv6 addresses and preserve IPv4 addresses unchanged."""
    assert normalize_url_host(host) == expected


@pytest.mark.requirement("REQ-HTTP-012")
@pytest.mark.parametrize(
    "host", ["remko.invalid", "[2001:db8::1]", "2001:db8::invalid"]
)
def test_normalize_url_host_rejects_invalid_ip(host: str) -> None:
    """Reject invalid IP addresses and already bracketed IPv6 addresses."""
    with pytest.raises(ValueError):
        normalize_url_host(host)


@pytest.mark.requirement("REQ-CODEC-001")
@pytest.mark.parametrize(
    ("hex_value", "data_type", "expected"),
    [
        ("0000", RemkoDataType.UINT16, 0),
        ("0001", RemkoDataType.UINT16, 1),
        ("FFFF", RemkoDataType.INT16, -1),
        ("8000", RemkoDataType.INT16, -32768),
        ("00000064", RemkoDataType.UINT32, 100),
    ],
)
def test_decode_numeric_value(
    hex_value: str, data_type: RemkoDataType, expected: int
) -> None:
    """Check signed and unsigned numeric register decoding."""
    assert decode(hex_value, data_type) == expected


@pytest.mark.requirement("REQ-CODEC-004")
@pytest.mark.parametrize(
    ("hex_value", "scale", "expected"),
    [
        ("000A", ScaleType.TEMPERATURE, 1.0),
        ("0002", ScaleType.POWER, 200),
    ],
)
def test_decode_device_value_scaling(
    hex_value: str, scale: ScaleType, expected: float
) -> None:
    """Check scaling of numeric register values."""
    assert decode(hex_value, RemkoDataType.UINT16) * scale.scale == expected


@pytest.mark.requirement("REQ-CODEC-001", "REQ-CODEC-003")
@pytest.mark.parametrize(
    ("value", "data_type", "expected"),
    [
        (0, RemkoDataType.UINT16, "0000"),
        (1, RemkoDataType.UINT16, "0001"),
        (-1, RemkoDataType.INT16, "FFFF"),
        (-32768, RemkoDataType.INT16, "8000"),
        (100, RemkoDataType.UINT32, "00000064"),
    ],
)
def test_encode_numeric_value(
    value: int, data_type: RemkoDataType, expected: str
) -> None:
    """Check signed and unsigned numeric register encoding."""
    assert encode(value, data_type) == expected


@pytest.mark.requirement("REQ-CODEC-005")
@pytest.mark.parametrize(
    ("value", "scale", "expected"),
    [
        (1.0, ScaleType.TEMPERATURE, "000A"),
        (1.2, ScaleType.TEMPERATURE, "000A"),
        (1.7, ScaleType.TEMPERATURE, "000F"),  # auf 1.5
        (200, ScaleType.POWER, "0002"),
    ],
)
def test_encode_device_value_scaling(
    value: float, scale: ScaleType, expected: str
) -> None:
    """Check rounding and scaling before register encoding."""
    assert (
        encode(int(round_number(value) / scale.scale), RemkoDataType.UINT16) == expected
    )


@pytest.mark.requirement("REQ-CODEC-002")
@pytest.mark.parametrize("value", ["not-hex", "0"])
def test_decode_rejects_invalid_hex(value: str) -> None:
    """Reject malformed hexadecimal values during decoding."""
    with pytest.raises(ValueError):
        decode(value, RemkoDataType.UINT16)


@pytest.mark.requirement("REQ-CODEC-002")
@pytest.mark.parametrize(
    ("value", "data_type"),
    [("00", RemkoDataType.UINT16), ("000000", RemkoDataType.UINT16)],
)
def test_decode_rejects_wrong_response_size(
    value: str, data_type: RemkoDataType
) -> None:
    """Reject valid hexadecimal values with the wrong byte width."""
    with pytest.raises(ValueError, match="expects 2 bytes"):
        decode(value, data_type)


@pytest.mark.requirement("REQ-CODEC-010")
@pytest.mark.parametrize(
    ("value", "data_type"),
    [
        (-1, RemkoDataType.UINT8),
        (256, RemkoDataType.UINT8),
        (-32769, RemkoDataType.INT16),
        (32768, RemkoDataType.INT16),
    ],
)
def test_encode_rejects_values_outside_data_type(
    value: int, data_type: RemkoDataType
) -> None:
    """Reject values outside the representable register range."""
    with pytest.raises(ValueError, match="does not fit"):
        encode(value, data_type)


@pytest.mark.requirement("REQ-NRG-020")
@pytest.mark.parametrize("value", [None, "", "invalid", 123])
def test_parse_datetime_returns_none_for_invalid_values(value: object) -> None:
    """Return None for missing or invalid storage timestamps."""
    assert parse_datetime(value) is None
