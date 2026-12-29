"""Tests for calculated electrical energy."""

from copy import deepcopy
from datetime import UTC, datetime, timedelta

import pytest

from custom_components.remko_http.energy import calculate_energy
from custom_components.remko_http.remko_enums import CoordinatorSnapshot, DeviceValue

TIMESTAMP = datetime(2026, 9, 11, 12, 0, tzinfo=UTC)


@pytest.mark.parametrize(
    ("stored_energy", "stored_device", "device_energy", "elapsed", "expected"),
    [
        pytest.param(
            None,
            None,
            12.5,
            0,
            12.5,
            id="first-device-value",
            marks=pytest.mark.requirement("REQ-NRG-002"),
        ),
        pytest.param(
            None,
            None,
            0,
            0,
            0,
            id="first-device-zero",
            marks=pytest.mark.requirement("REQ-NRG-002"),
        ),
        pytest.param(
            None,
            None,
            None,
            0,
            None,
            id="no-initial-value",
            marks=pytest.mark.requirement("REQ-NRG-002"),
        ),
        pytest.param(
            42,
            None,
            None,
            3600,
            42,
            id="stored-without-device",
            marks=pytest.mark.requirement("REQ-NRG-007"),
        ),
        pytest.param(
            0,
            None,
            None,
            3600,
            0,
            id="stored-zero",
            marks=pytest.mark.requirement("REQ-NRG-007"),
        ),
        pytest.param(
            100.3,
            100,
            None,
            3600,
            100.3,
            id="current-device-missing",
            marks=pytest.mark.requirement("REQ-NRG-007"),
        ),
        pytest.param(
            100.3,
            100,
            102,
            3600,
            102.3,
            id="plausible-delta",
            marks=pytest.mark.requirement("REQ-NRG-008"),
        ),
        pytest.param(
            100.3,
            100,
            100,
            3600,
            100.3,
            id="unchanged-device",
            marks=pytest.mark.requirement("REQ-NRG-008"),
        ),
        pytest.param(
            100.3,
            100,
            1,
            3600,
            100.3,
            id="device-reset",
            marks=pytest.mark.requirement("REQ-NRG-008"),
        ),
        pytest.param(
            100.3,
            100,
            111,
            3600,
            111.3,
            id="delta-at-limit",
            marks=pytest.mark.requirement("REQ-NRG-008"),
        ),
        pytest.param(
            100.3,
            100,
            112,
            3600,
            100.3,
            id="delta-over-limit",
            marks=pytest.mark.requirement("REQ-NRG-008"),
        ),
        pytest.param(
            100.3,
            100,
            101,
            0,
            101.3,
            id="one-kwh-tolerance",
            marks=pytest.mark.requirement("REQ-NRG-008"),
        ),
        pytest.param(
            0,
            0,
            2,
            3600,
            2,
            id="recover-from-zero-counter",
            marks=pytest.mark.requirement("REQ-NRG-008"),
        ),
        pytest.param(
            42,
            None,
            12.5,
            3600,
            42,
            id="no-stored-raw-lower-device",
            marks=pytest.mark.requirement("REQ-NRG-007"),
        ),
        pytest.param(
            42,
            None,
            42,
            3600,
            42,
            id="no-stored-raw-equal-device",
            marks=pytest.mark.requirement("REQ-NRG-007"),
        ),
        pytest.param(
            42,
            None,
            50,
            81,
            42,
            id="no-stored-raw-higher-device",
            marks=pytest.mark.requirement("REQ-NRG-007"),
        ),
        pytest.param(
            42,
            None,
            10000,
            3600,
            42,
            id="no-stored-raw-large-increase",
            marks=pytest.mark.requirement("REQ-NRG-007"),
        ),
        pytest.param(
            0,
            None,
            100,
            3600,
            0,
            id="no-stored-raw-zero-energy",
            marks=pytest.mark.requirement("REQ-NRG-007"),
        ),
    ],
)
def test_calculate_energy_initializes(
    stored_energy: float | None,
    stored_device: float | None,
    device_energy: float | None,
    elapsed: int,
    expected: float | None,
) -> None:
    """Determine initial energy from current and stored device counters."""
    # Gespeicherten Rechenwert und Gerätezähler zum früheren Zeitpunkt nachbilden.
    stored = CoordinatorSnapshot(
        {
            "energy_electrical": DeviceValue("energy_electrical", stored_energy),
            "energy_electrical_raw": DeviceValue(
                "energy_electrical_raw", stored_device
            ),
        },
        TIMESTAMP - timedelta(seconds=elapsed),
    )
    data = {
        "energy_electrical_raw": DeviceValue(
            "energy_electrical_raw", device_energy, "0000000C"
        ),
        "power": DeviceValue("power", 3600),
    }

    # Der fehlende vorherige Snapshot erzwingt die Initialisierung.
    # Die Plausibilitätsgrenze ergibt sich aus 10 kW über die verstrichene Zeit
    # und 1 kWh Toleranz. Ohne beide Gerätezähler bleibt der gespeicherte Wert.
    result = calculate_energy(data, None, stored, TIMESTAMP, 20)

    # Ohne Startwert fehlt die berechnete Energie. Null ist ein gültiger Wert.
    if expected is None:
        assert "energy_electrical" not in result
    else:
        energy = result["energy_electrical"]
        assert energy.key == "energy_electrical"
        assert energy.phys_value == pytest.approx(expected)
        assert energy.raw_value is None


