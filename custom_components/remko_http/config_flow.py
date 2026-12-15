"""Config flow for Remko HTTP integration."""

from __future__ import annotations

from typing import Any

from httpx import HTTPError, InvalidURL  # noqa: TID251
import voluptuous as vol  # noqa: TID251

from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResult
from homeassistant.helpers.httpx_client import get_async_client
from homeassistant.helpers.selector import TextSelector

from .const import (
    CONF_DIAGNOSTIC_IDS,
    CONF_HOST,
    CONF_SCAN_INTERVAL,
    DEFAULT_SCAN_INTERVAL,
    DEVICE_INFO_KEYS,
    DOMAIN,
    HTTP_REQ_SERIAL_NUMBER,
    HTTP_TIMEOUT,
)
from .coordinator import get_scan_interval
from .utils import normalize_serial_number, normalize_url_host

_SCAN_INTERVAL_VALIDATOR = vol.All(int, vol.Range(min=10, max=60))


def _entry_title(host: str) -> str:
    """Return the automatic title for the configured address."""
    return f"Remko ({host})"


async def _async_probe_host(
    hass: HomeAssistant, host: str
) -> tuple[str | None, str | None]:
    """Return a flow error and the serial number reported by the endpoint."""
    try:
        url_host = normalize_url_host(host)
    except ValueError:
        return "invalid_host", None

    registers = list(DEVICE_INFO_KEYS.values())
    client = get_async_client(hass, verify_ssl=False)

    try:
        resp = await client.post(
            f"http://{url_host}/cgi-bin/webapi.cgi",
            json={"SMT_ID": "0" * 16, "query_list": registers},
            timeout=HTTP_TIMEOUT,
        )
        resp.raise_for_status()
    except (HTTPError, InvalidURL):
        return "invalid_connection", None

    try:
        data = resp.json()
    except ValueError:
        return "invalid_connection", None

    values = data.get("values") if isinstance(data, dict) else None
    if not isinstance(values, dict):
        return "invalid_connection", None

    for register in registers:
        value = values.get(str(register))
        if isinstance(value, str) and value.strip():
            return None, normalize_serial_number(
                values.get(str(HTTP_REQ_SERIAL_NUMBER))
            )

    return "invalid_connection", None


class RemkoHeatPumpConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle the config flow for Remko-Heatpump."""

    VERSION = 2

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Validate the heat pump address and create a single config entry."""
        if self._async_current_entries():
            return self.async_abort(reason="single_instance_allowed")

        errors: dict[str, str] = {}
        if user_input is not None:
            host = user_input[CONF_HOST]
            error, serial_number = await _async_probe_host(self.hass, host)
            if error is None:
                if serial_number is not None:
                    await self.async_set_unique_id(serial_number)
                return self.async_create_entry(
                    title=_entry_title(host),
                    data={CONF_HOST: host},
                    options={CONF_SCAN_INTERVAL: user_input[CONF_SCAN_INTERVAL]},
                )
            errors["base"] = error

        suggested = user_input or {}
        return self.async_show_form(
            step_id="user",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_HOST,
                        description={"suggested_value": suggested.get(CONF_HOST, "")},
                    ): TextSelector(),
                    vol.Required(
                        CONF_SCAN_INTERVAL,
                        default=suggested.get(
                            CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL
                        ),
                    ): _SCAN_INTERVAL_VALIDATOR,
                }
            ),
            errors=errors,
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Change the configured heat pump address."""
        entry = self.hass.config_entries.async_get_entry(self.context["entry_id"])
        if entry is None:
            return self.async_abort(reason="reconfigure_entry_missing")

        current_host = entry.data[CONF_HOST]
        errors: dict[str, str] = {}
        if user_input is not None:
            host = user_input[CONF_HOST]
            error, serial_number = await _async_probe_host(self.hass, host)
            if (
                error is None
                and entry.unique_id is not None
                and serial_number != entry.unique_id
            ):
                error = "serial_number_mismatch"
            if error is None:
                title = entry.title
                if title == _entry_title(current_host):
                    title = _entry_title(host)
                return self.async_update_reload_and_abort(
                    entry,
                    data={**entry.data, CONF_HOST: host},
                    title=title,
                    unique_id=serial_number,
                    reason="reconfigure_successful",
                )
            errors["base"] = error

        return self.async_show_form(
            step_id="reconfigure",
            data_schema=vol.Schema(
                {vol.Required(CONF_HOST, default=current_host): TextSelector()}
            ),
            description_placeholders={"host": current_host},
            errors=errors,
        )

    @staticmethod
    def async_get_options_flow(
        config_entry: config_entries.ConfigEntry,
    ) -> RemkoHeatPumpOptionsFlow:
        """Return the options flow for the existing config entry."""
        return RemkoHeatPumpOptionsFlow(config_entry)


class RemkoHeatPumpOptionsFlow(config_entries.OptionsFlow):
    """Handle settings independent of the heat pump address."""

    def __init__(self, config_entry: config_entries.ConfigEntry) -> None:
        """Remember the config entry for the options form."""
        self._entry = config_entry

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> FlowResult:
        """Store the polling interval and diagnostic register IDs."""
        current_interval = get_scan_interval(self._entry)
        if user_input is not None:
            interval = user_input[CONF_SCAN_INTERVAL]
            options = {
                **self._entry.options,
                CONF_SCAN_INTERVAL: interval,
                CONF_DIAGNOSTIC_IDS: user_input.get(CONF_DIAGNOSTIC_IDS, ""),
            }
            if interval != current_interval:
                # Persist the new interval before loading the next coordinator.
                config_entries = self.hass.config_entries
                config_entries.async_update_entry(self._entry, options=options)
                config_entries.async_schedule_reload(self._entry.entry_id)

            return self.async_create_entry(title="", data=options)

        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_SCAN_INTERVAL, default=current_interval
                    ): _SCAN_INTERVAL_VALIDATOR,
                    vol.Optional(
                        CONF_DIAGNOSTIC_IDS,
                        default="",
                        description={
                            "suggested_value": self._entry.options.get(
                                CONF_DIAGNOSTIC_IDS, ""
                            )
                        },
                    ): TextSelector(),
                }
            ),
        )
