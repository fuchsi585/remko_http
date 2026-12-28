"""Shared fixtures for the REMKO integration with Home Assistant."""

from collections.abc import AsyncGenerator
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

from httpx import Request, Response
import pytest

from custom_components.remko_http.const import DOMAIN
from custom_components.remko_http.coordinator import RemkoCoordinator
from homeassistant.core import HomeAssistant
from tests.ha_test_helpers import MockConfigEntry


@pytest.fixture(autouse=True)
def enable_remko_integration(enable_custom_integrations: None) -> None:
    """Enable the custom integration for Home Assistant tests.

    The fixture requests Home Assistant's enable_custom_integrations fixture
    for its setup side effect. Component and integration test configurations
    import this fixture automatically; pure unit and consistency tests do not.
    """
    return


@pytest.fixture
def remko_entry(hass: HomeAssistant) -> MockConfigEntry:
    """Create and register a mock REMKO configuration entry in Home Assistant.

    Return a version 2 entry with a documentation-range IPv4 address, 20-second
    polling interval and a synthetic serial number for tests of setup and reload.
    """
    entry = MockConfigEntry(
        domain=DOMAIN,
        title="Remko (192.0.2.1)",
        data={"host": "192.0.2.1"},
        options={"scan_interval": 20},
        version=2,
        unique_id="serial-123",
    )
    entry.add_to_hass(hass)
    return entry


@pytest.fixture
async def coordinator(
    hass: HomeAssistant, remko_entry: MockConfigEntry
) -> AsyncGenerator[RemkoCoordinator]:
    """Provide a real REMKO coordinator for testing its component logic.

    Attach the coordinator to the mock entry's runtime data and yield it to
    the test. Cancel the storage callback if registered and shut down the
    coordinator during fixture teardown.
    """
    coordinator = RemkoCoordinator(hass, remko_entry)
    remko_entry.runtime_data = coordinator
    yield coordinator
    if coordinator._unsub_storage is not None:
        coordinator._unsub_storage()
    await coordinator.async_shutdown()


@pytest.fixture
def remko_registers() -> dict[int, str]:
    """Return a synthetic WKF 120 register map with typical raw readings.

    The fixture maps integer protocol IDs to string values for device metadata,
    temperatures, energy, climate mode and the hot water action. Tests may
    modify the dictionary to simulate different responses.
    """
    return {
        5198: "0B",
        5700: "serial-123",
        5039: "00FA",
        5476: "00E1",
        1082: "01F4",
        5320: "0024",
        5105: "00000064",
        1946: "000F",
        5050: "00D5",
        5075: "00DC",
        # REQ-MODEL-009: Der simulierte aktive Kühlbetrieb liefert den
        # Raumklimamodus aus 1088. Die alternative ID ist ebenfalls vorhanden.
        5763: "01",
        1088: "01",
        1951: "03",
        1800: "00C8",
        5064: "00",
        5693: "00",
    }


@pytest.fixture
def remko_http(
    monkeypatch: pytest.MonkeyPatch, remko_registers: dict[int, str]
) -> AsyncMock:
    """Mock CGI requests with a shared in-memory register map.

    Replace the HTTP clients used by the coordinator and configuration flow
    with an AsyncMock that stores writes and returns requested register values.
    Override the readback delay for fast tests and return the mock so callers
    can inspect the requests.
    """

    async def post(url: str, *, json: dict, timeout: int) -> Response:
        """Apply simulated writes and respond with the requested raw registers.

        Update remko_registers from the payload's values mapping, then return
        an HTTP 200 response with the synthetic firmware and available values
        for the query_list. The request URL is attached to the mock response.
        """
        remko_registers.update(
            {int(key): value for key, value in json.get("values", {}).items()}
        )
        return Response(
            200,
            json={
                "SMT_VERSION": "4.25",
                "values": {
                    str(register_id): remko_registers[register_id]
                    for register_id in json["query_list"]
                    if register_id in remko_registers
                },
            },
            request=Request("POST", url),
        )

    http = AsyncMock(side_effect=post)
    client = SimpleNamespace(post=http)
    monkeypatch.setattr(
        "custom_components.remko_http.coordinator.get_async_client",
        lambda *args, **kwargs: client,
    )
    monkeypatch.setattr(
        "custom_components.remko_http.config_flow.get_async_client",
        lambda *args, **kwargs: client,
    )
    monkeypatch.setattr(
        "custom_components.remko_http.coordinator.SLEEP_TIME_AFTER_SET_REQ", 0
    )
    return http


@pytest.fixture
def schedule_reload(hass: HomeAssistant, monkeypatch: pytest.MonkeyPatch) -> Mock:
    """Capture scheduled reloads without reloading the integration.

    Replace Home Assistant's async_schedule_reload method with a Mock and
    return it so tests can check whether the entry would be reloaded.
    """
    reload_entry = Mock()
    monkeypatch.setattr(hass.config_entries, "async_schedule_reload", reload_entry)
    return reload_entry
