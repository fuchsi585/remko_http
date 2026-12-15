"""Tests for the REMKO config entry lifecycle."""

from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, call

import pytest

from custom_components.remko_http import (
    async_migrate_entry,
    async_setup_entry,
    async_unload_entry,
)
from custom_components.remko_http.coordinator import RemkoCoordinator
from homeassistant.exceptions import ConfigEntryNotReady

EXPECTED_PLATFORMS = ["button", "climate", "number", "select", "sensor", "water_heater"]


@pytest.fixture
def coordinator_factory(monkeypatch: pytest.MonkeyPatch) -> Mock:
    """Replace the coordinator with a mock that records initialization."""
    factory = Mock(
        return_value=Mock(
            async_setup_client=AsyncMock(),
            async_load_storage=AsyncMock(),
            async_config_entry_first_refresh=AsyncMock(),
        )
    )
    monkeypatch.setattr("custom_components.remko_http.RemkoCoordinator", factory)
    return factory


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("saved_id", "device_serial", "persist_serial"),
    [
        (None, "serial-123", True),
        ("serial-123", "serial-123", False),
        (None, None, False),
    ],
    ids=["learn-legacy-serial", "keep-known-serial", "serial-not-reported"],
)
async def test_setup_entry_initializes_coordinator_before_forwarding_platforms(
    coordinator_factory: Mock,
    saved_id: str | None,
    device_serial: str | None,
    persist_serial: bool,
) -> None:
    """Make the initialized coordinator available when platform setup starts."""
    entry = SimpleNamespace(entry_id="remko", unique_id=saved_id)
    coordinator = coordinator_factory.return_value
    coordinator.serial_number = device_serial

    async def forward(entry_to_forward: SimpleNamespace, platforms: list[str]) -> None:
        assert entry_to_forward.runtime_data is coordinator
        assert coordinator.method_calls == [
            call.async_setup_client(),
            call.async_load_storage(),
            call.async_config_entry_first_refresh(),
        ]
        coordinator.async_setup_client.assert_awaited_once()
        coordinator.async_load_storage.assert_awaited_once()
        coordinator.async_config_entry_first_refresh.assert_awaited_once()

    config_entries = SimpleNamespace(
        async_forward_entry_setups=AsyncMock(side_effect=forward),
        async_update_entry=Mock(),
    )
    hass = SimpleNamespace(config_entries=config_entries)

    assert await async_setup_entry(hass, entry)

    coordinator_factory.assert_called_once_with(hass, entry)
    config_entries.async_forward_entry_setups.assert_awaited_once_with(
        entry, EXPECTED_PLATFORMS
    )
    if persist_serial:
        config_entries.async_update_entry.assert_called_once_with(
            entry, unique_id=device_serial
        )
    else:
        config_entries.async_update_entry.assert_not_called()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "failing_step",
    [
        pytest.param("async_setup_client", id="device-unreachable"),
        pytest.param("async_config_entry_first_refresh", id="first-refresh-failed"),
    ],
)
async def test_setup_entry_defers_platforms_when_coordinator_needs_retry(
    coordinator_factory: Mock, failing_step: str
) -> None:
    """Let Home Assistant retry without exposing a partially initialized coordinator."""
    coordinator = coordinator_factory.return_value
    getattr(coordinator, failing_step).side_effect = ConfigEntryNotReady("Unavailable")
    entry = SimpleNamespace()
    forward = AsyncMock()
    hass = SimpleNamespace(
        config_entries=SimpleNamespace(async_forward_entry_setups=forward)
    )

    with pytest.raises(ConfigEntryNotReady, match="Unavailable"):
        await async_setup_entry(hass, entry)

    assert not hasattr(entry, "runtime_data")
    forward.assert_not_called()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "platforms_unloaded", [True, False], ids=["unload-succeeded", "unload-failed"]
)
async def test_unload_entry_only_shuts_down_after_platforms_unload(
    platforms_unloaded: bool,
) -> None:
    """Keep the coordinator active if any platform fails to unload."""
    shutdown = AsyncMock()
    entry = SimpleNamespace(
        runtime_data=SimpleNamespace(async_client_shutdown=shutdown)
    )

    async def unload(entry_to_unload: SimpleNamespace, platforms: list[str]) -> bool:
        shutdown.assert_not_called()
        return platforms_unloaded

    unload_platforms = AsyncMock(side_effect=unload)
    hass = SimpleNamespace(
        config_entries=SimpleNamespace(async_unload_platforms=unload_platforms)
    )

    assert await async_unload_entry(hass, entry) is platforms_unloaded

    unload_platforms.assert_awaited_once_with(entry, EXPECTED_PLATFORMS)
    if platforms_unloaded:
        shutdown.assert_awaited_once_with()
    else:
        shutdown.assert_not_called()


@pytest.mark.asyncio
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
    ids=[
        "move-settings",
        "prefer-active-interval",
        "interval-in-options-only",
        "use-default",
    ],
)
async def test_migration_preserves_polling_and_diagnostics(
    legacy_settings: dict[str, str | int],
    options: dict[str, str | int],
    expected_options: dict[str, str | int],
    interval: int,
) -> None:
    """Move settings once and use the migrated polling interval in the coordinator."""
    device_data = {"host": "192.168.1.50", "custom": "keep"}
    entry = SimpleNamespace(
        version=1, data={**device_data, **legacy_settings}, options=options
    )
    hass = Mock()
    update = hass.config_entries.async_update_entry
    update.side_effect = lambda entry, **changes: vars(entry).update(changes)

    assert await async_migrate_entry(hass, entry)
    assert await async_migrate_entry(hass, entry)

    update.assert_called_once_with(
        entry, version=2, data=device_data, options=expected_options
    )
    assert RemkoCoordinator(hass, entry).update_interval == timedelta(seconds=interval)


@pytest.mark.asyncio
async def test_migration_rejects_newer_entries() -> None:
    """Leave a config entry from a newer integration version untouched."""
    entry = SimpleNamespace(version=3)
    hass = Mock()

    assert not await async_migrate_entry(hass, entry)

    hass.config_entries.async_update_entry.assert_not_called()
