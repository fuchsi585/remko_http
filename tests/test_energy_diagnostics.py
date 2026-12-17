"""Tests for the diagnostic estimation of missing electrical energy."""

from datetime import UTC, datetime, timedelta

import pytest

from custom_components.remko_http.energy import calculate_energy
from custom_components.remko_http.energy_diagnostics import (
    restore_energy_diagnostics,
    update_energy_diagnostics,
)
from custom_components.remko_http.remko_enums import CoordinatorSnapshot, DeviceValue

TIMESTAMP = datetime(2026, 9, 11, 12, 0, tzinfo=UTC)


def _diagnostic_poll(
    seconds: int,
    counter: float | None,
    previous: CoordinatorSnapshot | None,
    *,
    power: float | None = 3600,
    stored: CoordinatorSnapshot | None = None,
) -> CoordinatorSnapshot:
    """Run the published calculation and the separate diagnostic calculation."""
    if stored is None:
        stored = CoordinatorSnapshot({}, None)
    now = TIMESTAMP + timedelta(seconds=seconds)
    data = {
        "energy_electrical_raw": DeviceValue("energy_electrical_raw", counter),
        "power": DeviceValue("power", power),
    }
    result = calculate_energy(data, previous, stored, now, 20)
    snapshot = CoordinatorSnapshot(result, now)
    snapshot.energy_diagnostics = update_energy_diagnostics(
        snapshot, previous, stored, 20
    )
    return snapshot


def test_energy_diagnostics_estimates_multiple_gaps_once() -> None:
    """A normal counter step closes the window without changing the energy sensor."""
    first = _diagnostic_poll(0, 100, None)
    reference = _diagnostic_poll(20, 101, first)
    normal = _diagnostic_poll(40, 101, reference)
    gap = _diagnostic_poll(640, 102, normal)

    state = gap.energy_diagnostics
    assert state.reference.source == "counter_step"
    assert state.reference.uncertainty_kwh == pytest.approx(10 * 20 / 3600)
    assert state.gap_count == 1
    assert state.current_estimate.status == "provisional"
    assert state.current_estimate.estimated_correction_kwh == pytest.approx(
        1 - 0.02 - 10 * 20 / 3600
    )
    assert gap.data["energy_electrical"].phys_value == pytest.approx(100.04)

    normal = _diagnostic_poll(660, 102, gap)
    second_gap = _diagnostic_poll(1000, 102, normal)
    closed = _diagnostic_poll(1020, 103, second_gap)
    state = closed.energy_diagnostics
    assert state.gap_count == 2
    assert state.gap_seconds == 940
    assert state.longest_gap_seconds == 600
    assert state.current_estimate is None
    assert state.last_estimate.status == "closed"
    assert state.last_estimate.gap_count == 2
    assert state.last_estimate.device_delta_kwh == 2
    assert state.last_estimate.integrated_energy_kwh == pytest.approx(0.06)
    assert state.last_estimate.estimated_correction_kwh == pytest.approx(
        2 - 0.06 - 10 * 20 / 3600
    )
    assert closed.data["energy_electrical"].phys_value == pytest.approx(100.08)

    next_poll = _diagnostic_poll(1040, 103, closed)
    assert next_poll.energy_diagnostics.last_estimate == state.last_estimate
    assert next_poll.energy_diagnostics.current_estimate is None
    assert next_poll.data["energy_electrical"].phys_value == pytest.approx(100.10)


def test_energy_diagnostics_distinguishes_existing_restart_recovery() -> None:
    """The legacy startup recovery is excluded from the integrated power share."""
    first = _diagnostic_poll(0, 100, None)
    reference = _diagnostic_poll(20, 101, first)
    normal = _diagnostic_poll(40, 101, reference)

    restarted = _diagnostic_poll(640, 102, None, stored=normal)
    estimate = restarted.energy_diagnostics.current_estimate
    assert estimate.restart_recovery_kwh == pytest.approx(1.0)
    assert estimate.integrated_energy_kwh == pytest.approx(0.02)
    assert estimate.estimated_correction_kwh == pytest.approx(1 - 0.02 - 10 * 20 / 3600)
    assert estimate.remaining_correction_kwh == 0
    assert restarted.data["energy_electrical"].phys_value == pytest.approx(101.04)

    restarted_again = _diagnostic_poll(1240, 103, None, stored=restarted)
    estimate = restarted_again.energy_diagnostics.current_estimate
    assert estimate.device_delta_kwh == 2
    assert estimate.integrated_energy_kwh == pytest.approx(0.02)
    assert estimate.restart_recovery_kwh == pytest.approx(2.0)
    assert estimate.remaining_correction_kwh == 0
    assert restarted_again.data["energy_electrical"].phys_value == pytest.approx(102.04)


def test_energy_diagnostics_uses_coarse_reference_for_legacy_storage() -> None:
    """An existing energy file can be used without a saved counter-step reference."""
    stored = CoordinatorSnapshot(
        {
            "energy_electrical_raw": DeviceValue("energy_electrical_raw", 100),
            "energy_electrical": DeviceValue("energy_electrical", 100.3),
        },
        TIMESTAMP,
    )
    snapshot = _diagnostic_poll(3600, 102, None, stored=stored)

    estimate = snapshot.energy_diagnostics.current_estimate
    assert estimate.reference.uncertainty_kwh == 1
    assert estimate.reference.source == "snapshot"
    assert estimate.estimated_correction_kwh == pytest.approx(1.0)
    assert estimate.restart_recovery_kwh == pytest.approx(2.0)
    assert snapshot.data["energy_electrical"].phys_value == pytest.approx(102.3)


