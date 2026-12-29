"""Electrical energy calculation."""

from dataclasses import replace
from datetime import datetime, timedelta
import logging

from .const import MAX_DIFF_TIME_ENERGY_FACTOR
from .definitions import CALCULATED_ENERGY_SENSORS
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

    result = {key: replace(value) for key, value in data.items()}
    max_diff_time = timedelta(seconds=polling_interval * MAX_DIFF_TIME_ENERGY_FACTOR)
    for definition in CALCULATED_ENERGY_SENSORS:
        if not definition.integrated_power:
            continue

        last_energy = (
            _get_numeric_value(previous.data, definition.key)
            if previous is not None
            else None
        )
        # Initialisierung beim Start oder bei fehlendem Energiewert.
        if previous is None or last_energy is None:
            initial = _initialize_energy(
                stored_energy=_get_numeric_value(stored.data, definition.key),
                stored_device_energy=_get_numeric_value(
                    stored.data, definition.source_key
                ),
                device_energy=_get_numeric_value(data, definition.source_key),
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
        last_power = _get_numeric_value(previous.data, definition.integrated_power)
        current_power = _get_numeric_value(data, definition.integrated_power)

        # Für die Trapezregel werden zwei gültige Leistungswerte benötigt.
        if previous.timestamp is None or last_power is None or current_power is None:
            continue

        elapsed = now - previous.timestamp
        # Ungültige Zeitdifferenz überspringen.
        if elapsed <= timedelta(0):
            continue

        # Größere Datenlücken können nicht zuverlässig integriert werden.
        if elapsed > max_diff_time:
            _LOGGER.warning(
                "Skipping energy integration because time delta is too large: %s",
                elapsed,
            )
            continue

        # Trapezregel zur Berechnung der zusätzlichen Energie in kWh.
        average_power = (last_power + current_power) / 2
        elapsed_hours = elapsed.total_seconds() / 3600

        energy.phys_value = last_energy + average_power * elapsed_hours / 1000

    return result


def _get_numeric_value(data: dict[str, DeviceValue], key: str | None) -> float | None:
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
    limit = 10 * elapsed.total_seconds() / 3600 + 1

    # Plausible Zählerdifferenz zur gespeicherten Energie addieren.
    if 0 <= delta <= limit:
        return stored_energy + delta

    # Zählerreset oder unplausibler Anstieg.
    return stored_energy
