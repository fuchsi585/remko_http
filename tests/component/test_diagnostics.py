"""Component tests for on-demand diagnostic register reads."""

from unittest.mock import AsyncMock

import pytest

from custom_components.remko_http.const import CONF_DIAGNOSTIC_IDS
from custom_components.remko_http.coordinator import RemkoCoordinator
from custom_components.remko_http.diagnostics import (
    _async_get_return_diagnostic_ids,
    async_get_config_entry_diagnostics,
)
from homeassistant.core import HomeAssistant
from tests.ha_test_helpers import MockConfigEntry


@pytest.mark.requirement("REQ-DIAG-001", "REQ-DIAG-002", "REQ-DIAG-003", "REQ-DIAG-004")
@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("register_ids", "expected_register_ids"),
    [
        ((5581, 5609, 5487), (5581, 5609, 5487)),
        ([5581, 5609, 5487], [5581, 5609, 5487]),
        ("5581, 5609, 5487", (5581, 5609, 5487)),
        ("5581, 5609, invalid, 5487, ", (5581, 5609, 5487)),
    ],
    ids=["tuple", "stored-list", "legacy-string", "legacy-string-invalid-tokens"],
)
@pytest.mark.parametrize(
    ("response", "expected"),
    [
        (
            {5581: "012C", 5487: "FFF6"},
            {"5581": "012C", "5609": "unavailable", "5487": "FFF6"},
        ),
        (None, {"5581": "unavailable", "5609": "unavailable", "5487": "unavailable"}),
    ],
    ids=["partial_response", "no_response"],
)
async def test_diagnostics_export_configured_ids(
    hass: HomeAssistant,
    coordinator: RemkoCoordinator,
    remko_entry: MockConfigEntry,
    response: dict[int, str] | None,
    expected: dict[str, str],
    register_ids: tuple[int, ...] | list[int] | str,
    expected_register_ids: tuple[int, ...] | list[int],
) -> None:
    """Export raw registers from current and legacy diagnostic options."""
    coordinator.async_read_all_raw_pump_data = AsyncMock(return_value=response)
    hass.config_entries.async_update_entry(
        remko_entry, options={CONF_DIAGNOSTIC_IDS: register_ids}
    )

    result = await async_get_config_entry_diagnostics(hass, remko_entry)

    assert result["return_diagnostic_ids"] == expected
    coordinator.async_read_all_raw_pump_data.assert_awaited_once_with(
        expected_register_ids
    )


@pytest.mark.requirement("REQ-DIAG-003", "REQ-DIAG-007")
@pytest.mark.asyncio
@pytest.mark.parametrize(
    "options",
    [
        {},
        {CONF_DIAGNOSTIC_IDS: ()},
        {CONF_DIAGNOSTIC_IDS: []},
        {CONF_DIAGNOSTIC_IDS: ""},
        {CONF_DIAGNOSTIC_IDS: " , invalid, "},
    ],
    ids=[
        "unset",
        "empty-tuple",
        "empty-stored-list",
        "empty-legacy-string",
        "invalid-legacy-string",
    ],
)
async def test_diagnostics_skip_read_when_no_ids_are_configured(
    hass: HomeAssistant,
    coordinator: RemkoCoordinator,
    remko_entry: MockConfigEntry,
    options: dict[str, tuple[int, ...] | list[int] | str],
) -> None:
    """Skip the device request when no diagnostic IDs are configured."""
    hass.config_entries.async_update_entry(remko_entry, options=options)
    coordinator.async_read_all_raw_pump_data = AsyncMock()

    assert await _async_get_return_diagnostic_ids(coordinator, remko_entry) == {}
    coordinator.async_read_all_raw_pump_data.assert_not_awaited()
