"""Gemeinsame Fixtures für die REMKO-Integration mit Home Assistant."""

from collections.abc import AsyncGenerator, Callable
from types import SimpleNamespace
from unittest.mock import AsyncMock

from httpx import Request, Response
import pytest

from custom_components.remko_http.const import DOMAIN
from custom_components.remko_http.coordinator import RemkoCoordinator
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from tests.ha_test_helpers import MockConfigEntry


@pytest.fixture(autouse=True)
def enable_custom_integration_for_all_tests(enable_custom_integrations):
    """Aktiviere Custom Integrations für alle Tests."""
    return


@pytest.fixture
def remko_entry(hass: HomeAssistant) -> MockConfigEntry:
    """Lege einen REMKO-Konfigurationseintrag an."""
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
    """Erzeuge einen echten Coordinator für gezielte Tests seiner Logik."""
    coordinator = RemkoCoordinator(hass, remko_entry)
    remko_entry.runtime_data = coordinator
    yield coordinator
    if coordinator._unsub_storage is not None:
        coordinator._unsub_storage()
    await coordinator.async_shutdown()


@pytest.fixture
def remko_registers() -> dict[int, str]:
    """Simuliere die Register einer WKF 120 mit einigen typischen Messwerten."""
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
        1088: "01",
        5064: "00",
        5693: "00",
    }


@pytest.fixture
def remko_http(
    monkeypatch: pytest.MonkeyPatch, remko_registers: dict[int, str]
) -> AsyncMock:
    """Beantworte die CGI-Anfragen über einen gemeinsamen Geräte-Mock."""

    async def post(url: str, *, json: dict, timeout: int) -> Response:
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
async def setup_remko(
    hass: HomeAssistant, remko_entry: MockConfigEntry, remko_http: AsyncMock
) -> MockConfigEntry:
    """Lade die Integration über Home Assistant mit simulierten Registerwerten."""
    assert await hass.config_entries.async_setup(remko_entry.entry_id)
    await hass.async_block_till_done()
    return remko_entry


@pytest.fixture
def remko_entity_id(
    entity_registry: er.EntityRegistry, remko_entry: MockConfigEntry
) -> Callable[[str, str], str]:
    """Ermittle die tatsächlich registrierte ID einer REMKO-Entität."""

    def resolve(platform: str, key: str) -> str:
        entity_id = entity_registry.async_get_entity_id(
            platform, DOMAIN, f"{remko_entry.entry_id}_{key}"
        )
        assert entity_id is not None
        return entity_id

    return resolve
