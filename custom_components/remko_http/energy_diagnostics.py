"""Diagnostic estimates of missing electrical energy."""

from dataclasses import replace
from datetime import datetime
import logging
from typing import Any

from .const import COUNTER_STEP_KWH, ENERGY_SENSORS, MAX_POWER_KW
from .energy import get_numeric_value, integration_amount, is_valid_energy_value
from .remko_enums import (
    CoordinatorSnapshot,
    EnergyDiagnostics,
    EnergyGapEstimate,
    EnergyReference,
)
from .utils import parse_datetime

_LOGGER = logging.getLogger(__name__)
ELECTRICAL_ENERGY = next(
    sensor for sensor in ENERGY_SENSORS if sensor.key == "energy_electrical"
)


def _seconds_since(now: datetime, timestamp: datetime | None) -> float | None:
    """Return a positive duration between valid, timezone-aware readings."""
    if timestamp is None or timestamp.utcoffset() is None or now <= timestamp:
        return None
    return (now - timestamp).total_seconds()


def _energy_reference(
    snapshot: CoordinatorSnapshot,
    uncertainty: float = COUNTER_STEP_KWH,
    source: str = "snapshot",
) -> EnergyReference | None:
    """Use a snapshot as a coarse reference, or as an observed counter step."""
    counter = get_numeric_value(snapshot.data, ELECTRICAL_ENERGY.source_key)
    calculated = get_numeric_value(snapshot.data, ELECTRICAL_ENERGY.key)
    timestamp = snapshot.timestamp
    if (
        not is_valid_energy_value(counter)
        or not is_valid_energy_value(calculated)
        or timestamp is None
        or timestamp.utcoffset() is None
    ):
        return None
    return EnergyReference(
        timestamp=timestamp.isoformat(),
        device_energy_kwh=counter,
        calculated_energy_kwh=calculated,
        uncertainty_kwh=uncertainty,
        source=source,
    )


def _gap_estimate(
    state: EnergyDiagnostics,
    snapshot: CoordinatorSnapshot,
    status: str,
) -> EnergyGapEstimate:
    """Estimate missing energy from an aligned window without booking it."""
    estimate = EnergyGapEstimate(
        timestamp=snapshot.timestamp.isoformat(),
        status=status,
        reference=state.reference,
        gap_count=state.window_gap_count,
        gap_seconds=state.window_gap_seconds,
        restart_recovery_kwh=state.restart_recovery_kwh,
    )
    if status not in ("provisional", "closed"):
        return estimate

    current = _energy_reference(snapshot)
    reference = state.reference
    if current is None:
        return replace(estimate, status="waiting_for_counter")
    if reference is None:
        return replace(estimate, status="missing_reference")

    device_delta = current.device_energy_kwh - reference.device_energy_kwh
    integrated = (
        current.calculated_energy_kwh
        - reference.calculated_energy_kwh
        - state.restart_recovery_kwh
    )
    correction = max(0.0, device_delta - integrated - reference.uncertainty_kwh)
    estimate = replace(
        estimate,
        device_delta_kwh=device_delta,
        integrated_energy_kwh=integrated,
        estimated_correction_kwh=correction,
    )
    # A missing interval cannot consume more than the assumed maximum power.
    maximum_gap_energy = MAX_POWER_KW * state.window_gap_seconds / 3600
    if integrated < -1e-9 or correction > maximum_gap_energy:
        return replace(estimate, status="implausible_correction")
    return replace(
        estimate,
        remaining_correction_kwh=max(0.0, correction - state.restart_recovery_kwh),
    )


def _record_gap(state: EnergyDiagnostics, elapsed: float) -> None:
    """Count consecutive skipped intervals as one gap."""
    if not state.active_gap_seconds:
        state.gap_count += 1
    if not state.active_gap_seconds or not state.window_gap_seconds:
        state.window_gap_count += 1
    state.active_gap_seconds += elapsed
    state.gap_seconds += elapsed
    state.window_gap_seconds += elapsed
    state.longest_gap_seconds = max(state.longest_gap_seconds, state.active_gap_seconds)


def _close_energy_window(
    state: EnergyDiagnostics, snapshot: CoordinatorSnapshot, status: str
) -> None:
    """Retain the outcome for the next diagnostic export and start a new window."""
    if state.window_gap_count:
        state.last_estimate = _gap_estimate(state, snapshot, status)
    state.current_estimate = None
    state.window_gap_count = 0
    state.window_gap_seconds = 0.0
    state.restart_recovery_kwh = 0.0


