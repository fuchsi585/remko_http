"""Encode, decode, and format values for the REMKO heat pump."""

import contextlib
from datetime import datetime
from ipaddress import IPv6Address, ip_address
from typing import Any

from .remko_enums import DeviceValue, RemkoDataType


def decode(value: str, data_type: RemkoDataType) -> int:
    """Decode a hexadecimal register response as a big-endian integer."""
    raw = bytes.fromhex(value)

    if len(raw) != data_type.response_size:
        raise ValueError(
            f"{data_type.name} expects {data_type.response_size} bytes, got {len(raw)}"
        )

    return int.from_bytes(
        raw,
        byteorder="big",
        signed=data_type.signed,
    )


def encode(value: int, data_type: RemkoDataType) -> str:
    """Encode an integer as uppercase, big-endian hexadecimal for a register."""
    try:
        raw = value.to_bytes(
            length=data_type.response_size,
            byteorder="big",
            signed=data_type.signed,
        )
    except OverflowError as err:
        raise ValueError(f"{value} does not fit into {data_type.name}") from err

    return raw.hex().upper()


def format_decoded_data(data: dict[str, DeviceValue]) -> str:
    """Format decoded and raw register values for logging, sorted by key."""
    lines = ["Decoded data:"]

    for key, value in sorted(data.items()):
        physical_value = format_log_value(value.phys_value)
        lines.append(f"  {key:<25} = {physical_value:<12} (raw: {value.raw_value})")

    return "\n".join(lines)


def format_log_value(value: Any) -> str:
    """Render a value for logging using compact formatting for floats."""
    if isinstance(value, float):
        return f"{value:g}"
    return str(value)


def parse_datetime(raw: Any) -> datetime | None:
    """Parse an ISO format datetime string into a datetime object."""
    if not raw:
        return None
    try:
        return datetime.fromisoformat(raw)
    except (TypeError, ValueError):
        return None


def round_number(value: float) -> float:
    """Round a number to the nearest half unit."""
    return round(value * 2) / 2


def normalize_url_host(host: str) -> str:
    """Format an IP address for use as a URL host."""
    address = ip_address(host)
    if isinstance(address, IPv6Address):
        return f"[{address.compressed}]"
    return address.compressed


def normalize_serial_number(value: object) -> str | None:
    """Return a nonempty serial number from the device response."""
    return (value.strip() or None) if isinstance(value, str) else None


def temperature_hysterese(
    actual: float | None,
    target: float | None,
    previous: bool | None,
    width: float,
    *,
    above: bool = False,
) -> bool:
    """Use the previous state and a deadband to check a temperature threshold."""
    if actual is None or target is None:
        raise ValueError("Missing temperature")

    if width <= 0:
        raise ValueError("Hysteresis width must be positive")

    if previous is None or previous:
        # initial Zustand oder alter Zustand ist True
        return actual > target if above else actual < target

    return actual >= target + width if above else actual <= target - width


def parse_diagnostic_ids(register_ids_as_str: str) -> tuple[int, ...]:
    """Parse comma-separated register IDs, skipping invalid entries."""
    result: list = []
    register_ids = register_ids_as_str.split(",")

    for register_id in register_ids:
        with contextlib.suppress(ValueError):
            result.append(int(register_id.strip()))

    return tuple(result)
