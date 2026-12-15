"""Tests for the REMKO config flow."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, call

from httpx import HTTPStatusError, RequestError
import pytest
import voluptuous as vol

from custom_components.remko_http.config_flow import RemkoHeatPumpConfigFlow
from custom_components.remko_http.const import HTTP_TIMEOUT


@pytest.fixture
def cgi_post() -> AsyncMock:
    """Mock the REMKO endpoint with a response containing the model register."""
    response = MagicMock()
    response.json.return_value = {"values": {"5198": "01"}}
    return AsyncMock(return_value=response)


@pytest.fixture
def config_flow(
    monkeypatch: pytest.MonkeyPatch, cgi_post: AsyncMock
) -> RemkoHeatPumpConfigFlow:
    """Set up a config flow with Home Assistant's flow helpers mocked."""
    monkeypatch.setattr(
        "custom_components.remko_http.config_flow.get_async_client",
        lambda *args, **kwargs: SimpleNamespace(post=cgi_post),
    )
    flow = RemkoHeatPumpConfigFlow()
    flow.hass = MagicMock()
    flow._async_current_entries = MagicMock(return_value=[])
    flow.async_show_form = MagicMock(side_effect=lambda **kwargs: kwargs)
    flow.async_create_entry = MagicMock(side_effect=lambda **kwargs: kwargs)
    flow.async_set_unique_id = AsyncMock()
    flow.async_abort = MagicMock(side_effect=lambda **kwargs: kwargs)
    flow.async_update_reload_and_abort = MagicMock(
        side_effect=lambda *args, **kwargs: kwargs
    )
    return flow


@pytest.mark.asyncio
async def test_config_flow_rejects_second_instance(
    config_flow: RemkoHeatPumpConfigFlow, cgi_post: AsyncMock
) -> None:
    """Only one REMKO device can be configured."""
    config_flow._async_current_entries.return_value = [object()]

    result = await config_flow.async_step_user(
        {"host": "192.168.1.50", "scan_interval": 20}
    )

    assert result == {"reason": "single_instance_allowed"}
    cgi_post.assert_not_called()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("host", "interval", "expected", "url_host"),
    [
        ("192.168.1.50", {}, 20, "192.168.1.50"),
        ("192.168.1.50", {"scan_interval": 10}, 10, "192.168.1.50"),
        (
            "2001:0db8:0000:0000:0000:0000:0000:0001",
            {"scan_interval": 60},
            60,
            "[2001:db8::1]",
        ),
    ],
    ids=["default", "minimum", "ipv6-maximum"],
)
async def test_config_flow_stores_interval_in_options(
    config_flow: RemkoHeatPumpConfigFlow,
    cgi_post: AsyncMock,
    host: str,
    interval: dict[str, int],
    expected: int,
    url_host: str,
) -> None:
    """Validate the setup form and store host and polling options separately."""
    form = await config_flow.async_step_user()
    user_input = form["data_schema"]({"host": host, **interval})

    assert await config_flow.async_step_user(user_input) == {
        "title": f"Remko ({host})",
        "data": {"host": host},
        "options": {"scan_interval": expected},
    }
    config_flow.async_set_unique_id.assert_not_awaited()
    cgi_post.assert_awaited_once_with(
        f"http://{url_host}/cgi-bin/webapi.cgi",
        json={"SMT_ID": "0" * 16, "query_list": [5198, 5700]},
        timeout=HTTP_TIMEOUT,
    )


@pytest.mark.asyncio
async def test_config_flow_remembers_device_serial(
    config_flow: RemkoHeatPumpConfigFlow, cgi_post: AsyncMock
) -> None:
    """Store the serial number for later address changes."""
    cgi_post.return_value.json.return_value = {"values": {"5700": "  serial-123  "}}

    await config_flow.async_step_user({"host": "192.168.1.50", "scan_interval": 20})

    config_flow.async_set_unique_id.assert_awaited_once_with("serial-123")
    config_flow.async_create_entry.assert_called_once()


