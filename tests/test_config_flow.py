"""Tests für Einrichtung, Neukonfiguration und Optionen über Home Assistant."""

from unittest.mock import AsyncMock, Mock

from httpx import Request, RequestError, Response
import pytest
from pytest_homeassistant.common import MockConfigEntry
import voluptuous as vol

from custom_components.remko_http.config_flow import RemkoHeatPumpConfigFlow
from custom_components.remko_http.const import DOMAIN, HTTP_TIMEOUT
from custom_components.remko_http.remko_enums import ModelType
from homeassistant.config_entries import SOURCE_USER, ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import entity_registry as er

HOST = "192.0.2.1"
NEW_HOST = "192.0.2.2"


@pytest.fixture
def flow_only(monkeypatch: pytest.MonkeyPatch) -> None:
    """Isoliere den Config-Flow von der anschließend gestarteten Einrichtung."""
    monkeypatch.setattr(
        "custom_components.remko_http.async_setup_entry", AsyncMock(return_value=True)
    )
    monkeypatch.setattr(
        "custom_components.remko_http.async_unload_entry", AsyncMock(return_value=True)
    )


@pytest.fixture
def schedule_reload(hass: HomeAssistant, monkeypatch: pytest.MonkeyPatch) -> Mock:
    """Erfasse geplante Reloads, ohne die Integration erneut zu laden."""
    reload_entry = Mock()
    monkeypatch.setattr(hass.config_entries, "async_schedule_reload", reload_entry)
    return reload_entry


def _response(payload: object, status: int = 200) -> Response:
    """Erzeuge eine echte HTTP-Antwort mit einem simulierten REMKO-Payload."""
    return Response(
        status,
        json=payload,
        request=Request("POST", f"http://{HOST}/cgi-bin/webapi.cgi"),
    )


async def _start_user_flow(hass: HomeAssistant) -> dict:
    """Öffne das Einrichtungsformular."""
    return await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": SOURCE_USER}
    )


async def _submit_user_flow(
    hass: HomeAssistant, host: str = HOST, interval: int = 20
) -> dict:
    """Übermittle Host und Abfrageintervall über den tatsächlichen Config-Flow."""
    form = await _start_user_flow(hass)
    return await hass.config_entries.flow.async_configure(
        form["flow_id"], {"host": host, "scan_interval": interval}
    )


@pytest.mark.usefixtures("remko_entry")
async def test_config_flow_rejects_second_instance(
    hass: HomeAssistant, remko_http: AsyncMock
) -> None:
    """Eine zweite Wärmepumpe wird ohne Geräteabfrage abgelehnt."""
    result = await _start_user_flow(hass)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "single_instance_allowed"
    remko_http.assert_not_called()


@pytest.mark.usefixtures("flow_only")
@pytest.mark.parametrize(
    ("host", "interval", "expected", "url_host"),
    [
        (HOST, {}, 20, HOST),
        (HOST, {"scan_interval": 10}, 10, HOST),
        ("2001:0db8:0:0:0:0:0:1", {"scan_interval": 60}, 60, "[2001:db8::1]"),
    ],
    ids=["Standard", "Minimum", "Maximum mit IPv6"],
)
async def test_config_flow_stores_interval_in_options(
    hass: HomeAssistant,
    remko_http: AsyncMock,
    remko_registers: dict[int, str],
    host: str,
    interval: dict[str, int],
    expected: int,
    url_host: str,
) -> None:
    """Speichere Host und Intervall getrennt und normalisiere die HTTP-Adresse."""
    remko_registers.pop(5700)
    form = await _start_user_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        form["flow_id"], {"host": host, **interval}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == f"Remko ({host})"
    assert result["data"] == {"host": host}
    assert result["options"] == {"scan_interval": expected}
    assert result["result"].unique_id is None
    await hass.async_block_till_done()
    remko_http.assert_awaited_once_with(
        f"http://{url_host}/cgi-bin/webapi.cgi",
        json={"SMT_ID": "0" * 16, "query_list": [5198, 5700]},
        timeout=HTTP_TIMEOUT,
    )


@pytest.mark.usefixtures("flow_only", "remko_http")
async def test_config_flow_remembers_device_serial(
    hass: HomeAssistant, remko_registers: dict[int, str]
) -> None:
    """Speichere die bereinigte Seriennummer als eindeutige Gerätekennung."""
    remko_registers[5700] = "  serial-123  "
    result = await _submit_user_flow(hass)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["result"].unique_id == "serial-123"
    await hass.async_block_till_done()


