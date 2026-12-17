"""Remko Coordinator."""

import asyncio
from copy import deepcopy
from dataclasses import asdict, replace
from datetime import datetime, timedelta
import logging
from typing import Any

from httpx import AsyncClient, HTTPError, InvalidURL  # noqa: TID251

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady, HomeAssistantError
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.httpx_client import get_async_client
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import RemkoResponseError, async_read_device_info, async_read_registers
from .const import (
    BUTTONS,
    CONF_HOST,
    CONF_SCAN_INTERVAL,
    DEFAULT_SCAN_INTERVAL,
    DEVICE_INFO_KEYS,
    DOMAIN,
    ENERGY_SENSORS_DEVICE_RAW,
    HTTP_SMT_ID,
    HTTP_TIMEOUT,
    SENSORS,
    SLEEP_TIME_AFTER_SET_REQ,
    STORAGE_KEYS,
    STORAGE_VERSION,
    get_register_ids,
)
from .energy import calculate_energy
from .energy_diagnostics import restore_energy_diagnostics, update_energy_diagnostics
from .models import RemkoWritableDef
from .remko_enums import CoordinatorSnapshot, DeviceValue, EnergyDiagnostics, ModelType
from .utils import (
    decode,
    encode,
    format_decoded_data,
    normalize_serial_number,
    normalize_url_host,
    parse_datetime,
    round_number,
)

_LOGGER = logging.getLogger(__name__)
DIAGNOSTICS_STORAGE_VERSION = 1


def get_scan_interval(entry: ConfigEntry) -> int:
    """Return the saved polling interval, including legacy entry data."""
    return entry.options.get(
        CONF_SCAN_INTERVAL, entry.data.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
    )


