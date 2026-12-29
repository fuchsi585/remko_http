"""Component tests for configuration entry migration."""

import pytest

from custom_components.remko_http import async_migrate_entry
from custom_components.remko_http.const import DOMAIN
from custom_components.remko_http.coordinator import get_scan_interval
from homeassistant.core import HomeAssistant
from tests.ha_test_helpers import MockConfigEntry


@pytest.mark.requirement(
    "REQ-LIFE-006", "REQ-LIFE-009", "REQ-LIFE-010", "REQ-LIFE-011", "REQ-LIFE-012"
)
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
    """Move legacy values into options once and preserve the polling interval."""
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


@pytest.mark.requirement("REQ-LIFE-007")
async def test_migration_rejects_newer_entries(hass: HomeAssistant) -> None:
    """Reject a configuration entry from a newer version."""
    entry = MockConfigEntry(domain=DOMAIN, version=3)
    entry.add_to_hass(hass)
    assert not await async_migrate_entry(hass, entry)
    assert entry.version == 3
