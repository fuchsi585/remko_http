"""Component test for an invalid entry during reconfiguration."""

from unittest.mock import AsyncMock, Mock

import pytest

from custom_components.remko_http.config_flow import RemkoHeatPumpConfigFlow
from homeassistant.core import HomeAssistant

NEW_HOST = "192.0.2.2"


@pytest.mark.requirement("REQ-CFG-024")
async def test_reconfigure_aborts_when_entry_is_missing(
    hass: HomeAssistant, remko_http: AsyncMock, schedule_reload: Mock
) -> None:
    """Abort reconfiguration when the entry no longer exists."""
    flow = RemkoHeatPumpConfigFlow()
    flow.hass = hass
    flow.context = {"entry_id": "missing", "source": "reconfigure"}
    flow.flow_id = "missing"
    result = await flow.async_step_reconfigure({"host": NEW_HOST})
    assert result["reason"] == "reconfigure_entry_missing"
    schedule_reload.assert_not_called()
    remko_http.assert_not_called()
