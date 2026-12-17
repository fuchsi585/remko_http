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
    ENERGY_SENSORS,
    ENERGY_SENSORS_DEVICE_RAW,
    HTTP_SMT_ID,
    HTTP_TIMEOUT,
    MAX_DIFF_TIME_ENERGY_FACTOR,
    SENSORS,
    SLEEP_TIME_AFTER_SET_REQ,
    STORAGE_KEYS,
    STORAGE_VERSION,
    get_register_ids,
)
from .models import RemkoWritableDef
from .remko_enums import CoordinatorSnapshot, DeviceValue, ModelType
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
            hass, STORAGE_VERSION, f"{DOMAIN}.energy_values"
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

    async def async_load_storage(self) -> None:
        """Seed the state from disk so the first poll is validated."""
        if (stored := await self._store.async_load()) is None:
            return

        timestamp = parse_datetime(stored.get("timestamp"))
        self._last_stored_energies = CoordinatorSnapshot(
            data={
                key: DeviceValue(**values)
                for key, values in stored.items()
                if key != "timestamp"
            },
            timestamp=timestamp,
        )
        _LOGGER.debug(
            "Load last snapshot of energies at %s",
            self._last_stored_energies.timestamp,
        )

    async def _async_storage_flush(self, _now: datetime) -> None:
        """Persist current values every 10 minutes."""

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

    def _energy_calculation(
        self, data: dict[str, DeviceValue], now: datetime
    ) -> dict[str, DeviceValue]:
        # REMKO provides the current accumulated electrical energy via 5105.
        # Use it as the initial value and continue integrating power (5320)
        # because the device counter is not reliable for our use case.
        result: dict[str, DeviceValue] = deepcopy(data)
        max_diff_time = timedelta(seconds=self._polling * MAX_DIFF_TIME_ENERGY_FACTOR)

        for energy_definition in ENERGY_SENSORS:
            if not energy_definition.integrated_power:
                continue

            device_energy = result.get(energy_definition.source_key)
            previous = self._last_snapshot
            last_energy = previous.data.get(energy_definition.key) if previous else None

            # Einmal initialisieren. Nachfolgende polls verwenden den Memory-Wert,
            # unabhängig davon, wann der Snapshot auf der Festplatte gespeichert wird.
            if last_energy is None or last_energy.phys_value is None:
                stored = self._last_stored_energies.data.get(energy_definition.key)
                stored_device = self._last_stored_energies.data.get(
                    energy_definition.source_key
                )
                stored_at = self._last_stored_energies.timestamp
                initial = (
                    stored
                    if stored is not None and stored.phys_value is not None
                    else device_energy
                )

                if stored is not None and stored.phys_value is not None:
                    if (
                        stored_device is not None
                        and stored_device.phys_value is not None
                        and device_energy is not None
                        and device_energy.phys_value is not None
                    ):
                        # Nach dem Laden die Gerätezähler-Differenz einmalig
                        # ergänzen. Negative oder bei 10 kW unplausible Änderungen
                        # verwerfen. Die 1-kWh-Auflösung erlaubt 1 kWh Zuschlag.
                        if stored_at is not None and now >= stored_at:
                            delta = device_energy.phys_value - stored_device.phys_value
                            elapsed_hours = (now - stored_at).total_seconds() / 3600
                            plausible_delta_limit = 10 * elapsed_hours + 1.0

                            # Ein negativer Wert deutet auf einen Geräte-Reset hin.
                            if 0 <= delta <= plausible_delta_limit:
                                initial = replace(
                                    stored, phys_value=stored.phys_value + delta
                                )

                    elif (
                        device_energy is not None
                        and device_energy.phys_value is not None
                        and stored_at is not None
                        and stored_at.tzinfo is not None
                        and now - stored_at > max_diff_time
                        and device_energy.phys_value - stored.phys_value
                        > energy_definition.max_energy_stored_diff
                    ):
                        # Wenn Differenz > 2kWh zwischen Gerät und Berechnung
                        # und Zeitstempel > polling * 4  (z.B. 80s),
                        # dann wird mit dem aktuellen Gerätewert initialisiert
                        # sonst wird der gespeicherte Wert genommen
                        seconds = int((now - stored_at).total_seconds())
                        _LOGGER.info(
                            "New initial value '%s': time delta (%02d:%02d:%02d) "
                            "and energy difference (%s kWh > %s kWh) too large: "
                            "%s kWh → %s kWh",
                            energy_definition.key,
                            seconds // 3600,
                            (seconds % 3600) // 60,
                            seconds % 60,
                            round(device_energy.phys_value - stored.phys_value, 2),
                            energy_definition.max_energy_stored_diff,
                            round(stored.phys_value, 2),
                            round(device_energy.phys_value, 2),
                        )
                        initial = device_energy

                if initial is not None and initial.phys_value is not None:
                    result[energy_definition.key] = replace(
                        initial,
                        key=energy_definition.key,
                        raw_value=None,
                    )
                continue

            # Die Energie auch dann beibehalten, wenn ein Leistungswert fehlt.
            # Sobald wieder zwei aufeinanderfolgende gültige Messwerte vorliegen,
            # wird die Energieberechnung fortgesetzt.
            result[energy_definition.key] = replace(last_energy)
            last_power = previous.data.get(energy_definition.integrated_power)
            current_power = result.get(energy_definition.integrated_power)

            if (
                previous.timestamp is None
                or last_power is None
                or current_power is None
                or last_power.phys_value is None
                or current_power.phys_value is None
            ):
                continue

            timediff = now - previous.timestamp
            if timediff <= timedelta(0):
                continue

            if timediff > max_diff_time:
                # Hier vielleicht auf den Gerätesensor wechseln,
                # falls das gap zu groß wird?
                _LOGGER.warning(
                    "Skipping energy integration because time delta is too large: %s",
                    timediff,
                )
                continue

            # Zeitdifferenz in Stunden berechnen
            timediff_hours = timediff.total_seconds() / 3_600
            # Trapezregel
            additional_energy = (
                (last_power.phys_value + current_power.phys_value)
                / 2
                * timediff_hours
                / 1_000
            )
            result[energy_definition.key].phys_value += additional_energy

        return result

    async def _async_update_data(self) -> dict[str, Any]:
        model = self._device_info.get("model")
        queries = get_register_ids(model)
        raw_data = await self.async_real_all_raw_pump_data(queries)

        if raw_data is None:
            raise UpdateFailed("Unable to retrieve data from Remko")

        decoded_values = self._decode_device_values(raw_data, model)
        now = dt_util.now()
        result = self._energy_calculation(decoded_values, now)

        self._last_snapshot = CoordinatorSnapshot(data=deepcopy(result), timestamp=now)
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