@pytest.mark.usefixtures("flow_only")
async def test_config_flow_falls_back_to_model_only(
    hass: HomeAssistant, remko_http: AsyncMock
) -> None:
    """Versuche nach einem HTTP-Fehler die Abfrage des Modells separat."""
    remko_http.side_effect = [_response({}, 400), _response({"values": {"5198": "0B"}})]
    result = await _submit_user_flow(hass)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["result"].unique_id is None
    await hass.async_block_till_done()
    assert [
        request.kwargs["json"]["query_list"] for request in remko_http.await_args_list
    ] == [[5198, 5700], [5198]]


@pytest.mark.parametrize(
    ("combined_values", "model_only_values", "expected_model", "expected_serial"),
    [
        ({"5198": "AB"}, None, "Status N/A: AB", None),
        ({}, {"5198": "AB"}, "Status N/A: AB", None),
        ({"5198": ""}, {"5198": "AB"}, "Status N/A: AB", None),
        ({"5198": ""}, {"5198": ""}, None, None),
        ({"5198": None}, {"5198": None}, None, None),
        ({}, {}, None, None),
        ({"5198": "", "5700": "serial-123"}, None, ModelType.NO_NAME, "serial-123"),
        ({"5700": "serial-123"}, None, ModelType.NO_NAME, "serial-123"),
        ({"5198": None, "5700": "serial-123"}, None, ModelType.NO_NAME, "serial-123"),
    ],
    ids=[
        "unbekanntes Modell",
        "separate Modellabfrage",
        "leeres Modell mit Fallback",
        "leeres Modell",
        "Null-Modell",
        "keine Metadaten",
        "leeres Modell mit Seriennummer",
        "nur Seriennummer",
        "Null-Modell mit Seriennummer",
    ],
)
async def test_initial_setup_with_missing_or_unknown_device_metadata(
    hass: HomeAssistant,
    remko_http: AsyncMock,
    entity_registry: er.EntityRegistry,
    combined_values: dict[str, str | None],
    model_only_values: dict[str, str | None] | None,
    expected_model: str | None,
    expected_serial: str | None,
) -> None:
    """Richte Standardsensoren mit mindestens einer verwertbaren Kennung ein."""

    async def reply(_url: str, *, json: dict, timeout: int) -> Response:
        assert timeout == HTTP_TIMEOUT
        registers = json["query_list"]
        if registers == [5198, 5700]:
            values = combined_values
        elif registers == [5198]:
            assert model_only_values is not None
            values = model_only_values
        else:
            values = {
                str(register): raw
                for register, raw in {5039: "00FA", 5476: "00E1"}.items()
                if register in registers
            }
        return _response({"SMT_VERSION": "4.23", "values": values})

    remko_http.side_effect = reply
    result = await _submit_user_flow(hass)
    metadata_queries = (
        [[5198, 5700], [5198]] if model_only_values is not None else [[5198, 5700]]
    )
    if expected_model is None:
        assert result["type"] is FlowResultType.FORM
        assert result["errors"] == {"base": "invalid_connection"}
        assert not hass.config_entries.async_entries(DOMAIN)
        assert [
            request.kwargs["json"]["query_list"]
            for request in remko_http.await_args_list
        ] == metadata_queries
        return

    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    entry = result["result"]
    assert entry.state is ConfigEntryState.LOADED
    assert entry.unique_id == expected_serial
    assert entry.runtime_data.device_info["model"] == expected_model
    assert entry.runtime_data.serial_number == expected_serial
    assert entry.runtime_data.data["water_temp"].phys_value == 25.0
    assert entry.runtime_data.data["mixed_return_temp"].phys_value == 22.5
    assert entity_registry.async_get_entity_id(
        "sensor", DOMAIN, f"{entry.entry_id}_mixed_return_temp"
    )
    assert (
        entity_registry.async_get_entity_id(
            "sensor", DOMAIN, f"{entry.entry_id}_heat_pump_suction_gas_temp"
        )
        is None
    )
    assert [
        request.kwargs["json"]["query_list"]
        for request in remko_http.await_args_list[: 2 * len(metadata_queries)]
    ] == metadata_queries * 2