@pytest.mark.requirement("REQ-NRG-009")
@pytest.mark.parametrize(
    "stored_at",
    [
        pytest.param(None, id="missing"),
        pytest.param(TIMESTAMP.replace(tzinfo=None), id="without-timezone"),
        pytest.param(TIMESTAMP + timedelta(hours=1), id="future"),
    ],
)
def test_calculate_energy_keeps_stored_value_with_invalid_timestamp(
    stored_at: datetime | None,
) -> None:
    """Preserve stored energy without correction when the elapsed time is unknown."""
    # Der Zeitpunkt fehlt, enthält keine Zeitzone oder liegt in der Zukunft.
    # Obwohl beide Gerätezähler vorliegen, lässt sich die Differenz nicht bewerten.
    stored = CoordinatorSnapshot(
        {
            "energy_electrical": DeviceValue("energy_electrical", 100.3),
            "energy_electrical_raw": DeviceValue("energy_electrical_raw", 100),
        },
        stored_at,
    )

    result = calculate_energy(
        {"energy_electrical_raw": DeviceValue("energy_electrical_raw", 104)},
        None,
        stored,
        TIMESTAMP,
        20,
    )

    # Trotz gestiegenem Gerätezähler müssen die gespeicherten 100,3 kWh bleiben.
    assert result["energy_electrical"].phys_value == pytest.approx(100.3)


@pytest.mark.parametrize(
    ("last_power", "current_power", "elapsed", "polling_interval", "expected"),
    [
        pytest.param(
            100,
            10000,
            20,
            20,
            10.028055556,
            id="trapezoid",
            marks=pytest.mark.requirement("REQ-NRG-001", "REQ-NRG-003"),
        ),
        pytest.param(
            3600,
            3600,
            20,
            20,
            10.02,
            id="constant-power",
            marks=pytest.mark.requirement("REQ-NRG-001", "REQ-NRG-003"),
        ),
        pytest.param(
            0,
            3600,
            20,
            20,
            10.01,
            id="previous-power-zero",
            marks=pytest.mark.requirement("REQ-NRG-001", "REQ-NRG-003", "REQ-NRG-004"),
        ),
        pytest.param(
            3600,
            0,
            20,
            20,
            10.01,
            id="current-power-zero",
            marks=pytest.mark.requirement("REQ-NRG-001", "REQ-NRG-003", "REQ-NRG-004"),
        ),
        pytest.param(
            0,
            0,
            20,
            20,
            10.0,
            id="both-powers-zero",
            marks=pytest.mark.requirement("REQ-NRG-001", "REQ-NRG-003", "REQ-NRG-004"),
        ),
        pytest.param(
            3600,
            3600,
            80,
            20,
            10.08,
            id="at-time-limit",
            marks=pytest.mark.requirement("REQ-NRG-001", "REQ-NRG-003", "REQ-NRG-006"),
        ),
        pytest.param(
            3600,
            3600,
            81,
            20,
            10.0,
            id="over-time-limit",
            marks=pytest.mark.requirement("REQ-NRG-006"),
        ),
        pytest.param(
            3600,
            3600,
            40,
            10,
            10.04,
            id="short-polling-limit",
            marks=pytest.mark.requirement("REQ-NRG-001", "REQ-NRG-003", "REQ-NRG-006"),
        ),
        pytest.param(
            3600,
            3600,
            41,
            10,
            10.0,
            id="short-polling-gap",
            marks=pytest.mark.requirement("REQ-NRG-006"),
        ),
        pytest.param(
            100,
            200,
            -20,
            20,
            10.0,
            id="negative-time",
            marks=pytest.mark.requirement("REQ-NRG-005"),
        ),
        pytest.param(
            100,
            200,
            0,
            20,
            10.0,
            id="zero-time",
            marks=pytest.mark.requirement("REQ-NRG-005"),
        ),
        pytest.param(
            100,
            200,
            None,
            20,
            10.0,
            id="missing-timestamp",
            marks=pytest.mark.requirement("REQ-NRG-005"),
        ),
        pytest.param(
            None,
            200,
            20,
            20,
            10.0,
            id="null-previous-power",
            marks=pytest.mark.requirement("REQ-NRG-004"),
        ),
        pytest.param(
            100,
            None,
            20,
            20,
            10.0,
            id="null-current-power",
            marks=pytest.mark.requirement("REQ-NRG-004"),
        ),
    ],
)
def test_calculate_energy_integrates_power(
    last_power: int | None,
    current_power: int | None,
    elapsed: int | None,
    polling_interval: int,
    expected: float,
) -> None:
    """Integrate consecutive measurements within the valid time interval."""
    # Ausgangswert sind 10 kWh und die Leistung des vorherigen Abrufs.
    previous = CoordinatorSnapshot(
        {
            "energy_electrical": DeviceValue("energy_electrical", 10.0),
            "power": DeviceValue("power", last_power),
        },
        TIMESTAMP - timedelta(seconds=elapsed) if elapsed is not None else None,
    )
    data = {"power": DeviceValue("power", current_power)}

    # Bei gültigen Messungen ergibt die Trapezregel den erwarteten Zuwachs.
    # Die Zeitgrenze beträgt das Vierfache des jeweiligen Abfrageintervalls.
    result = calculate_energy(
        data, previous, CoordinatorSnapshot({}, None), TIMESTAMP, polling_interval
    )

    # Fehlende Leistung oder ungültige Zeitabstände lassen die 10 kWh unverändert.
    assert result["energy_electrical"].phys_value == pytest.approx(expected)