@pytest.mark.asyncio
async def test_config_flow_falls_back_to_model_only(
    config_flow: RemkoHeatPumpConfigFlow, cgi_post: AsyncMock
) -> None:
    """Allow setup if the combined query fails but the model is readable."""
    rejected = MagicMock()
    rejected.raise_for_status.side_effect = HTTPStatusError("Unsupported register")
    cgi_post.side_effect = [rejected, cgi_post.return_value]

    await config_flow.async_step_user({"host": "192.168.1.50", "scan_interval": 20})

    assert [
        request.kwargs["json"]["query_list"] for request in cgi_post.await_args_list
    ] == [
        [5198, 5700],
        [5198],
    ]
    config_flow.async_create_entry.assert_called_once()
    config_flow.async_set_unique_id.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize("interval", [9, 61], ids=["below-minimum", "above-maximum"])
async def test_config_flow_rejects_interval_out_of_range(
    config_flow: RemkoHeatPumpConfigFlow, interval: int
) -> None:
    """Enforce the supported polling range in both forms."""
    setup = await config_flow.async_step_user()
    entry = SimpleNamespace(data={"host": "192.168.1.50"}, options={})
    flow = config_flow.async_get_options_flow(entry)
    flow.async_show_form = MagicMock(side_effect=lambda **kwargs: kwargs)
    options = await flow.async_step_init()

    with pytest.raises(vol.Invalid):
        setup["data_schema"]({"host": "192.168.1.50", "scan_interval": interval})
    with pytest.raises(vol.Invalid):
        options["data_schema"]({"scan_interval": interval})


@pytest.mark.asyncio
async def test_config_flow_shows_error_for_invalid_ip(
    config_flow: RemkoHeatPumpConfigFlow, cgi_post: AsyncMock
) -> None:
    """Malformed host input leaves setup on the form."""
    form = await config_flow.async_step_user()
    user_input = form["data_schema"]({"host": "remko.invalid", "scan_interval": 30})

    result = await config_flow.async_step_user(user_input)

    assert result["errors"] == {"base": "invalid_host"}
    assert result["data_schema"]({"host": "192.168.1.50"})["scan_interval"] == 30
    config_flow.async_create_entry.assert_not_called()
    cgi_post.assert_not_called()


