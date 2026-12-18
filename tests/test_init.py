"""Tests für Einrichtung, Entladen und Migration in Home Assistant."""

from unittest.mock import AsyncMock, patch

from httpx import RequestError
import pytest
from pytest_homeassistant.common import MockConfigEntry

from custom_components.remko_http import async_migrate_entry, async_unload_entry
from custom_components.remko_http.const import DOMAIN
from custom_components.remko_http.coordinator import RemkoCoordinator, get_scan_interval
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er


@pytest.mark.parametrize(
    ("saved_id", "device_serial", "expected_id"),
    [
        (None, "serial-123", "serial-123"),
        ("serial-123", "serial-123", "serial-123"),
        (None, None, None),
    ],
    ids=["Seriennummer lernen", "bekannte Seriennummer", "ohne Seriennummer"],
)
@pytest.mark.usefixtures("remko_http")
async def test_setup_entry(
    hass: HomeAssistant,
    entity_registry: er.EntityRegistry,
    remko_registers: dict[int, str],
    saved_id: str | None,
    device_serial: str | None,
    expected_id: str | None,
) -> None:
    """Lade alle Plattformen und übernehme eine erstmalig gelesene Seriennummer."""
    if device_serial is None:
        remko_registers.pop(5700)
    else:
        remko_registers[5700] = device_serial
    entry = MockConfigEntry(
        domain=DOMAIN, version=2, data={"host": "192.0.2.1"}, unique_id=saved_id
    )
    entry.add_to_hass(hass)

    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert entry.state is ConfigEntryState.LOADED
    assert entry.unique_id == expected_id
    coordinator = entry.runtime_data
    assert isinstance(coordinator, RemkoCoordinator)
    assert coordinator.serial_number == device_serial
    assert coordinator.data["water_temp"].phys_value == 25.0
    assert {
        item.domain
        for item in er.async_entries_for_config_entry(entity_registry, entry.entry_id)
    } == {"button", "climate", "number", "select", "sensor", "water_heater"}
    entity_id = entity_registry.async_get_entity_id(
        "sensor", DOMAIN, f"{entry.entry_id}_water_temp"
    )
    assert entity_id is not None
    assert float(hass.states.get(entity_id).state) == 25.0


@pytest.mark.parametrize(
    "metadata_fails",
    [True, False],
    ids=["Gerät unerreichbar", "erste Abfrage fehlgeschlagen"],
)
async def test_setup_entry_retries_when_device_is_unavailable(
    hass: HomeAssistant,
    remko_entry: MockConfigEntry,
    remko_http: AsyncMock,
    remko_registers: dict[int, str],
    entity_registry: er.EntityRegistry,
    metadata_fails: bool,
) -> None:
    """Verschiebe die Einrichtung bei fehlenden Metadaten oder Messwerten."""
    if metadata_fails:
        remko_http.side_effect = RequestError("Zeitüberschreitung")
    else:
        for register_id in tuple(remko_registers):
            if register_id not in {5198, 5700}:
                del remko_registers[register_id]

    assert not await hass.config_entries.async_setup(remko_entry.entry_id)
    assert remko_entry.state is ConfigEntryState.SETUP_RETRY
    assert not er.async_entries_for_config_entry(entity_registry, remko_entry.entry_id)


async def test_unload_entry_stops_coordinator(
    hass: HomeAssistant, setup_remko: MockConfigEntry
) -> None:
    """Entlade den Eintrag und beende den Storage-Timer des Coordinators."""
    coordinator = setup_remko.runtime_data
    assert coordinator._unsub_storage is not None

    assert await hass.config_entries.async_unload(setup_remko.entry_id)
    await hass.async_block_till_done()

    assert setup_remko.state is ConfigEntryState.NOT_LOADED
    assert coordinator._unsub_storage is None
    assert coordinator._shutdown_requested


async def test_failed_platform_unload_keeps_coordinator(
    hass: HomeAssistant, setup_remko: MockConfigEntry
) -> None:
    """Lasse den Coordinator aktiv, wenn eine Plattform nicht entladen werden kann."""
    coordinator = setup_remko.runtime_data
    with patch.object(
        hass.config_entries, "async_unload_platforms", return_value=False
    ):
        assert not await async_unload_entry(hass, setup_remko)
    assert coordinator._unsub_storage is not None
    assert not coordinator._shutdown_requested


@pytest.mark.parametrize(
    ("legacy_settings", "options", "expected_options", "interval"),
    [
        (
            {"scan_interval": 45, "diagnostic_ids": "5581"},
            {},
            {"scan_interval": 45, "diagnostic_ids": "5581"},
            45,
        ),
        (
            {"scan_interval": 45, "diagnostic_ids": "5581"},
            {"scan_interval": 30, "diagnostic_ids": "", "custom": "keep"},
            {"scan_interval": 45, "diagnostic_ids": "", "custom": "keep"},
            45,
        ),
        ({}, {"scan_interval": 30}, {"scan_interval": 30}, 30),
        ({}, {}, {}, 20),
    ],
    ids=["Altwerte", "aktives Intervall", "nur Optionen", "Standardintervall"],
)
async def test_migration_preserves_polling_and_diagnostics(
    hass: HomeAssistant,
    legacy_settings: dict[str, str | int],
    options: dict[str, str | int],
    expected_options: dict[str, str | int],
    interval: int,
) -> None:
    """Verschiebe Altwerte einmalig in die Optionen und erhalte die Abfragezeit."""
    device_data = {"host": "192.0.2.1", "custom": "keep"}
    entry = MockConfigEntry(
        domain=DOMAIN,
        version=1,
        data={**device_data, **legacy_settings},
        options=options,
    )
    entry.add_to_hass(hass)

    assert await async_migrate_entry(hass, entry)
    assert await async_migrate_entry(hass, entry)
    assert entry.version == 2
    assert entry.data == device_data
    assert entry.options == expected_options
    assert get_scan_interval(entry) == interval


async def test_migration_rejects_newer_entries(hass: HomeAssistant) -> None:
    """Lehne einen Konfigurationseintrag aus einer neueren Version ab."""
    entry = MockConfigEntry(domain=DOMAIN, version=3)
    entry.add_to_hass(hass)
    assert not await async_migrate_entry(hass, entry)
    assert entry.version == 3