@pytest.mark.requirement("REQ-NRG-006")
@pytest.mark.parametrize(
    "raw_after_gap",
    [
        pytest.param(1.0, id="reset"),
        pytest.param(102.0, id="plausible-increase"),
        pytest.param(10000.0, id="implausible-increase"),
    ],
)
def test_calculate_energy_ignores_device_delta_after_long_gap(
    raw_after_gap: float,
) -> None:
    """Preserve calculated energy across longer measurement gaps."""
    # Im laufenden Betrieb stehen bereits 100,3 kWh berechnete Energie fest.
    previous = CoordinatorSnapshot(
        {
            "energy_electrical": DeviceValue("energy_electrical", 100.3),
            "energy_electrical_raw": DeviceValue("energy_electrical_raw", 100.0),
            "power": DeviceValue("power", 2000),
        },
        TIMESTAMP,
    )
    data = {
        "energy_electrical_raw": DeviceValue("energy_electrical_raw", raw_after_gap),
        "power": DeviceValue("power", 2000),
    }

    # Eine einstündige Abruflücke überschreitet die Integrationsgrenze von 80 s.
    result = calculate_energy(
        data,
        previous,
        CoordinatorSnapshot({}, None),
        TIMESTAMP + timedelta(hours=1),
        20,
    )

    # Auch ein plausibler Anstieg des Gerätezählers wird hier nicht nachgetragen.
    assert result["energy_electrical"].phys_value == pytest.approx(100.3)


@pytest.mark.requirement("REQ-NRG-002")
@pytest.mark.parametrize("device_is_null", [False, True], ids=["missing", "null"])
def test_calculate_energy_initializes_when_device_energy_arrives(
    device_is_null: bool,
) -> None:
    """Initialize energy when the first valid device counter arrives."""
    # Beim Start fehlt der Gerätezähler vollständig oder meldet None.
    stored = CoordinatorSnapshot({}, None)
    data = {"power": DeviceValue("power", 3600)}
    if device_is_null:
        data["energy_electrical_raw"] = DeviceValue("energy_electrical_raw", None)

    result = calculate_energy(data, None, stored, TIMESTAMP, 20)
    assert "energy_electrical" not in result
    previous = CoordinatorSnapshot(result, TIMESTAMP)

    # Erst der zweite Abruf liefert den Startwert, zunächst ohne Integration.
    # Ab dem dritten Abruf kommen alle 20 s bei 3600 W jeweils 0,02 kWh hinzu.
    data["energy_electrical_raw"] = DeviceValue("energy_electrical_raw", 100.0)
    for seconds, expected in ((20, 100.0), (40, 100.02), (60, 100.04)):
        now = TIMESTAMP + timedelta(seconds=seconds)
        result = calculate_energy(data, previous, stored, now, 20)
        assert result["energy_electrical"].phys_value == pytest.approx(expected)
        previous = CoordinatorSnapshot(result, now)

    # Die Berechnung läuft allein mit den vorherigen Snapshots weiter.
    assert stored.data == {}


