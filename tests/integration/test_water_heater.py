"""Integration tests for the water heater entity and its Home Assistant actions."""

from unittest.mock import AsyncMock

import pytest

from custom_components.remko_http.const import DOMAIN
from custom_components.remko_http.remko_enums import DeviceValue, HotWaterReqState
from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from tests.ha_test_helpers import MockConfigEntry


@pytest.mark.requirement(
    "REQ-ENT-001",
    "REQ-ENT-006",
    "REQ-WRITE-011",
    "REQ-CTRL-002",
    "REQ-CTRL-011",
    "REQ-CTRL-012",
    "REQ-CTRL-023",
    "REQ-CTRL-024",
    "REQ-CTRL-025",
)
async def test_water_heater_exposes_temperatures_at_setup(
    hass: HomeAssistant,
    setup_remko: MockConfigEntry,
    entity_registry: er.EntityRegistry,
    remko_http: AsyncMock,
) -> None:
    """Check target and current temperatures and mode of the registered entity."""
    entity_id = entity_registry.async_get_entity_id(
        "water_heater", DOMAIN, f"{setup_remko.entry_id}_hot_water"
    )
    assert entity_id is not None
    state = hass.states.get(entity_id)
    assert state.state == "standby"
    assert state.attributes["min_temp"] == 35
    assert state.attributes["max_temp"] == 80
    assert state.attributes["current_temperature"] == 25.0
    assert state.attributes["temperature"] == 50

    remko_http.reset_mock()
    await hass.services.async_call(
        "water_heater",
        "set_temperature",
        {"entity_id": entity_id, "temperature": 53.5},
        blocking=True,
    )
    assert [
        request.kwargs["json"]["values"]
        for request in remko_http.await_args_list
        if "values" in request.kwargs["json"]
    ] == [{"1082": "0217"}]
    assert hass.states.get(entity_id).attributes["temperature"] == 53.5

    coordinator = setup_remko.runtime_data
    coordinator.async_set_updated_data(
        {
            "water_temp": DeviceValue("water_temp", 44.1),
            "water_temp_req": DeviceValue("water_temp_req", 50),
            "hot_water_req_state": DeviceValue(
                "hot_water_req_state", HotWaterReqState.ACTIVE
            ),
        }
    )
    state = hass.states.get(entity_id)
    assert state.state == "active"
    assert state.attributes["current_temperature"] == 44.1
    coordinator.async_set_updated_data(None)
    assert hass.states.get(entity_id).state == STATE_UNAVAILABLE
