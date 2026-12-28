"""Integration tests for redacted diagnostics of a loaded entry."""

import pytest

from custom_components.remko_http.const import CONF_DIAGNOSTIC_IDS
from custom_components.remko_http.diagnostics import async_get_config_entry_diagnostics
from homeassistant.components.diagnostics import REDACTED
from homeassistant.core import HomeAssistant
from tests.ha_test_helpers import MockConfigEntry


@pytest.mark.requirement("REQ-DIAG-001", "REQ-DIAG-004", "REQ-DIAG-005")
async def test_diagnostics_redacts_device_identifiers(
    hass: HomeAssistant, setup_remko: MockConfigEntry
) -> None:
    """Check redaction even when the serial number register is requested separately."""
    hass.config_entries.async_update_entry(
        setup_remko, options={CONF_DIAGNOSTIC_IDS: (5700, 5039), "scan_interval": 20}
    )
    result = await async_get_config_entry_diagnostics(hass, setup_remko)

    assert result["entry"]["data"]["host"] == REDACTED
    assert result["entry"]["unique_id"] == REDACTED
    assert result["serial_number"] == REDACTED
    assert result["return_diagnostic_ids"] == {"5700": REDACTED, "5039": "00FA"}
