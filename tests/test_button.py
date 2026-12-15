"""Tests for the REMKO button platform and its warm-water action."""

from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, call

import pytest

from custom_components.remko_http.button import RemkoButtonEntity, async_setup_entry
from custom_components.remko_http.const import BUTTONS
from custom_components.remko_http.remko_enums import SwitchState
from homeassistant.exceptions import HomeAssistantError


@pytest.mark.asyncio
@pytest.mark.parametrize("reset", [True, False], ids=["with-reset", "without-reset"])
async def test_registered_button_write_sequence(
    monkeypatch: pytest.MonkeyPatch, reset: bool
) -> None:
    """Use the entry's coordinator and refresh after the last requested write."""
    (definition,) = BUTTONS
    if not reset:
        definition = replace(definition, reset_delay=None)
        monkeypatch.setattr(
            "custom_components.remko_http.button.BUTTONS", (definition,)
        )

    actions = Mock(write=AsyncMock(), pause=AsyncMock(), refresh=AsyncMock())
    monkeypatch.setattr(
        "custom_components.remko_http.button.asyncio",
        SimpleNamespace(sleep=actions.pause),
    )
    coordinator = SimpleNamespace(
        device_info={},
        async_write_to_pump=actions.write,
        async_request_refresh=actions.refresh,
    )
    entry = SimpleNamespace(
        entry_id="remko", data={"host": "192.168.1.50"}, runtime_data=coordinator
    )
    entities: list[RemkoButtonEntity] = []

    await async_setup_entry(SimpleNamespace(), entry, entities.extend)

    (button,) = entities
    assert isinstance(button, RemkoButtonEntity)
    assert button.coordinator is coordinator
    assert button._attr_translation_key == "action_heat_warm_water"

    await button.async_press()

    expected_writes = [call(definition, SwitchState.ON)]
    expected_actions = [call.write(definition, SwitchState.ON)]
    if reset:
        expected_writes.append(call(definition, SwitchState.OFF))
        expected_actions.extend(
            [call.pause(1), call.write(definition, SwitchState.OFF)]
        )
        actions.pause.assert_awaited_once_with(1)
    else:
        actions.pause.assert_not_called()
    assert actions.write.await_args_list == expected_writes
    actions.refresh.assert_awaited_once_with()
    assert actions.mock_calls == [*expected_actions, call.refresh()]


@pytest.mark.asyncio
async def test_button_reports_failed_write_without_reset_or_refresh(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Propagate a rejected action without sending the reset command."""
    (definition,) = BUTTONS
    pause = AsyncMock()
    monkeypatch.setattr(
        "custom_components.remko_http.button.asyncio", SimpleNamespace(sleep=pause)
    )
    coordinator = SimpleNamespace(
        async_write_to_pump=AsyncMock(side_effect=HomeAssistantError("Write rejected")),
        async_request_refresh=AsyncMock(),
    )
    entry = SimpleNamespace(entry_id="remko", data={"host": "192.168.1.50"})
    button = RemkoButtonEntity(coordinator, definition, entry)

    with pytest.raises(HomeAssistantError, match="Write rejected"):
        await button.async_press()

    coordinator.async_write_to_pump.assert_awaited_once_with(definition, SwitchState.ON)
    pause.assert_not_called()
    coordinator.async_request_refresh.assert_not_called()
