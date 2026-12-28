"""Tests for the hot water action using the registered button."""

from collections.abc import Callable
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import AsyncMock

from httpx import RequestError
import pytest

from custom_components.remko_http.definitions import BUTTONS
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from tests.ha_test_helpers import MockConfigEntry


@pytest.mark.requirement("REQ-WRITE-003")
@pytest.mark.parametrize(
    "reset",
    [
        pytest.param(
            True, marks=pytest.mark.requirement("REQ-CTRL-017", "REQ-CTRL-026")
        ),
        pytest.param(False, marks=pytest.mark.requirement("REQ-CTRL-018")),
    ],
    ids=["mit Rücksetzen", "ohne Rücksetzen"],
)
async def test_registered_button_write_sequence(
    hass: HomeAssistant,
    remko_entry: MockConfigEntry,
    remko_http: AsyncMock,
    remko_entity_id: Callable[[str, str], str],
    monkeypatch: pytest.MonkeyPatch,
    reset: bool,
) -> None:
    """Write the hot water action and publish its final value."""
    if not reset:
        monkeypatch.setattr(
            "custom_components.remko_http.button.BUTTONS",
            (replace(BUTTONS[0], reset_delay=None),),
        )
    pause = AsyncMock()
    monkeypatch.setattr(
        "custom_components.remko_http.button.asyncio", SimpleNamespace(sleep=pause)
    )
    assert await hass.config_entries.async_setup(remko_entry.entry_id)
    await hass.async_block_till_done()
    entity_id = remko_entity_id("button", "action_heat_warm_water")
    coordinator = remko_entry.runtime_data
    published: list[str | None] = []

    def record_publication() -> None:
        published.append(coordinator.data["action_heat_warm_water"].raw_value)

    unsubscribe = coordinator.async_add_listener(record_publication)
    remko_http.reset_mock()

    try:
        await hass.services.async_call(
            "button", "press", {"entity_id": entity_id}, blocking=True
        )
        await hass.async_block_till_done()
    finally:
        unsubscribe()

    requests = [request.kwargs["json"] for request in remko_http.await_args_list]
    expected_writes = [{"5693": "01"}, {"5693": "00"}] if reset else [{"5693": "01"}]
    assert [
        request["values"] for request in requests if "values" in request
    ] == expected_writes
    for index, values in enumerate(expected_writes):
        assert requests[2 * index]["values"] == values
        assert requests[2 * index + 1]["query_list"] == [5693]
        assert "values" not in requests[2 * index + 1]
    assert len(requests) == 2 * len(expected_writes)
    assert published == ["00" if reset else "01"]
    if reset:
        pause.assert_awaited_once_with(1)
    else:
        pause.assert_not_awaited()


@pytest.mark.requirement(
    "REQ-HTTP-011", "REQ-WRITE-004", "REQ-WRITE-007", "REQ-CTRL-019"
)
@pytest.mark.usefixtures("setup_remko")
async def test_button_reports_failed_write_without_reset_or_refresh(
    hass: HomeAssistant,
    remko_http: AsyncMock,
    remko_entity_id: Callable[[str, str], str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Report a failed write without resetting the button or polling again."""
    pause = AsyncMock()
    monkeypatch.setattr(
        "custom_components.remko_http.button.asyncio", SimpleNamespace(sleep=pause)
    )
    remko_http.reset_mock()
    remko_http.side_effect = RequestError("Schreiben fehlgeschlagen")

    with pytest.raises(HomeAssistantError) as error:
        await hass.services.async_call(
            "button",
            "press",
            {"entity_id": remko_entity_id("button", "action_heat_warm_water")},
            blocking=True,
        )

    assert error.value.translation_key == "write_failed"
    remko_http.assert_awaited_once()
    assert remko_http.await_args.kwargs["json"]["values"] == {"5693": "01"}
    pause.assert_not_awaited()
