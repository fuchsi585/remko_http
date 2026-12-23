"""Diagnostics support for Remko HTTP."""

from dataclasses import asdict
from typing import Any

from httpx import HTTPError, InvalidURL  # noqa: TID251

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .api import RemkoResponseError
from .const import CONF_DIAGNOSTIC_IDS, CONF_HOST, DOMAIN
from .coordinator import RemkoCoordinator
from .remko_enums import CoordinatorSnapshot
from .utils import parse_diagnostic_ids

TO_REDACT = (CONF_HOST, "title", "unique_id", "serial_number", "5700")


async def _async_get_return_diagnostic_ids(
    coordinator: RemkoCoordinator, entry: ConfigEntry
) -> dict[str, Any]:
    result = {}

    register_ids = entry.options.get(CONF_DIAGNOSTIC_IDS, ())

    if isinstance(register_ids, str):
        register_ids = parse_diagnostic_ids(register_ids)

    if not register_ids:
        return result

    try:
        response = await coordinator.async_read_all_raw_pump_data(register_ids)
    except (HTTPError, InvalidURL, RemkoResponseError):
        response = None

    for register_id in register_ids:
        raw_value = (response or {}).get(register_id)
        if str(register_id) not in result:
            result[str(register_id)] = (
                raw_value if raw_value is not None else "unavailable"
            )

    return result


async def async_get_config_entry_diagnostics(
    _hass: HomeAssistant, entry: ConfigEntry
) -> dict[str, Any]:
    """Return diagnostics for a config entry."""
    coordinator: RemkoCoordinator = entry.runtime_data
    snapshot: CoordinatorSnapshot = coordinator.last_snapshot

    snapshot_data = asdict(snapshot) if snapshot is not None else None
    if snapshot_data is not None:
        for value in snapshot_data["data"].values():
            value.pop("active_messages", None)
            value.pop("inactive_messages", None)

    return async_redact_data(
        {
            "entry": entry.as_dict(),
            "domain": DOMAIN,
            **coordinator.device_info,
            "return_diagnostic_ids": (
                await _async_get_return_diagnostic_ids(coordinator, entry)
            ),
            "last_snapshot": snapshot_data,
            "last_update_success": coordinator.last_update_success,
        },
        TO_REDACT,
    )