@pytest.mark.parametrize("interval", [9, 61], ids=["unter Minimum", "über Maximum"])
async def test_config_flow_rejects_interval_out_of_range(
    hass: HomeAssistant, interval: int
) -> None:
    """Begrenze das Abfrageintervall im Einrichtungs- und Optionsformular."""
    setup = await _start_user_flow(hass)
    entry = MockConfigEntry(domain=DOMAIN, version=2, data={"host": HOST})
    entry.add_to_hass(hass)
    options = await hass.config_entries.options.async_init(entry.entry_id)
    with pytest.raises(vol.Invalid):
        setup["data_schema"]({"host": HOST, "scan_interval": interval})
    with pytest.raises(vol.Invalid):
        options["data_schema"]({"scan_interval": interval})


async def test_config_flow_shows_error_for_invalid_ip(
    hass: HomeAssistant, remko_http: AsyncMock
) -> None:
    """Erhalte das eingegebene Intervall bei einer ungültigen Adresse."""
    result = await _submit_user_flow(hass, "remko.invalid", 30)
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "invalid_host"}
    assert result["data_schema"]({"host": HOST})["scan_interval"] == 30
    assert not hass.config_entries.async_entries(DOMAIN)
    remko_http.assert_not_called()


async def test_config_flow_shows_error_for_failed_request(
    hass: HomeAssistant, remko_http: AsyncMock
) -> None:
    """Zeige einen Verbindungsfehler bereits nach dem ersten fehlgeschlagenen Abruf."""
    remko_http.side_effect = RequestError("Zeitüberschreitung")
    result = await _submit_user_flow(hass)
    assert result["errors"] == {"base": "invalid_connection"}
    assert not hass.config_entries.async_entries(DOMAIN)
    remko_http.assert_awaited_once()


@pytest.mark.parametrize(
    ("status", "payload"),
    [
        (400, {}),
        (200, None),
        (200, []),
        (200, {}),
        (200, {"values": []}),
        (200, {"values": {"5039": "01"}}),
        (200, {"values": {"5198": " ", "5700": 1234}}),
    ],
    ids=[
        "HTTP-Fehler",
        "ungültiges JSON",
        "kein JSON-Objekt",
        "fehlende Werte",
        "ungültige Wertestruktur",
        "fremdes Register",
        "ungültige Gerätedaten",
    ],
)
async def test_config_flow_requires_usable_device_data(
    hass: HomeAssistant, remko_http: AsyncMock, status: int, payload: object
) -> None:
    """Lehne unbrauchbare HTTP-Antworten und fehlende Gerätekennungen ab."""
    remko_http.side_effect = None
    remko_http.return_value = (
        Response(
            200, content=b"invalid-json", request=Request("POST", f"http://{HOST}")
        )
        if payload is None
        else _response(payload, status)
    )
    result = await _submit_user_flow(hass)
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "invalid_connection"}
    assert not hass.config_entries.async_entries(DOMAIN)


@pytest.mark.parametrize(
    ("title", "unique_id", "reported_serial", "expected_title"),
    [
        (f"Remko ({HOST})", "serial-123", "serial-123", f"Remko ({NEW_HOST})"),
        ("Wärmepumpe", "serial-123", "serial-123", "Wärmepumpe"),
        (f"Remko ({HOST})", None, "serial-123", f"Remko ({NEW_HOST})"),
        (f"Remko ({HOST})", None, None, f"Remko ({NEW_HOST})"),
    ],
    ids=[
        "automatischer Titel",
        "eigener Titel",
        "Seriennummer lernen",
        "keine Seriennummer",
    ],
)
@pytest.mark.usefixtures("remko_http")
async def test_reconfigure_changes_host_without_changing_options(
    hass: HomeAssistant,
    schedule_reload: Mock,
    remko_registers: dict[int, str],
    title: str,
    unique_id: str | None,
    reported_serial: str | None,
    expected_title: str,
) -> None:
    """Erhalte Optionen und benutzerdefinierte Titel beim Adresswechsel."""
    remko_registers.pop(5700)
    if reported_serial is not None:
        remko_registers[5700] = reported_serial
    entry = MockConfigEntry(
        domain=DOMAIN,
        version=2,
        data={"host": HOST, "custom": "keep"},
        options={"scan_interval": 45, "diagnostic_ids": "5581"},
        title=title,
        unique_id=unique_id,
    )
    entry.add_to_hass(hass)
    form = await entry.start_reconfigure_flow(hass)
    assert form["data_schema"]({}) == {"host": HOST}
    assert form["description_placeholders"] == {"host": HOST}
    result = await hass.config_entries.flow.async_configure(
        form["flow_id"], {"host": NEW_HOST}
    )
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == (
        "reconfigure_serial_number_missing"
        if reported_serial is None
        else "reconfigure_successful"
    )
    assert entry.data == {"host": NEW_HOST, "custom": "keep"}
    assert entry.title == expected_title
    assert entry.unique_id == reported_serial
    assert entry.options == {"scan_interval": 45, "diagnostic_ids": "5581"}
    schedule_reload.assert_called_once_with(entry.entry_id)


