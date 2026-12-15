"""Integrate REMKO heat pumps with Home Assistant over HTTP."""

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from .const import CONF_DIAGNOSTIC_IDS, CONF_SCAN_INTERVAL
from .coordinator import RemkoCoordinator

PLATFORMS: list[Platform] = [
    Platform.BUTTON,
    Platform.CLIMATE,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.SENSOR,
    Platform.WATER_HEATER,
]

type RemkoConfigEntry = ConfigEntry[RemkoCoordinator]


async def async_setup_entry(hass: HomeAssistant, entry: RemkoConfigEntry) -> bool:
    """Set up Remko from a config entry."""

    coordinator = RemkoCoordinator(hass, entry)
    await coordinator.async_setup_client()
    await coordinator.async_load_storage()
    await coordinator.async_config_entry_first_refresh()

    if entry.unique_id is None and (serial_number := coordinator.serial_number):
        hass.config_entries.async_update_entry(entry, unique_id=serial_number)

    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    return True


async def async_unload_entry(hass: HomeAssistant, entry: RemkoConfigEntry) -> bool:
    """Unload a config entry."""
    if not await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        return False

    await entry.runtime_data.async_client_shutdown()

    return True


async def async_migrate_entry(hass: HomeAssistant, entry: RemkoConfigEntry) -> bool:
    """Move legacy settings into config entry options."""
    if entry.version == 1:
        data = dict(entry.data)
        options = dict(entry.options)

        # The previous coordinator used the interval from entry data.
        if CONF_SCAN_INTERVAL in data:
            options[CONF_SCAN_INTERVAL] = data.pop(CONF_SCAN_INTERVAL)
        if CONF_DIAGNOSTIC_IDS in data:
            options.setdefault(CONF_DIAGNOSTIC_IDS, data.pop(CONF_DIAGNOSTIC_IDS))

        hass.config_entries.async_update_entry(
            entry, data=data, options=options, version=2
        )

    return entry.version == 2