@pytest.mark.requirement("REQ-NRG-004")
@pytest.mark.parametrize("power_is_null", [False, True], ids=["missing", "null"])
def test_calculate_energy_preserves_energy_through_power_gap(
    power_is_null: bool,
) -> None:
    """Preserve energy when power is missing and integrate only valid sample pairs."""
    # Der reguläre Abruf enthält 3600 W, der unvollständige keine gültige Leistung.
    stored = CoordinatorSnapshot({}, None)
    previous = None
    complete = {
        "energy_electrical_raw": DeviceValue("energy_electrical_raw", 100.0),
        "power": DeviceValue("power", 3600),
    }
    incomplete = {"energy_electrical_raw": DeviceValue("energy_electrical_raw", 100.0)}
    if power_is_null:
        incomplete["power"] = DeviceValue("power", None)

    # Bei 40 s fällt die Leistung aus. Bei 60 s fehlt noch die vorherige Leistung.
    # Bei 80 s sind wieder zwei gültige Messungen vorhanden (weitere 0,02 kWh).
    for seconds, data, expected in (
        (0, complete, 100.0),
        (20, complete, 100.02),
        (40, incomplete, 100.02),
        (60, complete, 100.02),
        (80, complete, 100.04),
    ):
        now = TIMESTAMP + timedelta(seconds=seconds)
        result = calculate_energy(data, previous, stored, now, 20)
        assert result["energy_electrical"].phys_value == pytest.approx(expected)
        previous = CoordinatorSnapshot(result, now)


@pytest.mark.requirement("REQ-NRG-007")
@pytest.mark.parametrize("device_is_null", [False, True], ids=["missing", "null"])
def test_calculate_energy_restores_without_device_counter(
    device_is_null: bool,
) -> None:
    """Use stored energy when the current device counter is missing."""
    # Nach dem Neustart sind 42 kWh gespeichert, der Gerätezähler fehlt weiterhin.
    stored = CoordinatorSnapshot(
        {"energy_electrical": DeviceValue("energy_electrical", 42.0)},
        TIMESTAMP - timedelta(hours=1),
    )
    previous = None
    data = {"power": DeviceValue("power", 3600)}
    if device_is_null:
        data["energy_electrical_raw"] = DeviceValue("energy_electrical_raw", None)

    # Der erste Abruf übernimmt den gespeicherten Wert, der zweite addiert 0,02 kWh.
    for seconds, expected in ((0, 42.0), (20, 42.02)):
        now = TIMESTAMP + timedelta(seconds=seconds)
        result = calculate_energy(data, previous, stored, now, 20)
        assert result["energy_electrical"].phys_value == pytest.approx(expected)
        previous = CoordinatorSnapshot(result, now)


@pytest.mark.requirement("REQ-NRG-010")
@pytest.mark.parametrize(
    ("source", "expected"),
    [("device", 100.0), ("storage", 42.0), ("snapshot", 50.02)],
    ids=["device", "storage", "snapshot"],
)
def test_calculate_energy_does_not_mutate_inputs(source: str, expected: float) -> None:
    """Preserve input data and return independent measurement values."""
    # Die Energie stammt je nach Testfall vom Gerät, aus der Datei oder dem RAM.
    data = {
        "energy_electrical_raw": DeviceValue(
            "energy_electrical_raw", 100.0, "00000064"
        ),
        "power": DeviceValue("power", 3600, "0024"),
    }
    stored = CoordinatorSnapshot({}, None)
    previous = None
    if source in ("storage", "snapshot"):
        stored = CoordinatorSnapshot(
            {"energy_electrical": DeviceValue("energy_electrical", 42.0)}, TIMESTAMP
        )
    if source == "snapshot":
        previous = CoordinatorSnapshot(
            {
                "energy_electrical": DeviceValue("energy_electrical", 50.0),
                "power": DeviceValue("power", 3600),
            },
            TIMESTAMP - timedelta(seconds=20),
        )

    # Sicherung aller Eingaben vor der Berechnung für den späteren Vergleich.
    original_data = deepcopy(data)
    original_stored = deepcopy(stored)
    original_previous = deepcopy(previous)

    result = calculate_energy(data, previous, stored, TIMESTAMP, 20)

    assert result["energy_electrical"].phys_value == pytest.approx(expected)
    assert data == original_data
    assert stored == original_stored
    assert previous == original_previous

    # Auch nachträgliche Änderungen am Ergebnis dürfen die Eingaben nicht verändern.
    result["energy_electrical"].phys_value = -1
    result["power"].phys_value = -1
    result["energy_electrical_raw"].phys_value = -1
    assert data == original_data
    assert stored == original_stored
    assert previous == original_previous
