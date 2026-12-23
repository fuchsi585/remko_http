"""Describe REMKO message changes in the logbook."""

from collections.abc import Callable
from typing import Any

from homeassistant.components.logbook import LOGBOOK_ENTRY_NAME, LazyEventPartialState
from homeassistant.core import HomeAssistant, callback

from .const import DOMAIN
from .messages import EVENT_MESSAGES_CHANGED


@callback
def async_describe_events(
    _hass: HomeAssistant,
    async_describe_event: Callable[
        [str, str, Callable[[LazyEventPartialState], dict[str, Any]]], None
    ],
) -> None:
    """Describe REMKO logbook events."""

    @callback
    def describe_event(event: LazyEventPartialState) -> dict[str, Any]:
        """Return the message change description."""
        return {
            LOGBOOK_ENTRY_NAME: event.data["description"],
        }

    async_describe_event(DOMAIN, EVENT_MESSAGES_CHANGED, describe_event)
