"""Integration tests for setup, reconfiguration and options."""

from unittest.mock import AsyncMock, Mock

from httpx import Request, RequestError, Response
import pytest
import voluptuous as vol

from custom_components.remko_http.const import DOMAIN, HTTP_TIMEOUT
from custom_components.remko_http.remko_enums import ModelType
from homeassistant.config_entries import SOURCE_USER, ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import entity_registry as er
from tests.ha_test_helpers import MockConfigEntry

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


@pytest.mark.requirement("REQ-CFG-002")
@pytest.mark.usefixtures("remko_entry")
async def test_config_flow_rejects_second_instance(
    hass: HomeAssistant, remko_http: AsyncMock
) -> None:
    """Reject a second heat pump configuration without querying the device."""
    result = await _start_user_flow(hass)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "single_instance_allowed"
    remko_http.assert_not_called()


@pytest.mark.requirement(
    "REQ-CFG-001", "REQ-CFG-005", "REQ-CFG-020", "REQ-HTTP-002", "REQ-HTTP-003"
)
@pytest.mark.usefixtures("flow_only")
@pytest.mark.parametrize(
    ("host", "interval", "expected", "url_host"),
    [
        pytest.param(HOST, {}, 20, HOST, marks=pytest.mark.requirement("REQ-CFG-003")),
        pytest.param(
            HOST,
            {"scan_interval": 10},
            10,
            HOST,
            marks=pytest.mark.requirement("REQ-CFG-004"),
        ),
        pytest.param(
            "2001:0db8:0:0:0:0:0:1",
            {"scan_interval": 60},
            60,
            "[2001:db8::1]",
            marks=pytest.mark.requirement("REQ-CFG-004"),
        ),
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
    """Store the host and interval separately and normalize the HTTP address."""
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


@pytest.mark.requirement("REQ-CFG-009", "REQ-LIFE-003")
@pytest.mark.usefixtures("flow_only", "remko_http")
async def test_config_flow_remembers_device_serial(
    hass: HomeAssistant, remko_registers: dict[int, str]
) -> None:
    """Store the normalized serial number as the unique device identifier."""
    remko_registers[5700] = "  serial-123  "
    result = await _submit_user_flow(hass)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["result"].unique_id == "serial-123"
    await hass.async_block_till_done()


@pytest.mark.requirement("REQ-CFG-008", "REQ-HTTP-007")
@pytest.mark.usefixtures("flow_only")
async def test_config_flow_falls_back_to_model_only(
    hass: HomeAssistant, remko_http: AsyncMock
) -> None:
    """Query the model separately after an HTTP error."""
    remko_http.side_effect = [_response({}, 400), _response({"values": {"5198": "0B"}})]
    result = await _submit_user_flow(hass)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["result"].unique_id is None
    await hass.async_block_till_done()
    assert [
        request.kwargs["json"]["query_list"] for request in remko_http.await_args_list
    ] == [[5198, 5700], [5198]]


@pytest.mark.requirement("REQ-HTTP-007", "REQ-HTTP-014", "REQ-MODEL-007")
@pytest.mark.parametrize(
    ("combined_values", "model_only_values", "expected_model", "expected_serial"),
    [
        pytest.param(
            {"5198": "AB"},
            None,
            "Status N/A: AB",
            None,
            marks=pytest.mark.requirement(
                "REQ-CFG-008", "REQ-MODEL-001", "REQ-MODEL-003"
            ),
        ),
        pytest.param(
            {},
            {"5198": "AB"},
            "Status N/A: AB",
            None,
            marks=pytest.mark.requirement(
                "REQ-CFG-008", "REQ-MODEL-001", "REQ-MODEL-003"
            ),
        ),
        pytest.param(
            {"5198": ""},
            {"5198": "AB"},
            "Status N/A: AB",
            None,
            marks=pytest.mark.requirement(
                "REQ-CFG-008", "REQ-MODEL-001", "REQ-MODEL-003"
            ),
        ),
        pytest.param(
            {"5198": ""},
            {"5198": ""},
            None,
            None,
            marks=pytest.mark.requirement("REQ-CFG-007", "REQ-CFG-028"),
        ),
        pytest.param(
            {"5198": None},
            {"5198": None},
            None,
            None,
            marks=pytest.mark.requirement("REQ-CFG-007", "REQ-CFG-028"),
        ),
        pytest.param(
            {},
            {},
            None,
            None,
            marks=pytest.mark.requirement("REQ-CFG-007", "REQ-CFG-028"),
        ),
        pytest.param(
            {"5198": "", "5700": "serial-123"},
            None,
            ModelType.NO_NAME,
            "serial-123",
            marks=pytest.mark.requirement(
                "REQ-CFG-008", "REQ-MODEL-003", "REQ-MODEL-017"
            ),
        ),
        pytest.param(
            {"5700": "serial-123"},
            None,
            ModelType.NO_NAME,
            "serial-123",
            marks=pytest.mark.requirement(
                "REQ-CFG-008", "REQ-MODEL-003", "REQ-MODEL-017"
            ),
        ),
        pytest.param(
            {"5198": None, "5700": "serial-123"},
            None,
            ModelType.NO_NAME,
            "serial-123",
            marks=pytest.mark.requirement(
                "REQ-CFG-008", "REQ-MODEL-003", "REQ-MODEL-017"
            ),
        ),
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
    """Set up default sensors with at least one usable device identifier."""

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


@pytest.mark.requirement("REQ-CFG-004")
@pytest.mark.parametrize("interval", [9, 61], ids=["unter Minimum", "über Maximum"])
async def test_config_flow_rejects_interval_out_of_range(
    hass: HomeAssistant, interval: int
) -> None:
    """Enforce the polling interval range in setup and options forms."""
    setup = await _start_user_flow(hass)
    entry = MockConfigEntry(domain=DOMAIN, version=2, data={"host": HOST})
    entry.add_to_hass(hass)
    options = await hass.config_entries.options.async_init(entry.entry_id)
    with pytest.raises(vol.Invalid):
        setup["data_schema"]({"host": HOST, "scan_interval": interval})
    with pytest.raises(vol.Invalid):
        options["data_schema"]({"scan_interval": interval})


@pytest.mark.requirement(
    "REQ-CFG-006", "REQ-CFG-023", "REQ-CFG-028", "REQ-CFG-030", "REQ-HTTP-012"
)
async def test_config_flow_shows_error_for_invalid_ip(
    hass: HomeAssistant, remko_http: AsyncMock
) -> None:
    """Preserve the entered interval when the address is invalid."""
    result = await _submit_user_flow(hass, "remko.invalid", 30)
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "invalid_host"}
    assert result["data_schema"]({"host": HOST})["scan_interval"] == 30
    assert not hass.config_entries.async_entries(DOMAIN)
    remko_http.assert_not_called()


@pytest.mark.requirement("REQ-CFG-007", "REQ-CFG-028", "REQ-HTTP-008")
async def test_config_flow_shows_error_for_failed_request(
    hass: HomeAssistant, remko_http: AsyncMock
) -> None:
    """Show a connection error after the first unsuccessful request."""
    remko_http.side_effect = RequestError("Zeitüberschreitung")
    result = await _submit_user_flow(hass)
    assert result["errors"] == {"base": "invalid_connection"}
    assert not hass.config_entries.async_entries(DOMAIN)
    remko_http.assert_awaited_once()


@pytest.mark.requirement(
    "REQ-CFG-007", "REQ-CFG-028", "REQ-HTTP-004", "REQ-HTTP-005", "REQ-HTTP-014"
)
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
    """Reject unusable HTTP responses and missing device identifiers."""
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


@pytest.mark.requirement(
    "REQ-CFG-010", "REQ-CFG-011", "REQ-CFG-021", "REQ-CFG-022", "REQ-LIFE-003"
)
@pytest.mark.parametrize(
    ("title", "unique_id", "reported_serial", "expected_title"),
    [
        (f"Remko ({HOST})", "serial-123", "serial-123", f"Remko ({NEW_HOST})"),
        ("Wärmepumpe", "serial-123", "serial-123", "Wärmepumpe"),
        (f"Remko ({HOST})", None, "serial-123", f"Remko ({NEW_HOST})"),
        pytest.param(
            f"Remko ({HOST})",
            None,
            None,
            f"Remko ({NEW_HOST})",
            marks=pytest.mark.requirement("REQ-CFG-014"),
        ),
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
    """Preserve options and user-defined titles when changing the address."""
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


@pytest.mark.requirement("REQ-CFG-012")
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
    """End reconfiguration without a request or reload when the IP is unchanged."""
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


@pytest.mark.requirement("REQ-CFG-013", "REQ-CFG-015")
@pytest.mark.usefixtures("remko_http")
async def test_reconfigure_rejects_a_different_serial_number(
    hass: HomeAssistant,
    remko_entry: MockConfigEntry,
    remko_registers: dict[int, str],
    schedule_reload: Mock,
) -> None:
    """Reject an IP address associated with a different serial number."""
    remko_registers[5700] = "serial-456"
    form = await remko_entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        form["flow_id"], {"host": NEW_HOST}
    )
    assert result["errors"] == {"base": "serial_number_mismatch"}
    assert result["data_schema"]({}) == {"host": HOST}
    assert remko_entry.unique_id == "serial-123"
    schedule_reload.assert_not_called()


@pytest.mark.requirement(
    "REQ-CFG-009", "REQ-CFG-010", "REQ-CFG-014", "REQ-CFG-021", "REQ-LIFE-003"
)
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
    """Preserve the serial number when the new address supplies only the model."""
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


@pytest.mark.requirement("REQ-CFG-015", "REQ-HTTP-012")
@pytest.mark.parametrize(
    ("host", "error"),
    [
        pytest.param(
            "remko.invalid",
            "invalid_host",
            marks=pytest.mark.requirement("REQ-CFG-006"),
        ),
        pytest.param(
            NEW_HOST, "invalid_connection", marks=pytest.mark.requirement("REQ-CFG-007")
        ),
    ],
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
    """Preserve the stored address when validation fails."""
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


@pytest.mark.requirement(
    "REQ-CFG-004", "REQ-CFG-016", "REQ-CFG-017", "REQ-CFG-022", "REQ-CFG-027"
)
@pytest.mark.parametrize("legacy", [False, True], ids=["Optionen", "Altdaten"])
async def test_options_change_interval_and_reload(
    hass: HomeAssistant, schedule_reload: Mock, legacy: bool
) -> None:
    """Save the changed interval and schedule a reload."""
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


@pytest.mark.requirement("REQ-CFG-019", "REQ-CFG-025", "REQ-CFG-026")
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
    """Show saved diagnostic IDs and clear them without changing the interval."""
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


@pytest.mark.requirement("REQ-CFG-018", "REQ-CFG-029")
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
    """Preserve stored options and form input when diagnostic IDs are invalid."""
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
