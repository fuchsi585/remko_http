"""Integration tests for message sensors and the Home Assistant logbook."""

from collections.abc import Callable

import pytest

from custom_components.remko_http.const import DOMAIN
from custom_components.remko_http.coordinator import RemkoCoordinator
from custom_components.remko_http.messages import EVENT_MESSAGES_CHANGED
from custom_components.remko_http.remko_enums import DeviceValue
from homeassistant.const import EVENT_LOGBOOK_ENTRY, STATE_UNKNOWN
from homeassistant.core import HomeAssistant
from tests.ha_test_helpers import MockConfigEntry, async_capture_events


@pytest.mark.requirement(
    "REQ-MSG-005",
    "REQ-MSG-007",
    "REQ-MSG-008",
    "REQ-MSG-009",
    "REQ-MSG-011",
    "REQ-MSG-015",
    "REQ-MSG-017",
    "REQ-MSG-018",
)
async def test_message_changes_share_the_sensor_state_context(
    hass: HomeAssistant,
    setup_remko: MockConfigEntry,
    remko_entity_id: Callable[[str, str], str],
) -> None:
    """Associate message changes with the entity state change context."""
    hass.config.components.add("logbook")
    coordinator: RemkoCoordinator = setup_remko.runtime_data
    key = "operation_messages"
    entity_id = remko_entity_id("sensor", key)
    events = async_capture_events(hass, EVENT_MESSAGES_CHANGED)
    direct_log_entries = async_capture_events(hass, EVENT_LOGBOOK_ENTRY)

    coordinator.async_set_updated_data({key: DeviceValue(key, 0, "00", ())})
    await hass.async_block_till_done()
    assert not events

    active = DeviceValue(key, 2, "01", (6001, 6002))
    coordinator.async_set_updated_data({key: active})
    await hass.async_block_till_done()

    assert len(events) == 1
    assert events[0].data == {
        "description": ("DHW demand - active · Heat pump compressor start - active")
    }
    state = hass.states.get(entity_id)
    assert state.state == "2 messages"
    assert state.context.id == events[0].context.id

    coordinator.async_set_updated_data({key: active})
    await hass.async_block_till_done()
    assert len(events) == 1

    coordinator.async_set_updated_data(
        {key: DeviceValue(key, 0, "00", (), (6001, 6002))}
    )
    await hass.async_block_till_done()
    assert len(events) == 2
    assert events[1].data == {
        "description": (
            "DHW demand - no longer active · "
            "Heat pump compressor start - no longer active"
        )
    }
    state = hass.states.get(entity_id)
    assert state.state == "No messages"
    assert state.context.id == events[1].context.id
    assert events[1].context.id != events[0].context.id

    coordinator.async_set_updated_data({key: DeviceValue(key, None, "02")})
    await hass.async_block_till_done()
    assert len(events) == 2
    state = hass.states.get(entity_id)
    assert state.state == STATE_UNKNOWN
    assert state.context.id != events[1].context.id
    assert not direct_log_entries


@pytest.mark.requirement(
    "REQ-MSG-005",
    "REQ-MSG-006",
    "REQ-MSG-007",
    "REQ-MSG-008",
    "REQ-MSG-009",
    "REQ-MSG-010",
    "REQ-MSG-017",
    "REQ-MSG-018",
)
async def test_message_changes_with_unchanged_count_create_logbook_entry(
    hass: HomeAssistant,
    setup_remko: MockConfigEntry,
    remko_entity_id: Callable[[str, str], str],
) -> None:
    """Log a message change even if the sensor count remains unchanged."""
    hass.config.components.add("logbook")
    coordinator: RemkoCoordinator = setup_remko.runtime_data
    key = "operation_messages"
    entity_id = remko_entity_id("sensor", key)
    events = async_capture_events(hass, EVENT_MESSAGES_CHANGED)
    direct_log_entries = async_capture_events(hass, EVENT_LOGBOOK_ENTRY)

    coordinator.async_set_updated_data({key: DeviceValue(key, 1, "01", (6001,))})
    await hass.async_block_till_done()

    assert hass.states.get(entity_id).state == "1 message"
    assert not events
    assert not direct_log_entries

    replacement = DeviceValue(key, 1, "01", (6002,), (6001,))
    coordinator.async_set_updated_data({key: replacement})
    await hass.async_block_till_done()

    assert len(events) == 1
    assert events[0].data == {
        "description": (
            "Heat pump compressor start - active · DHW demand - no longer active"
        )
    }

    assert len(direct_log_entries) == 1
    log_entry = direct_log_entries[0]
    assert log_entry.data["entity_id"] == entity_id
    assert log_entry.data["domain"] == DOMAIN
    assert log_entry.data["message"] == "1 message"

    state = hass.states.get(entity_id)
    assert state.state == "1 message"
    assert state.attributes["active_messages"] == [6002]
    assert log_entry.context.id == events[0].context.id == state.context.id

    coordinator.async_set_updated_data({key: replacement})
    await hass.async_block_till_done()
    assert len(events) == 1
    assert len(direct_log_entries) == 1