class RemkoCoordinator(DataUpdateCoordinator):
    """Fetches data from Remko via HTTP request."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
    ) -> None:
        """Set up polling, the heat pump endpoint, and storage for energy data."""
        self._polling = get_scan_interval(entry)
        self._firmware: str | None = None
        self._last_snapshot: CoordinatorSnapshot | None = None
        self._session: AsyncClient | None = None
        self._store: Store[dict[str, Any]] = Store(
            hass, STORAGE_VERSION, f"{DOMAIN}.energy_values", atomic_writes=True
        )
        self._diagnostics_store: Store[dict[str, Any]] = Store(
            hass,
            DIAGNOSTICS_STORAGE_VERSION,
            f"{DOMAIN}.energy_diagnostics",
            atomic_writes=True,
        )
        self._last_stored_energies: CoordinatorSnapshot = CoordinatorSnapshot({}, None)
        # Merker, ob seit dem letzten Save etwas geändert wurde.
        self._storage_dirty = False
        self._unsub_storage = None
        self._device_info: dict[str, str] = {}
        self._lock = asyncio.Lock()
        self._storage_lock = asyncio.Lock()
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=timedelta(seconds=self._polling),
        )
        host = normalize_url_host(entry.data.get(CONF_HOST))
        self._url: str = f"http://{host}/cgi-bin/webapi.cgi"

    @property
    def device_info(self):
        """Return the metadata read from the heat pump."""
        return self._device_info

    @property
    def serial_number(self) -> str | None:
        """Return the serial number reported by the heat pump."""
        return normalize_serial_number(self._device_info.get("serial_number"))

    @property
    def energy_diagnostics(self) -> dict[str, Any]:
        """Return the estimates from the latest completed poll."""
        snapshot = self._last_snapshot or self._last_stored_energies
        return (
            asdict(snapshot.energy_diagnostics) if snapshot.energy_diagnostics else {}
        )

    async def async_load_storage(self) -> None:
        """Seed the state from disk so the first poll is validated."""
        if (stored := await self._store.async_load()) is None:
            return

        timestamp = parse_datetime(stored.get("timestamp"))
        self._last_stored_energies = CoordinatorSnapshot(
            data={
                key: DeviceValue(**values)
                for key, values in stored.items()
                if key in STORAGE_KEYS
            },
            timestamp=timestamp,
        )
        self._last_stored_energies.energy_diagnostics = (
            await self._async_load_energy_diagnostics(stored)
        )
        _LOGGER.debug(
            "Load last snapshot of energies at %s",
            self._last_stored_energies.timestamp,
        )

    async def _async_load_energy_diagnostics(
        self, energy_data: dict[str, Any]
    ) -> EnergyDiagnostics | None:
        """Restore diagnostic state only for the matching energy snapshot."""
        try:
            stored = await self._diagnostics_store.async_load()
        except (
            OSError,
            HomeAssistantError,
            KeyError,
            TypeError,
            ValueError,
            NotImplementedError,
        ):
            _LOGGER.warning("Unable to load energy diagnostics", exc_info=True)
            return None

        # A downgrade or an interrupted save can leave the diagnostic file stale.
        if isinstance(stored, dict) and stored.get("energy_snapshot") == energy_data:
            return restore_energy_diagnostics(stored.get("energy_diagnostics"))
        return None

    async def _async_save_energy_diagnostics(
        self, energy_data: dict[str, Any], diagnostics: EnergyDiagnostics | None
    ) -> None:
        """Save optional diagnostics with a copy of the corresponding energy data."""
        data = {
            "energy_snapshot": energy_data,
            "energy_diagnostics": asdict(diagnostics)
            if diagnostics is not None
            else None,
        }
        try:
            await self._diagnostics_store.async_save(data)
        except (OSError, HomeAssistantError):
            _LOGGER.warning("Unable to save energy diagnostics", exc_info=True)

    async def _async_storage_flush(self, _now: datetime) -> None:
        """Persist the current energy and diagnostic snapshot."""

        async with self._storage_lock:
            if not self._storage_dirty:
                return

            if (snapshot := self._last_snapshot) is None:
                return

            storage_data = {
                "timestamp": snapshot.timestamp.isoformat(),
                **{
                    key: asdict(value)
                    for key, value in snapshot.data.items()
                    if key in STORAGE_KEYS
                },
            }
            await self._store.async_save(storage_data)
            self._last_stored_energies = CoordinatorSnapshot(
                data={
                    key: replace(value)
                    for key, value in snapshot.data.items()
                    if key in STORAGE_KEYS
                },
                timestamp=snapshot.timestamp,
                energy_diagnostics=deepcopy(snapshot.energy_diagnostics),
            )
            await self._async_save_energy_diagnostics(
                storage_data, snapshot.energy_diagnostics
            )

            # Ein neuer Poll während async_save() bleibt zum Speichern vorgemerkt.
            self._storage_dirty = self._last_snapshot is not snapshot
            _LOGGER.debug(
                "Save last snapshot of energies at %s",
                snapshot.timestamp.isoformat(),
            )

    async def async_client_shutdown(self) -> None:
        """Stop scheduled storage, save pending energy data, and shut down."""
        if self._unsub_storage is not None:
            self._unsub_storage()
            self._unsub_storage = None

        if self._storage_dirty:
            await self._async_storage_flush(dt_util.now())

        await super().async_shutdown()

    async def async_setup_client(self) -> None:
        """Get the HTTP client and read the heat pump's device metadata."""
        if self._session is None:
            self._session = get_async_client(self.hass, verify_ssl=False)

        try:
            async with self._lock:
                response, firmware = await async_read_device_info(
                    self._session, self._url
                )
        except (HTTPError, InvalidURL, RemkoResponseError) as err:
            raise ConfigEntryNotReady(
                translation_domain=DOMAIN,
                translation_key="cannot_connect",
            ) from err

        if self._firmware is None:
            self._firmware = firmware

        self._device_info = {}
        for name, register_id in DEVICE_INFO_KEYS.items():
            raw_value = response.get(register_id)
            if name == "model":
                self._device_info[name] = ModelType.from_hex(raw_value or "FF")
                continue
            if raw_value:
                self._device_info[name] = raw_value

        if self._firmware and self._firmware != "unknown":
            self._device_info["sw_version"] = self._firmware

    async def async_real_all_raw_pump_data(
        self, queries: list[int], chunk_size: int = 30
    ) -> dict[int, str] | None:
        """Read registers in chunks while holding the pump lock."""
        result = {}
        async with self._lock:
            for start in range(0, len(queries), chunk_size):
                chunk = queries[start : start + chunk_size]
                response = await self._async_read_raw_pump_data(chunk, allow_empty=True)

                if response is None:
                    return None

                result.update(
                    (register_id, value)
                    for register_id, value in response.items()
                    if value
                )

        return result or None

    async def _async_read_raw_pump_data(
        self, queries: list[int], *, allow_empty: bool = False
    ) -> dict[int, str] | None:
        if not queries or not self._session:
            _LOGGER.warning("HttpClient not initialized or queries is empty!")
            return None

        try:
            result, firmware = await async_read_registers(
                self._session, self._url, queries
            )
        except RemkoResponseError:
            _LOGGER.exception("Invalid REMKO read response")
            return None
        except (HTTPError, InvalidURL):
            _LOGGER.exception("REMKO client error while reading registers")
            return None

        if not result and not allow_empty:
            _LOGGER.error("REMKO response contains no requested values")
            return None

        if result and self._firmware is None:
            self._firmware = firmware
        return result

    async def _async_write_raw_pump_data(
        self, remko_id: int, values: dict
    ) -> dict[str, str] | None:

        if not self._session:
            _LOGGER.warning("HttpClient not initialized!")
            return None

        payload = {
            "SMT_ID": HTTP_SMT_ID,
            "query_list": [remko_id],
            "values": values,
        }
        try:
            response = await self._session.post(
                self._url, json=payload, timeout=HTTP_TIMEOUT
            )
            response.raise_for_status()
        except (HTTPError, InvalidURL):
            _LOGGER.exception("REMKO client error while writing register %s", remko_id)
            return None

        try:
            data = response.json()
        except ValueError:
            _LOGGER.exception("Invalid REMKO write response")
            return None

        if not isinstance(data, dict):
            _LOGGER.error("Invalid REMKO write response: expected an object")
            return None

        response_values = data.pop("values", {})
        if not isinstance(response_values, dict):
            _LOGGER.error("Invalid REMKO write response: invalid values")
            return None

        data.update(response_values)
        return data

    def _decode_device_values(
        self, raw_data: dict[int, str], model: ModelType
    ) -> dict[str, DeviceValue]:
        data: dict = {}
        for sensor_definition in (*BUTTONS, *SENSORS, *ENERGY_SENSORS_DEVICE_RAW):
            register_id = sensor_definition.resolve_register_id(model)
            if register_id is None:
                continue
            if hex_value := raw_data.get(register_id):
                entity_value = DeviceValue(sensor_definition.key)
                entity_value.raw_value = hex_value
                if sensor_definition.option:
                    entity_value.phys_value = sensor_definition.option.from_hex(
                        hex_value
                    )
                    data[entity_value.key] = entity_value
                    continue

                if sensor_definition.data_type:
                    entity_value.phys_value = (
                        decode(hex_value, sensor_definition.data_type)
                        * sensor_definition.scale_type.scale
                    )
                    data[entity_value.key] = entity_value
                    continue
                data[entity_value.key] = entity_value

        return data

    async def _async_update_data(self) -> dict[str, Any]:
        model = self._device_info.get("model")
        queries = get_register_ids(model)
        raw_data = await self.async_real_all_raw_pump_data(queries)

        if raw_data is None:
            raise UpdateFailed("Unable to retrieve data from Remko")

        decoded_values = self._decode_device_values(raw_data, model)
        now = dt_util.now()
        result = calculate_energy(
            data=decoded_values,
            previous=self._last_snapshot,
            stored=self._last_stored_energies,
            now=now,
            polling_interval=self._polling,
        )

        snapshot = CoordinatorSnapshot(data=deepcopy(result), timestamp=now)
        snapshot.energy_diagnostics = update_energy_diagnostics(
            snapshot, self._last_snapshot, self._last_stored_energies, self._polling
        )
        self._last_snapshot = snapshot
        _LOGGER.debug("%s", format_decoded_data(result))
        self._storage_dirty = True

        # Den ersten gültigen Energiewert sofort speichern.
        # Weitere Änderungen werden alle drei Polling-Intervalle gespeichert.
        if any(
            (
                (stored := self._last_stored_energies.data.get(key)) is None
                or stored.phys_value is None
            )
            and (value := result.get(key)) is not None
            and value.phys_value is not None
            for key in STORAGE_KEYS
        ):
            await self._async_storage_flush(now)

        # Timer erst nach dem ersten erfolgreichen Update starten.
        if self._unsub_storage is None:
            self._unsub_storage = async_track_time_interval(
                self.hass,
                self._async_storage_flush,
                timedelta(seconds=self._polling * 3),
                cancel_on_shutdown=True,
            )
        return deepcopy(result)

    async def async_write_to_pump(
        self,
        definition: RemkoWritableDef,
        phys_value: str | float,
    ) -> None:
        """Write a register, verify its readback, and publish the updated value."""
        if definition.option:
            raw_value = definition.option(phys_value).hex_value
        else:
            raw_value = encode(
                int(round_number(phys_value) / definition.scale_type.scale),
                definition.data_type,
            )

        register_id = definition.register_id
        values = {str(register_id): raw_value}

        async with self._lock:
            written = await self._async_write_raw_pump_data(register_id, values)
            if written is None:
                raise HomeAssistantError(
                    translation_domain=DOMAIN,
                    translation_key="write_failed",
                    translation_placeholders={
                        "register_id": str(register_id),
                        "key": definition.key,
                    },
                )
            await asyncio.sleep(SLEEP_TIME_AFTER_SET_REQ)

            response = await self._async_read_raw_pump_data([register_id])
            response_data = (response or {}).get(register_id)
            if not isinstance(response_data, str) or not response_data:
                raise HomeAssistantError(
                    translation_domain=DOMAIN,
                    translation_key="readback_missing",
                    translation_placeholders={"register_id": str(register_id)},
                )
            if definition.option:
                decoded_value = definition.option.from_hex(response_data)
            else:
                try:
                    decoded_value = decode(response_data, definition.data_type)
                except ValueError as err:
                    raise HomeAssistantError(
                        translation_domain=DOMAIN,
                        translation_key="readback_invalid",
                        translation_placeholders={
                            "register_id": str(register_id),
                            "value": response_data,
                        },
                    ) from err

                decoded_value *= definition.scale_type.scale

            if raw_value != response_data:
                raise HomeAssistantError(
                    translation_domain=DOMAIN,
                    translation_key="readback_mismatch",
                    translation_placeholders={
                        "key": definition.key,
                        "register_id": str(register_id),
                        "requested": str(phys_value),
                        "actual": str(decoded_value),
                    },
                )

            response_value = DeviceValue(
                key=definition.read_key,
                phys_value=decoded_value,
                raw_value=response_data,
            )
            self.async_set_updated_data(
                {**(self.data or {}), definition.read_key: response_value}
            )