@pytest.mark.asyncio
async def test_config_flow_shows_error_for_failed_request(
    config_flow: RemkoHeatPumpConfigFlow, cgi_post: AsyncMock
) -> None:
    """A network failure is displayed as a connection error."""
    cgi_post.side_effect = RequestError("Timed out")

    result = await config_flow.async_step_user(
        {"host": "192.168.1.50", "scan_interval": 20}
    )

    assert result["errors"] == {"base": "invalid_connection"}
    config_flow.async_create_entry.assert_not_called()
    cgi_post.assert_awaited_once()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("method", "error"),
    [
        pytest.param(
            "raise_for_status", HTTPStatusError("Bad status"), id="http-error"
        ),
        pytest.param("json", ValueError("Invalid JSON"), id="malformed-json"),
    ],
)
async def test_config_flow_rejects_bad_response(
    config_flow: RemkoHeatPumpConfigFlow,
    cgi_post: AsyncMock,
    method: str,
    error: Exception,
) -> None:
    """Report HTTP and JSON parsing errors on the form."""
    getattr(cgi_post.return_value, method).side_effect = error

    result = await config_flow.async_step_user(
        {"host": "192.168.1.50", "scan_interval": 20}
    )

    assert result["errors"] == {"base": "invalid_connection"}
    config_flow.async_create_entry.assert_not_called()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "payload",
    [
        pytest.param([], id="response-is-not-an-object"),
        pytest.param({}, id="missing-values"),
        pytest.param({"values": []}, id="values-is-not-an-object"),
        pytest.param({"values": {"5039": "01"}}, id="unrelated-register"),
        pytest.param(
            {"values": {"5198": " ", "5700": 1234}}, id="invalid-device-values"
        ),
    ],
)
async def test_config_flow_requires_device_data(
    config_flow: RemkoHeatPumpConfigFlow,
    cgi_post: AsyncMock,
    payload: dict[str, object] | list[object],
) -> None:
    """An HTTP success must include a usable device register."""
    cgi_post.return_value.json.return_value = payload

    result = await config_flow.async_step_user(
        {"host": "192.168.1.50", "scan_interval": 20}
    )

    assert result["errors"] == {"base": "invalid_connection"}
    config_flow.async_create_entry.assert_not_called()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("title", "unique_id", "reported_serial", "expected_title"),
    [
        ("Remko (192.168.1.50)", "serial-123", "serial-123", "Remko (192.168.1.51)"),
        ("Heat pump", "serial-123", "serial-123", "Heat pump"),
        ("Remko (192.168.1.50)", None, "serial-123", "Remko (192.168.1.51)"),
        ("Remko (192.168.1.50)", None, None, "Remko (192.168.1.51)"),
    ],
    ids=["automatic-title", "custom-title", "learn-serial", "serial-never-reported"],
)
async def test_reconfigure_changes_host_without_changing_options(
    config_flow: RemkoHeatPumpConfigFlow,
    cgi_post: AsyncMock,
    title: str,
    unique_id: str | None,
    reported_serial: str | None,
    expected_title: str,
) -> None:
    """Keep options and custom titles while moving the existing heat pump."""
    values = {"5198": "01"}
    if reported_serial is not None:
        values["5700"] = reported_serial
    cgi_post.return_value.json.return_value = {"values": values}
    entry = SimpleNamespace(
        data={"host": "192.168.1.50", "custom": "keep"},
        options={"scan_interval": 45, "diagnostic_ids": "5581"},
        title=title,
        unique_id=unique_id,
    )
    config_flow.context = {"entry_id": "remko"}
    config_flow.hass.config_entries.async_get_entry.return_value = entry
    form = await config_flow.async_step_reconfigure()
    assert form["data_schema"]({}) == {"host": "192.168.1.50"}
    assert form["description_placeholders"] == {"host": "192.168.1.50"}

    result = await config_flow.async_step_reconfigure({"host": "192.168.1.51"})

    assert result == {
        "data": {"host": "192.168.1.51", "custom": "keep"},
        "title": expected_title,
        "unique_id": reported_serial,
        "reason": (
            "reconfigure_serial_number_missing"
            if reported_serial is None
            else "reconfigure_successful"
        ),
    }
    config_flow.async_update_reload_and_abort.assert_called_once_with(entry, **result)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("current_host", "submitted_host"),
    [
        pytest.param("192.168.1.50", "192.168.1.50", id="same-ipv4"),
        pytest.param("2001:0db8:0:0:0:0:0:1", "2001:db8::1", id="equivalent-ipv6"),
    ],
)
async def test_reconfigure_skips_probe_for_unchanged_address(
    config_flow: RemkoHeatPumpConfigFlow,
    cgi_post: AsyncMock,
    current_host: str,
    submitted_host: str,
) -> None:
    """Finish without accessing the heat pump or reloading the entry."""
    entry = SimpleNamespace(data={"host": current_host}, unique_id="serial-123")
    config_flow.context = {"entry_id": "remko"}
    config_flow.hass.config_entries.async_get_entry.return_value = entry

    result = await config_flow.async_step_reconfigure({"host": submitted_host})

    assert result == {"reason": "reconfigure_unchanged"}
    cgi_post.assert_not_called()
    config_flow.async_update_reload_and_abort.assert_not_called()


@pytest.mark.asyncio
async def test_reconfigure_rejects_a_different_serial_number(
    config_flow: RemkoHeatPumpConfigFlow,
    cgi_post: AsyncMock,
) -> None:
    """A different reported serial identifies another heat pump."""
    cgi_post.return_value.json.return_value = {"values": {"5700": "serial-456"}}
    entry = SimpleNamespace(data={"host": "192.168.1.50"}, unique_id="serial-123")
    config_flow.context = {"entry_id": "remko"}
    config_flow.hass.config_entries.async_get_entry.return_value = entry

    result = await config_flow.async_step_reconfigure({"host": "192.168.1.51"})

    assert result["errors"] == {"base": "serial_number_mismatch"}
    assert result["data_schema"]({}) == {"host": "192.168.1.50"}
    config_flow.async_update_reload_and_abort.assert_not_called()


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "values",
    [{"5198": "09"}, {"5198": "09", "5700": " "}, {"5198": "09", "5700": None}],
    ids=["missing-serial", "blank-serial", "unreadable-serial"],
)
async def test_reconfigure_allows_missing_serial_and_keeps_saved_identity(
    config_flow: RemkoHeatPumpConfigFlow,
    cgi_post: AsyncMock,
    values: dict[str, str | None],
) -> None:
    """Changing the address can succeed using the model response alone."""
    cgi_post.return_value.json.return_value = {"values": values}
    entry = SimpleNamespace(
        data={"host": "192.168.1.50"},
        title="Remko (192.168.1.50)",
        unique_id="serial-123",
    )
    config_flow.context = {"entry_id": "remko"}
    config_flow.hass.config_entries.async_get_entry.return_value = entry

    result = await config_flow.async_step_reconfigure({"host": "192.168.1.51"})

    assert result == {
        "data": {"host": "192.168.1.51"},
        "title": "Remko (192.168.1.51)",
        "unique_id": "serial-123",
        "reason": "reconfigure_serial_number_missing",
    }
    config_flow.async_update_reload_and_abort.assert_called_once_with(entry, **result)


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("host", "error"),
    [
        pytest.param("remko.invalid", "invalid_host", id="invalid-ip"),
        pytest.param("192.168.1.51", "invalid_connection", id="unreachable-device"),
    ],
)
async def test_reconfigure_keeps_current_host_on_validation_error(
    config_flow: RemkoHeatPumpConfigFlow, cgi_post: AsyncMock, host: str, error: str
) -> None:
    """A failed connection check keeps the entry and the current form default."""
    entry = SimpleNamespace(data={"host": "192.168.1.50"})
    config_flow.context = {"entry_id": "remko"}
    config_flow.hass.config_entries.async_get_entry.return_value = entry
    cgi_post.side_effect = RequestError("Timed out")

    result = await config_flow.async_step_reconfigure({"host": host})

    assert result["step_id"] == "reconfigure"
    assert result["errors"] == {"base": error}
    assert result["data_schema"]({}) == {"host": "192.168.1.50"}
    config_flow.async_update_reload_and_abort.assert_not_called()


