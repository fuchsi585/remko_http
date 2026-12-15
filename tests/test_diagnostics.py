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
    response: dict[int, str] | None, expected: dict[str, str]
) -> None:
    """Export raw values for configured IDs and skip invalid tokens."""
    read_raw_data = AsyncMock(return_value=response)
    coordinator = MagicMock(device_info={}, async_real_all_raw_pump_data=read_raw_data)
    entry = MagicMock(
        options={CONF_DIAGNOSTIC_IDS: "5581, 5609, invalid, 5487"},
        runtime_data=coordinator,
    )
    entry.as_dict.return_value = {"options": entry.options}

    result = await async_get_config_entry_diagnostics(MagicMock(), entry)

    assert result["return_diagnostic_ids"] == expected
    read_raw_data.assert_awaited_once()
    assert list(read_raw_data.await_args.args[0]) == [5581, 5609, 5487]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "options",
    [{}, {CONF_DIAGNOSTIC_IDS: ""}, {CONF_DIAGNOSTIC_IDS: " , invalid, "}],
    ids=["unset", "empty", "invalid"],
)
async def test_diagnostics_skip_read_when_no_ids_are_configured(
    options: dict[str, str],
) -> None:
    """Skip the device request when the setting yields no IDs."""
    entry = MagicMock(options=options)
    read_raw_data = AsyncMock()
    coordinator = MagicMock(async_real_all_raw_pump_data=read_raw_data)

    assert await _async_get_return_diagnostic_ids(coordinator, entry) == {}
    read_raw_data.assert_not_awaited()
