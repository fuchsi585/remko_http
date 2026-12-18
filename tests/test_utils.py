"""Tests für Adressen, Registercodecs und Zeitstempel."""

import pytest

from custom_components.remko_http.remko_enums import RemkoDataType, ScaleType
from custom_components.remko_http.utils import (
    decode,
    encode,
    normalize_url_host,
    parse_datetime,
    round_number,
)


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
    """Normalisiere IPv6-Adressen und erhalte IPv4-Adressen unverändert."""
    assert normalize_url_host(host) == expected


@pytest.mark.parametrize(
    "host", ["remko.invalid", "[2001:db8::1]", "2001:db8::invalid"]
)
def test_normalize_url_host_rejects_invalid_ip(host: str) -> None:
    """Lehne ungültige IP-Adressen und bereits geklammerte IPv6-Adressen ab."""
    with pytest.raises(ValueError):
        normalize_url_host(host)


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
    """Prüfe die numerische Registerdekodierung für Werte mit und ohne Vorzeichen."""
    assert decode(hex_value, data_type) == expected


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
    """Prüfe die Skalierung numerischer Registerwerte."""
    assert decode(hex_value, RemkoDataType.UINT16) * scale.scale == expected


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
    """Prüfe die numerische Registerkodierung mit und ohne Vorzeichen."""
    assert encode(value, data_type) == expected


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
    """Prüfe die Rundung und Skalierung vor der Registerkodierung."""
    assert (
        encode(int(round_number(value) / scale.scale), RemkoDataType.UINT16) == expected
    )


@pytest.mark.parametrize("value", ["not-hex", "0"])
def test_decode_rejects_invalid_hex(value: str) -> None:
    """Lehne fehlerhafte Hexadezimalwerte bei der Dekodierung ab."""
    with pytest.raises(ValueError):
        decode(value, RemkoDataType.UINT16)


@pytest.mark.parametrize(
    ("value", "data_type"),
    [("00", RemkoDataType.UINT16), ("000000", RemkoDataType.UINT16)],
)
def test_decode_rejects_wrong_response_size(
    value: str, data_type: RemkoDataType
) -> None:
    """Lehne gültige Hexadezimalwerte mit falscher Bytebreite ab."""
    with pytest.raises(ValueError, match="expects 2 bytes"):
        decode(value, data_type)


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
    """Lehne Werte außerhalb des darstellbaren Registerbereichs ab."""
    with pytest.raises(ValueError, match="does not fit"):
        encode(value, data_type)


@pytest.mark.parametrize("value", [None, "", "invalid", 123])
def test_parse_datetime_returns_none_for_invalid_values(value: object) -> None:
    """Gib für fehlende oder ungültige Speicherzeitstempel None zurück."""
    assert parse_datetime(value) is None
