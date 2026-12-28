"""Integration tests for setup and unload in Home Assistant."""

from unittest.mock import AsyncMock, patch

from httpx import RequestError
import pytest

from custom_components.remko_http import async_unload_entry
from custom_components.remko_http.const import DOMAIN
from custom_components.remko_http.coordinator import RemkoCoordinator
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from tests.ha_test_helpers import MockConfigEntry


@pytest.mark.requirement(
    "REQ-LIFE-001",
    "REQ-LIFE-003",
    "REQ-LIFE-008",
    "REQ-LIFE-013",
    "REQ-ENT-001",
    "REQ-NRG-024",
)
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
    """Load all platforms and store a serial number read for the first time."""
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


@pytest.mark.requirement("REQ-LIFE-001", "REQ-LIFE-002", "REQ-COORD-005")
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
    """Defer setup when device metadata or measurements are missing."""
    if metadata_fails:
        remko_http.side_effect = RequestError("Zeitüberschreitung")
    else:
        for register_id in tuple(remko_registers):
            if register_id not in {5198, 5700}:
                del remko_registers[register_id]

    assert not await hass.config_entries.async_setup(remko_entry.entry_id)
    assert remko_entry.state is ConfigEntryState.SETUP_RETRY
    assert not er.async_entries_for_config_entry(entity_registry, remko_entry.entry_id)


@pytest.mark.requirement("REQ-LIFE-004", "REQ-NRG-012", "REQ-NRG-025")
async def test_unload_entry_stops_coordinator(
    hass: HomeAssistant, setup_remko: MockConfigEntry
) -> None:
    """Unload the entry and stop the coordinator storage timer."""
    coordinator = setup_remko.runtime_data
    assert coordinator._unsub_storage is not None

    assert await hass.config_entries.async_unload(setup_remko.entry_id)
    await hass.async_block_till_done()

    assert setup_remko.state is ConfigEntryState.NOT_LOADED
    assert coordinator._unsub_storage is None
    assert coordinator._shutdown_requested


@pytest.mark.requirement("REQ-LIFE-005")
async def test_failed_platform_unload_keeps_coordinator(
    hass: HomeAssistant, setup_remko: MockConfigEntry
) -> None:
    """Keep the coordinator active when a platform fails to unload."""
    coordinator = setup_remko.runtime_data
    with patch.object(
        hass.config_entries, "async_unload_platforms", return_value=False
    ):
        assert not await async_unload_entry(hass, setup_remko)
    assert coordinator._unsub_storage is not None
    assert not coordinator._shutdown_requested