def update_energy_diagnostics(
    snapshot: CoordinatorSnapshot,
    previous: CoordinatorSnapshot | None,
    stored: CoordinatorSnapshot,
    polling_interval: int,
) -> EnergyDiagnostics:
    """Track possible gap recovery alongside the existing energy calculation."""
    old = previous if previous is not None else stored
    state = (
        replace(old.energy_diagnostics)
        if old.energy_diagnostics is not None
        else EnergyDiagnostics()
    )
    now = snapshot.timestamp
    if now is None or now.utcoffset() is None:
        return state
    elapsed = _seconds_since(now, old.timestamp)
    if old.energy_diagnostics is None and elapsed is not None:
        state.reference = _energy_reference(old)
        if state.reference is not None:
            state.last_counter_kwh = state.reference.device_energy_kwh
            state.last_counter_at = state.reference.timestamp

    old_energy = get_numeric_value(old.data, ELECTRICAL_ENERGY.key)
    current_energy = get_numeric_value(snapshot.data, ELECTRICAL_ENERGY.key)
    skipped = (
        integration_amount(
            snapshot.data, previous, ELECTRICAL_ENERGY, now, polling_interval
        )
        is None
    )
    if skipped and elapsed is not None and is_valid_energy_value(old_energy):
        _record_gap(state, elapsed)
    elif not skipped:
        state.active_gap_seconds = 0.0

    # The existing startup correction stays in the entity value. Remove it from
    # the integrated share when comparing the hypothetical gap correction.
    if (
        previous is None
        and is_valid_energy_value(old_energy)
        and is_valid_energy_value(current_energy)
    ):
        state.restart_recovery_kwh += max(0.0, current_energy - old_energy)

    counter = get_numeric_value(snapshot.data, ELECTRICAL_ENERGY.source_key)
    counter_issue = None
    if is_valid_energy_value(counter):
        if state.last_counter_kwh is not None:
            counter_elapsed = _seconds_since(now, parse_datetime(state.last_counter_at))
            delta = counter - state.last_counter_kwh
            if delta < 0:
                counter_issue = "counter_reset"
            elif counter_elapsed is None or delta > (
                MAX_POWER_KW * counter_elapsed / 3600 + COUNTER_STEP_KWH
            ):
                counter_issue = "implausible_counter"
        if counter_issue is None and state.reference is not None:
            reference = state.reference
            reference_elapsed = _seconds_since(now, parse_datetime(reference.timestamp))
            if reference_elapsed is not None and (
                counter - reference.device_energy_kwh
                > MAX_POWER_KW * reference_elapsed / 3600 + reference.uncertainty_kwh
            ):
                counter_issue = "implausible_counter"
        state.last_counter_kwh = counter
        state.last_counter_at = now.isoformat()

    old_counter = get_numeric_value(old.data, ELECTRICAL_ENERGY.source_key)
    clean_step = (
        not skipped
        and elapsed is not None
        and elapsed <= polling_interval * 1.5
        and is_valid_energy_value(old_counter)
        and is_valid_energy_value(counter)
        and counter - old_counter == COUNTER_STEP_KWH
    )
    if counter_issue:
        _close_energy_window(state, snapshot, counter_issue)
        state.reference = _energy_reference(snapshot)
    elif clean_step:
        _close_energy_window(state, snapshot, "closed")
        # The maximum possible consumption between the two polls bounds the
        # uncertainty of the observed step.
        state.reference = _energy_reference(
            snapshot,
            min(COUNTER_STEP_KWH, MAX_POWER_KW * elapsed / 3600),
            "counter_step",
        )
    elif state.reference is None:
        if (reference := _energy_reference(snapshot)) is not None:
            _close_energy_window(state, snapshot, "missing_reference")
            state.reference = reference
    elif state.window_gap_count:
        state.current_estimate = _gap_estimate(state, snapshot, "provisional")

    return state


def restore_energy_diagnostics(data: Any) -> EnergyDiagnostics | None:
    """Restore optional diagnostic state from a saved energy snapshot."""
    if not isinstance(data, dict):
        return None

    def reference(value: Any) -> EnergyReference | None:
        if value is None:
            return None
        result = EnergyReference(**value)
        timestamp = parse_datetime(result.timestamp)
        if (
            timestamp is None
            or timestamp.utcoffset() is None
            or result.source not in ("snapshot", "counter_step")
            or not all(
                is_valid_energy_value(number)
                for number in (
                    result.device_energy_kwh,
                    result.calculated_energy_kwh,
                    result.uncertainty_kwh,
                )
            )
        ):
            raise ValueError("Invalid energy reference")
        return result

    def estimate(value: Any) -> EnergyGapEstimate | None:
        if value is None:
            return None
        result = EnergyGapEstimate(
            **{**value, "reference": reference(value.get("reference"))}
        )
        timestamp = parse_datetime(result.timestamp)
        if (
            timestamp is None
            or timestamp.utcoffset() is None
            or not isinstance(result.status, str)
            or not all(
                is_valid_energy_value(number)
                for number in (
                    result.gap_count,
                    result.gap_seconds,
                    result.restart_recovery_kwh,
                )
            )
            or not all(
                number is None
                or (
                    isinstance(number, (int, float))
                    and not isinstance(number, bool)
                    and is_valid_energy_value(abs(number))
                )
                for number in (
                    result.device_delta_kwh,
                    result.integrated_energy_kwh,
                    result.estimated_correction_kwh,
                    result.remaining_correction_kwh,
                )
            )
        ):
            raise ValueError("Invalid energy gap estimate")
        return result

    values = dict(data)
    try:
        values["reference"] = reference(values.get("reference"))
        for key in ("current_estimate", "last_estimate"):
            values[key] = estimate(values.get(key))
        state = EnergyDiagnostics(**values)
    except (TypeError, ValueError, AttributeError):
        _LOGGER.warning("Ignoring invalid stored energy diagnostics")
        return None

    if not all(
        is_valid_energy_value(value)
        for value in (
            state.gap_count,
            state.gap_seconds,
            state.longest_gap_seconds,
            state.active_gap_seconds,
            state.window_gap_count,
            state.window_gap_seconds,
            state.restart_recovery_kwh,
        )
    ) or (
        state.last_counter_kwh is not None
        and not is_valid_energy_value(state.last_counter_kwh)
    ):
        _LOGGER.warning("Ignoring invalid stored energy diagnostics")
        return None
    last_counter_at = parse_datetime(state.last_counter_at)
    if state.last_counter_kwh is not None and (
        last_counter_at is None or last_counter_at.utcoffset() is None
    ):
        _LOGGER.warning("Ignoring invalid stored energy diagnostics")
        return None
    return state
