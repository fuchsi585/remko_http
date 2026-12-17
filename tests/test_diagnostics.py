"""Tests for on-demand REMKO diagnostics."""

from unittest.mock import AsyncMock, MagicMock

import pytest

from custom_components.remko_http.const import CONF_DIAGNOSTIC_IDS
from custom_components.remko_http.diagnostics import (
    _async_get_return_diagnostic_ids,
    async_get_config_entry_diagnostics,
)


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
    response: dict[int, str] | None,
    expected: dict[str, str],
    register_ids: tuple[int, ...] | list[int] | str,
    expected_register_ids: tuple[int, ...] | list[int],
) -> None:
    """Export raw values for numeric IDs, including legacy string settings."""
    read_raw_data = AsyncMock(return_value=response)
    energy_diagnostics = {"gap_count": 2, "gap_seconds": 120.0}
    coordinator = MagicMock(
        device_info={},
        energy_diagnostics=energy_diagnostics,
        async_real_all_raw_pump_data=read_raw_data,
    )
    entry = MagicMock(
        options={CONF_DIAGNOSTIC_IDS: register_ids},
        runtime_data=coordinator,
    )
    entry.as_dict.return_value = {"options": entry.options}

    result = await async_get_config_entry_diagnostics(MagicMock(), entry)

    assert result["return_diagnostic_ids"] == expected
    assert result["energy_diagnostics"] == energy_diagnostics
    read_raw_data.assert_awaited_once_with(expected_register_ids)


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
    options: dict[str, tuple[int, ...] | list[int] | str],
) -> None:
    """Skip the device request when the setting yields no IDs."""
    entry = MagicMock(options=options)
    read_raw_data = AsyncMock()
    coordinator = MagicMock(async_real_all_raw_pump_data=read_raw_data)

    assert await _async_get_return_diagnostic_ids(coordinator, entry) == {}
    read_raw_data.assert_not_awaited()


@pytest.mark.asyncio
async def test_energy_diagnostics_are_exported_without_configuring_registers() -> None:
    """Energy diagnostics are exported from the coordinator without a device request."""
    energy_diagnostics = {"gap_count": 1, "gap_seconds": 240.0}
    read_raw_data = AsyncMock()
    coordinator = MagicMock(
        device_info={},
        energy_diagnostics=energy_diagnostics,
        async_real_all_raw_pump_data=read_raw_data,
    )
    entry = MagicMock(options={}, runtime_data=coordinator)
    entry.as_dict.return_value = {}

    result = await async_get_config_entry_diagnostics(MagicMock(), entry)

    assert result["energy_diagnostics"] == energy_diagnostics
    assert result["return_diagnostic_ids"] == {}
    read_raw_data.assert_not_awaited()
