"""Electrical energy calculation."""

from copy import deepcopy
from datetime import datetime, timedelta
import logging
from math import isfinite
from typing import TypeGuard

from .const import (
    COUNTER_STEP_KWH,
    ENERGY_SENSORS,
    MAX_DIFF_TIME_ENERGY_FACTOR,
    MAX_POWER_KW,
)
from .models import RemkoEnergySensorDef
from .remko_enums import CoordinatorSnapshot, DeviceValue

_LOGGER = logging.getLogger(__name__)


def calculate_energy(
    data: dict[str, DeviceValue],
    previous: CoordinatorSnapshot | None,
    stored: CoordinatorSnapshot,
    now: datetime,
    polling_interval: int,
) -> dict[str, DeviceValue]:
    """Calculate accumulated electrical energy."""

    result = deepcopy(data)
    for definition in ENERGY_SENSORS:
        if not definition.integrated_power:
            continue

        last_energy = (
            get_numeric_value(previous.data, definition.key)
            if previous is not None
            else None
        )
        # Initialisierung beim Start oder bei fehlendem Energiewert.
        if previous is None or last_energy is None:
            initial = _initialize_energy(
                stored_energy=get_numeric_value(stored.data, definition.key),
                stored_device_energy=get_numeric_value(
                    stored.data, definition.source_key
                ),
                device_energy=get_numeric_value(data, definition.source_key),
                stored_at=stored.timestamp,
                now=now,
            )
            if initial is not None:
                result[definition.key] = DeviceValue(
                    key=definition.key, phys_value=initial
                )

            continue

        # Letzten Energiewert auch bei fehlenden Messwerten erhalten.
        energy = DeviceValue(key=definition.key, phys_value=last_energy)
        result[definition.key] = energy
        increase = integration_amount(
            data, previous, definition, now, polling_interval, warn_on_gap=True
        )
        if increase is not None:
            energy.phys_value = last_energy + increase

    return result


def integration_amount(
    data: dict[str, DeviceValue],
    previous: CoordinatorSnapshot | None,
    definition: RemkoEnergySensorDef,
    now: datetime,
    polling_interval: int,
    *,
    warn_on_gap: bool = False,
) -> float | None:
    """Return the energy for a valid trapezoidal interval, or None if skipped."""
    if (
        previous is None
        or get_numeric_value(previous.data, definition.key) is None
        or previous.timestamp is None
        or previous.timestamp.utcoffset() is None
        or now.utcoffset() is None
    ):
        return None

    last_power = get_numeric_value(previous.data, definition.integrated_power)
    current_power = get_numeric_value(data, definition.integrated_power)
    if not is_valid_energy_value(last_power) or not is_valid_energy_value(
        current_power
    ):
        return None

    elapsed = now - previous.timestamp
    if elapsed <= timedelta(0):
        return None
    if elapsed > timedelta(seconds=polling_interval * MAX_DIFF_TIME_ENERGY_FACTOR):
        if warn_on_gap:
            _LOGGER.warning(
                "Skipping energy integration because time delta is too large: %s",
                elapsed,
            )
        return None

    average_power = (last_power + current_power) / 2
    return average_power * (elapsed.total_seconds() / 3600) / 1000


def is_valid_energy_value(value: object) -> TypeGuard[int | float]:
    """Check whether a non-negative energy or power value is finite."""
    if not isinstance(value, (int, float)) or isinstance(value, bool) or value < 0:
        return False
    try:
        return isfinite(value)
    except OverflowError:
        return False


def get_numeric_value(data: dict[str, DeviceValue], key: str | None) -> float | None:
    """Return a numeric device value if available."""
    value = data.get(key) if key is not None else None

    if value is not None and isinstance(value.phys_value, (int, float)):
        return value.phys_value

    return None


def _initialize_energy(
    *,
    stored_energy: float | None,
    stored_device_energy: float | None,
    device_energy: float | None,
    stored_at: datetime | None,
    now: datetime,
) -> float | None:
    """Determine the initial electrical energy value."""
    # Erstinitialisierung ohne gespeicherten Energiewert.
    if stored_energy is None:
        return device_energy

    # Ohne beide Gerätezähler kann keine Differenz berechnet werden.
    if stored_device_energy is None or device_energy is None:
        return stored_energy

    # Ohne gültigen Zeitstempel ist keine Wiederherstellung möglich.
    if stored_at is None or stored_at.utcoffset() is None:
        return stored_energy
    elapsed = now - stored_at

    # Gespeicherter Zeitstempel liegt in der Zukunft.
    if elapsed < timedelta(0):
        return stored_energy

    # Verbrauch seit der letzten Speicherung ermitteln.
    delta = device_energy - stored_device_energy

    # Maximal 10 kW Leistungsaufnahme plus 1 kWh Zählertoleranz.
    limit = MAX_POWER_KW * elapsed.total_seconds() / 3600 + COUNTER_STEP_KWH

    # Plausible Zählerdifferenz zur gespeicherten Energie addieren.
    if 0 <= delta <= limit:
        return stored_energy + delta

    # Zählerreset oder unplausibler Anstieg.
    return stored_energy
