"""Kompatibilitätshilfen für verschiedene Home-Assistant-Testversionen."""

try:
    from pytest_homeassistant.common import MockConfigEntry, async_capture_events
except ModuleNotFoundError:
    from pytest_homeassistant_custom_component.common import (
        MockConfigEntry,
        async_capture_events,
    )

__all__ = ["MockConfigEntry", "async_capture_events"]