@pytest.mark.asyncio
async def test_reconfigure_aborts_when_entry_is_missing(
    config_flow: RemkoHeatPumpConfigFlow, cgi_post: AsyncMock
) -> None:
    """A removed entry cannot be reconfigured."""
    config_flow.context = {"entry_id": "remko"}
    config_flow.hass.config_entries.async_get_entry.return_value = None

    result = await config_flow.async_step_reconfigure({"host": "192.168.1.51"})

    assert result == {"reason": "reconfigure_entry_missing"}
    config_flow.hass.config_entries.async_get_entry.assert_called_once_with("remko")
    config_flow.async_update_reload_and_abort.assert_not_called()
    cgi_post.assert_not_called()


@pytest.mark.asyncio
@pytest.mark.parametrize("legacy", [False, True], ids=["options", "legacy-data"])
async def test_options_change_interval_and_reload(legacy: bool) -> None:
    """Show the saved interval and persist a changed value before reloading."""
    entry = SimpleNamespace(
        entry_id="remko",
        data={"host": "192.168.1.50", **({"scan_interval": 45} if legacy else {})},
        options={"custom": "keep", **({} if legacy else {"scan_interval": 45})},
    )
    flow = RemkoHeatPumpConfigFlow.async_get_options_flow(entry)
    flow.hass = MagicMock()
    config_entries = flow.hass.config_entries
    flow.async_show_form = MagicMock(side_effect=lambda **kwargs: kwargs)
    flow.async_create_entry = MagicMock(side_effect=lambda **kwargs: kwargs)
    form = await flow.async_step_init()
    assert form["data_schema"]({})["scan_interval"] == 45

    user_input = form["data_schema"]({"scan_interval": 30, "diagnostic_ids": "5581"})
    result = await flow.async_step_init(user_input)

    expected = {"scan_interval": 30, "diagnostic_ids": "5581", "custom": "keep"}
    assert result == {"title": "", "data": expected}
    assert config_entries.method_calls == [
        call.async_update_entry(entry, options=expected),
        call.async_schedule_reload("remko"),
    ]


@pytest.mark.asyncio
async def test_options_clear_diagnostic_ids_without_reloading() -> None:
    """An empty diagnostic field clears the IDs and retains polling."""
    entry = SimpleNamespace(
        data={"host": "192.168.1.50"},
        options={"scan_interval": 45, "diagnostic_ids": "5581, 5487"},
    )
    flow = RemkoHeatPumpConfigFlow.async_get_options_flow(entry)
    flow.hass = MagicMock()
    flow.async_show_form = MagicMock(side_effect=lambda **kwargs: kwargs)
    flow.async_create_entry = MagicMock(side_effect=lambda **kwargs: kwargs)
    form = await flow.async_step_init()
    user_input = form["data_schema"]({"scan_interval": 45})

    result = await flow.async_step_init(user_input)

    assert result["data"] == {"scan_interval": 45, "diagnostic_ids": ""}
    assert not flow.hass.config_entries.method_calls