def test_energy_diagnostics_preserves_reference_through_missing_readings() -> None:
    """Partial responses leave the reference intact and form one continuous gap."""
    first = _diagnostic_poll(0, 100, None)
    reference = _diagnostic_poll(20, 101, first)
    missing = _diagnostic_poll(40, None, reference, power=None)
    assert missing.energy_diagnostics.current_estimate.status == "waiting_for_counter"
    assert (
        missing.energy_diagnostics.reference == reference.energy_diagnostics.reference
    )

    still_missing = _diagnostic_poll(60, 101, missing, power=None)
    recovered = _diagnostic_poll(80, 101, still_missing)
    state = recovered.energy_diagnostics
    assert state.gap_count == 1
    assert state.gap_seconds == 60
    assert state.longest_gap_seconds == 60
    assert state.current_estimate.estimated_correction_kwh == 0
    assert recovered.data["energy_electrical"].phys_value == pytest.approx(100.02)


@pytest.mark.parametrize(
    ("last_power", "power", "seconds", "expected_energy", "gap_seconds"),
    [
        pytest.param(3600, 3600, 80, 100.08, 0, id="at-time-limit"),
        pytest.param(3600, 3600, 81, 100.0, 81, id="over-time-limit"),
        pytest.param(0, 0, 20, 100.0, 0, id="zero-power-valid"),
        pytest.param(3600, None, 20, 100.0, 20, id="missing-power"),
        pytest.param(-100, 100, 20, 100.0, 20, id="negative-power"),
        pytest.param(3600, float("nan"), 20, 100.0, 20, id="invalid-power"),
        pytest.param(3600, 10**400, 20, 100.0, 20, id="overflowing-power"),
    ],
)
def test_energy_diagnostics_uses_same_integration_decision(
    last_power: float | None,
    power: float | None,
    seconds: int,
    expected_energy: float,
    gap_seconds: float,
) -> None:
    """The diagnosis counts exactly the intervals rejected by the energy calculation."""
    first = _diagnostic_poll(0, 100, None, power=last_power)
    snapshot = _diagnostic_poll(seconds, 100, first, power=power)

    assert snapshot.data["energy_electrical"].phys_value == pytest.approx(
        expected_energy
    )
    assert snapshot.energy_diagnostics.gap_seconds == gap_seconds


def test_invalid_time_does_not_close_active_gap() -> None:
    """A repeated timestamp cannot turn a skipped interval into a valid reading."""
    first = _diagnostic_poll(0, 100, None)
    gap = _diagnostic_poll(100, 100, first)
    duplicate = _diagnostic_poll(100, None, gap)
    missing = _diagnostic_poll(120, 100, duplicate, power=None)

    assert missing.data["energy_electrical"].phys_value == 100
    assert missing.energy_diagnostics.gap_count == 1
    assert missing.energy_diagnostics.longest_gap_seconds == 120


@pytest.mark.parametrize(
    ("counter", "status"),
    [(1, "counter_reset"), (1000, "implausible_counter")],
    ids=["counter-reset", "implausible-increase"],
)
def test_energy_diagnostics_discards_invalid_counter_window(
    counter: float, status: str
) -> None:
    """A counter reset or implausible delta cannot be used for a correction."""
    first = _diagnostic_poll(0, 100, None)
    reference = _diagnostic_poll(20, 101, first)
    gap = _diagnostic_poll(640, counter, reference)
    state = gap.energy_diagnostics
    assert state.current_estimate is None
    assert state.last_estimate.status == status
    assert state.last_estimate.estimated_correction_kwh is None
    assert state.reference.device_energy_kwh == counter
    assert state.reference.uncertainty_kwh == 1


def test_energy_diagnostics_rejects_correction_larger_than_gap_capacity() -> None:
    """A plausible total counter increase may still exceed the gap's capacity."""
    first = _diagnostic_poll(0, 100, None, power=0)
    reference = _diagnostic_poll(20, 101, first, power=0)
    previous = reference
    for seconds in range(40, 1820, 20):
        previous = _diagnostic_poll(seconds, 101, previous, power=0)

    gap = _diagnostic_poll(1900, 102, previous, power=0)
    estimate = gap.energy_diagnostics.current_estimate
    assert estimate.status == "implausible_correction"
    assert estimate.estimated_correction_kwh == pytest.approx(1 - 10 * 20 / 3600)
    assert estimate.remaining_correction_kwh is None
    assert gap.data["energy_electrical"].phys_value == pytest.approx(100)


@pytest.mark.parametrize(
    "invalid_data",
    [
        {"reference": {"timestamp": "invalid"}},
        {"gap_seconds": "invalid"},
        {"gap_seconds": 10**400},
        {"last_counter_kwh": "invalid"},
        {"last_counter_kwh": 100, "last_counter_at": "invalid"},
        {
            "last_estimate": {
                "timestamp": TIMESTAMP.isoformat(),
                "status": "closed",
                "reference": None,
                "gap_count": 1,
                "gap_seconds": 80,
                "restart_recovery_kwh": 0,
                "estimated_correction_kwh": 10**400,
            }
        },
    ],
    ids=[
        "invalid-reference",
        "invalid-gap-duration",
        "overflowing-gap-duration",
        "invalid-counter",
        "invalid-counter-timestamp",
        "overflowing-estimate",
    ],
)
def test_invalid_stored_energy_diagnostics_are_ignored(
    invalid_data: dict[str, object],
) -> None:
    """Optional diagnostic metadata cannot prevent restoring the existing energy."""
    assert restore_energy_diagnostics(invalid_data) is None
