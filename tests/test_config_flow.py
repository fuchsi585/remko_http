"""Tests for the REMKO config flow."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, call

from httpx import HTTPStatusError, RequestError
import pytest
import voluptuous as vol  # noqa: TID251

from custom_components.remko_http import PLATFORMS, async_setup_entry
from custom_components.remko_http.config_flow import RemkoHeatPumpConfigFlow
from custom_components.remko_http.const import HTTP_TIMEOUT
from custom_components.remko_http.coordinator import RemkoCoordinator
from custom_components.remko_http.remko_enums import ModelType
from custom_components.remko_http.sensor import async_setup_entry as setup_sensors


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
@pytest.mark.parametrize(
    ("combined_values", "model_only_values", "expected_model", "expected_serial"),
    [
        pytest.param({"5198": "AB"}, None, "Status N/A: AB", None, id="combined-reply"),
        pytest.param(
            {}, {"5198": "AB"}, "Status N/A: AB", None, id="model-only-fallback"
        ),
        pytest.param(
            {"5198": ""},
            {"5198": "AB"},
            "Status N/A: AB",
            None,
            id="blank-model-uses-fallback",
        ),
        pytest.param(
            {"5198": ""}, {"5198": ""}, None, None, id="blank-model-in-both-replies"
        ),
        pytest.param(
            {"5198": None}, {"5198": None}, None, None, id="null-model-in-both-replies"
        ),
        pytest.param({}, {}, None, None, id="both-metadata-replies-empty"),
        pytest.param(
            {"5198": "", "5700": "serial-123"},
            None,
            ModelType.NO_NAME,
            "serial-123",
            id="blank-model-with-serial",
        ),
        pytest.param(
            {"5700": "serial-123"},
            None,
            ModelType.NO_NAME,
            "serial-123",
            id="missing-model-register-with-serial",
        ),
        pytest.param(
            {"5198": None, "5700": "serial-123"},
            None,
            ModelType.NO_NAME,
            "serial-123",
            id="null-model-with-serial",
        ),
    ],
)
async def test_initial_setup_with_missing_or_unknown_device_metadata(
    config_flow: RemkoHeatPumpConfigFlow,
    cgi_post: AsyncMock,
    monkeypatch: pytest.MonkeyPatch,
    combined_values: dict[str, str | None],
    model_only_values: dict[str, str | None] | None,
    expected_model: str | None,
    expected_serial: str | None,
) -> None:
    """Set up standard sensors when either device identifier is usable."""

    async def reply(
        _url: str, *, json: dict[str, str | list[int]], timeout: int
    ) -> MagicMock:
        assert timeout == HTTP_TIMEOUT
        registers = json["query_list"]
        assert isinstance(registers, list)
        if registers == [5198, 5700]:
            values = combined_values
        elif registers == [5198]:
            assert model_only_values is not None, "Unexpected separate model query"
            values = model_only_values
        else:
            values = {
                str(register): raw
                for register, raw in {5039: "00FA", 5476: "00E1"}.items()
                if register in registers
            }

        response = MagicMock()
        response.json.return_value = {"SMT_VERSION": "4.23", "values": values}
        return response

    async def first_refresh(coordinator: RemkoCoordinator) -> None:
        # The Home Assistant stub leaves the initial refresh to the test.
        coordinator.data = await coordinator._async_update_data()

    cgi_post.side_effect = reply
    monkeypatch.setattr(
        "custom_components.remko_http.coordinator.get_async_client",
        lambda *args, **kwargs: SimpleNamespace(post=cgi_post),
    )
    monkeypatch.setattr(
        RemkoCoordinator,
        "async_config_entry_first_refresh",
        first_refresh,
        raising=False,
    )
    hass = config_flow.hass
    hass.config_entries.async_forward_entry_setups = AsyncMock()

    result = await config_flow.async_step_user(
        {"host": "127.0.0.1", "scan_interval": 20}
    )
    metadata_queries = (
        [[5198, 5700], [5198]] if model_only_values is not None else [[5198, 5700]]
    )
    assert [
        request.kwargs["json"]["query_list"] for request in cgi_post.await_args_list
    ] == metadata_queries
    if expected_serial is None:
        config_flow.async_set_unique_id.assert_not_awaited()
    else:
        config_flow.async_set_unique_id.assert_awaited_once_with(expected_serial)

    if expected_model is None:
        assert result["errors"] == {"base": "invalid_connection"}
        config_flow.async_create_entry.assert_not_called()
        return

    config_flow.async_create_entry.assert_called_once()
    entry = SimpleNamespace(entry_id="remko", unique_id=expected_serial, **result)

    assert await async_setup_entry(hass, entry)
    hass.config_entries.async_forward_entry_setups.assert_awaited_once_with(
        entry, PLATFORMS
    )
    hass.config_entries.async_update_entry.assert_not_called()
    assert entry.runtime_data.device_info["model"] == expected_model
    assert entry.runtime_data.serial_number == expected_serial
    assert entry.runtime_data.data["water_temp"].phys_value == 25.0
    assert entry.runtime_data.data["mixed_return_temp"].phys_value == 22.5

    add_entities = MagicMock()
    await setup_sensors(hass, entry, add_entities)
    sensors = {sensor._definition.key for sensor in add_entities.call_args.args[0]}
    assert "mixed_return_temp" in sensors
    assert "heat_pump_suction_gas_temp" not in sensors

    assert [
        request.kwargs["json"]["query_list"]
        for request in cgi_post.await_args_list[: 2 * len(metadata_queries)]
    ] == metadata_queries * 2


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

    user_input = form["data_schema"](
        {"scan_interval": 30, "diagnostic_ids": "5581, 5487"}
    )
    result = await flow.async_step_init(user_input)

    expected = {"scan_interval": 30, "diagnostic_ids": (5581, 5487), "custom": "keep"}
    assert result == {"title": "", "data": expected}
    assert config_entries.method_calls == [
        call.async_update_entry(entry, options=expected),
        call.async_schedule_reload("remko"),
    ]


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "stored_ids",
    [(5581, 5487), [5581, 5487], "5581, 5487"],
    ids=["tuple", "stored-list", "legacy-string"],
)
async def test_options_clear_diagnostic_ids_without_reloading(
    stored_ids: tuple[int, ...] | list[int] | str,
) -> None:
    """Display saved IDs and clear them without changing the polling interval."""
    entry = SimpleNamespace(
        data={"host": "192.168.1.50"},
        options={"scan_interval": 45, "diagnostic_ids": stored_ids},
    )
    flow = RemkoHeatPumpConfigFlow.async_get_options_flow(entry)
    flow.hass = MagicMock()
    flow.async_show_form = MagicMock(side_effect=lambda **kwargs: kwargs)
    flow.async_create_entry = MagicMock(side_effect=lambda **kwargs: kwargs)
    form = await flow.async_step_init()
    diagnostic_field = next(
        field
        for field in form["data_schema"].schema
        if field.schema == "diagnostic_ids"
    )
    assert diagnostic_field.description == {"suggested_value": "5581, 5487"}
    user_input = form["data_schema"]({"scan_interval": 45})

    result = await flow.async_step_init(user_input)

    assert result["data"] == {"scan_interval": 45, "diagnostic_ids": ()}
    assert not flow.hass.config_entries.method_calls


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "invalid_ids",
    ["5581, invalid", "-5581", "5581,", "5581,,5487", " "],
    ids=["non-numeric", "negative", "trailing-comma", "empty-token", "whitespace"],
)
async def test_options_rejects_invalid_diagnostic_ids(invalid_ids: str) -> None:
    """Show an error while preserving the submitted IDs and polling interval."""
    entry = SimpleNamespace(
        data={"host": "192.168.1.50"},
        options={"scan_interval": 45, "diagnostic_ids": (5581, 5487)},
    )
    flow = RemkoHeatPumpConfigFlow.async_get_options_flow(entry)
    flow.hass = MagicMock()
    flow.async_show_form = MagicMock(side_effect=lambda **kwargs: kwargs)
    flow.async_create_entry = MagicMock(side_effect=lambda **kwargs: kwargs)

    form = await flow.async_step_init(
        {"scan_interval": 30, "diagnostic_ids": invalid_ids}
    )

    assert form["step_id"] == "init"
    assert form["errors"] == {"diagnostic_ids": "invalid_diagnostic_ids"}
    assert form["data_schema"]({})["scan_interval"] == 30
    diagnostic_field = next(
        field
        for field in form["data_schema"].schema
        if field.schema == "diagnostic_ids"
    )
    assert diagnostic_field.description == {"suggested_value": invalid_ids}
    flow.async_create_entry.assert_not_called()
    assert not flow.hass.config_entries.method_calls