@pytest.mark.parametrize(
    ("current_host", "submitted_host"),
    [(HOST, HOST), ("2001:0db8:0:0:0:0:0:1", "2001:db8::1")],
    ids=["gleiche IPv4", "äquivalente IPv6"],
)
async def test_reconfigure_skips_probe_for_unchanged_address(
    hass: HomeAssistant,
    remko_http: AsyncMock,
    schedule_reload: Mock,
    current_host: str,
    submitted_host: str,
) -> None:
    """Beende die Neukonfiguration bei gleicher IP ohne Abruf oder Reload."""
    entry = MockConfigEntry(domain=DOMAIN, version=2, data={"host": current_host})
    entry.add_to_hass(hass)
    form = await entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        form["flow_id"], {"host": submitted_host}
    )
    assert result["reason"] == "reconfigure_unchanged"
    assert entry.data["host"] == current_host
    remko_http.assert_not_called()
    schedule_reload.assert_not_called()


@pytest.mark.usefixtures("remko_http")
async def test_reconfigure_rejects_a_different_serial_number(
    hass: HomeAssistant,
    remko_entry: MockConfigEntry,
    remko_registers: dict[int, str],
    schedule_reload: Mock,
) -> None:
    """Lehne eine IP-Adresse ab, die zu einer anderen Seriennummer gehört."""
    remko_registers[5700] = "serial-456"
    form = await remko_entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        form["flow_id"], {"host": NEW_HOST}
    )
    assert result["errors"] == {"base": "serial_number_mismatch"}
    assert result["data_schema"]({}) == {"host": HOST}
    assert remko_entry.unique_id == "serial-123"
    schedule_reload.assert_not_called()


@pytest.mark.parametrize(
    "values",
    [{"5198": "09"}, {"5198": "09", "5700": " "}, {"5198": "09", "5700": None}],
    ids=["fehlend", "Leerzeichen", "Nullwert"],
)
async def test_reconfigure_allows_missing_serial_and_keeps_saved_identity(
    hass: HomeAssistant,
    remko_entry: MockConfigEntry,
    remko_http: AsyncMock,
    schedule_reload: Mock,
    values: dict[str, str | None],
) -> None:
    """Erhalte die Seriennummer, wenn die neue Adresse nur das Modell liefert."""
    remko_http.side_effect = None
    remko_http.return_value = _response({"values": values})
    form = await remko_entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        form["flow_id"], {"host": NEW_HOST}
    )
    assert result["reason"] == "reconfigure_serial_number_missing"
    assert remko_entry.data["host"] == NEW_HOST
    assert remko_entry.title == f"Remko ({NEW_HOST})"
    assert remko_entry.unique_id == "serial-123"
    schedule_reload.assert_called_once_with(remko_entry.entry_id)


@pytest.mark.parametrize(
    ("host", "error"),
    [("remko.invalid", "invalid_host"), (NEW_HOST, "invalid_connection")],
    ids=["ungültige IP", "unerreichbares Gerät"],
)
async def test_reconfigure_keeps_current_host_on_validation_error(
    hass: HomeAssistant,
    remko_entry: MockConfigEntry,
    remko_http: AsyncMock,
    schedule_reload: Mock,
    host: str,
    error: str,
) -> None:
    """Erhalte die gespeicherte Adresse bei fehlgeschlagener Validierung."""
    remko_http.side_effect = RequestError("Zeitüberschreitung")
    form = await remko_entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        form["flow_id"], {"host": host}
    )
    assert result["step_id"] == "reconfigure"
    assert result["errors"] == {"base": error}
    assert result["data_schema"]({}) == {"host": HOST}
    assert remko_entry.data["host"] == HOST
    schedule_reload.assert_not_called()


async def test_reconfigure_aborts_when_entry_is_missing(
    hass: HomeAssistant, remko_http: AsyncMock, schedule_reload: Mock
) -> None:
    """Beende den Reconfigure-Schritt, wenn der Eintrag nicht mehr existiert."""
    flow = RemkoHeatPumpConfigFlow()
    flow.hass = hass
    flow.context = {"entry_id": "missing", "source": "reconfigure"}
    flow.flow_id = "missing"
    result = await flow.async_step_reconfigure({"host": NEW_HOST})
    assert result["reason"] == "reconfigure_entry_missing"
    schedule_reload.assert_not_called()
    remko_http.assert_not_called()


@pytest.mark.parametrize("legacy", [False, True], ids=["Optionen", "Altdaten"])
async def test_options_change_interval_and_reload(
    hass: HomeAssistant, schedule_reload: Mock, legacy: bool
) -> None:
    """Speichere das geänderte Intervall und veranlasse einen Reload."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        version=2,
        data={"host": HOST, **({"scan_interval": 45} if legacy else {})},
        options={"custom": "keep", **({} if legacy else {"scan_interval": 45})},
    )
    entry.add_to_hass(hass)
    form = await hass.config_entries.options.async_init(entry.entry_id)
    assert form["data_schema"]({})["scan_interval"] == 45
    result = await hass.config_entries.options.async_configure(
        form["flow_id"], {"scan_interval": 30, "diagnostic_ids": "5581, 5487"}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options == {
        "scan_interval": 30,
        "diagnostic_ids": (5581, 5487),
        "custom": "keep",
    }
    schedule_reload.assert_called_once_with(entry.entry_id)


@pytest.mark.parametrize(
    "stored_ids",
    [(5581, 5487), [5581, 5487], "5581, 5487"],
    ids=["Tupel", "Liste", "alter String"],
)
async def test_options_clear_diagnostic_ids_without_reloading(
    hass: HomeAssistant,
    schedule_reload: Mock,
    stored_ids: tuple[int, ...] | list[int] | str,
) -> None:
    """Zeige gespeicherte Diagnose-IDs und lösche sie ohne Intervalländerung."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        version=2,
        data={"host": HOST},
        options={"scan_interval": 45, "diagnostic_ids": stored_ids},
    )
    entry.add_to_hass(hass)
    form = await hass.config_entries.options.async_init(entry.entry_id)
    field = next(
        field
        for field in form["data_schema"].schema
        if field.schema == "diagnostic_ids"
    )
    assert field.description == {"suggested_value": "5581, 5487"}
    result = await hass.config_entries.options.async_configure(
        form["flow_id"], {"scan_interval": 45}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options == {"scan_interval": 45, "diagnostic_ids": ()}
    schedule_reload.assert_not_called()


@pytest.mark.parametrize(
    "invalid_ids",
    ["5581, invalid", "-5581", "5581,", "5581,,5487", " "],
    ids=[
        "nichtnumerisch",
        "negativ",
        "abschließendes Komma",
        "leerer Eintrag",
        "Leerzeichen",
    ],
)
async def test_options_rejects_invalid_diagnostic_ids(
    hass: HomeAssistant, schedule_reload: Mock, invalid_ids: str
) -> None:
    """Erhalte gespeicherte Optionen und Formulareingaben bei ungültigen IDs."""
    entry = MockConfigEntry(
        domain=DOMAIN,
        version=2,
        data={"host": HOST},
        options={"scan_interval": 45, "diagnostic_ids": (5581, 5487)},
    )
    entry.add_to_hass(hass)
    form = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        form["flow_id"], {"scan_interval": 30, "diagnostic_ids": invalid_ids}
    )
    assert result["step_id"] == "init"
    assert result["errors"] == {"diagnostic_ids": "invalid_diagnostic_ids"}
    assert result["data_schema"]({})["scan_interval"] == 30
    field = next(
        field
        for field in result["data_schema"].schema
        if field.schema == "diagnostic_ids"
    )
    assert field.description == {"suggested_value": invalid_ids}
    assert entry.options == {"scan_interval": 45, "diagnostic_ids": (5581, 5487)}
    schedule_reload.assert_not_called()
