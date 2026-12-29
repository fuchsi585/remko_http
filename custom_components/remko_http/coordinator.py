"""Remko Coordinator."""

import asyncio
from copy import deepcopy
from dataclasses import replace
from datetime import datetime, timedelta
import logging
from typing import Any

from httpx import AsyncClient, HTTPError, InvalidURL, RequestError  # noqa: TID251

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import (
    ConfigEntryNotReady,
    HomeAssistantError,
    ServiceValidationError,
)
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.httpx_client import get_async_client
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

try:
    from homeassistant.helpers.update_coordinator import UpdateFailedUnreachable
except ImportError:
    UpdateFailedUnreachable = UpdateFailed
from homeassistant.util import dt as dt_util

from .api import RemkoResponseError, async_read_device_info, async_read_registers
from .const import (
    CONF_HOST,
    CONF_SCAN_INTERVAL,
    COOLING_ENABLED_KEY,
    DEFAULT_SCAN_INTERVAL,
    DEVICE_INFO_KEYS,
    DOMAIN,
    HTTP_SMT_ID,
    HTTP_TIMEOUT,
    SLEEP_TIME_AFTER_SET_REQ,
    STORAGE_KEYS,
    STORAGE_VERSION,
)
from .definitions import READABLE_REGISTERS, get_register_ids
from .energy import calculate_energy
from .messages import MESSAGE_SENSORS
from .models import RemkoMessageSensorDef, RemkoSelectDef, RemkoWritableDef
from .remko_enums import CoordinatorSnapshot, DeviceValue, ModelType, RemkoDataType
from .utils import (
    decode,
    encode,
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

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        """Set up polling, the heat pump endpoint, and storage for energy data."""
        self._polling = get_scan_interval(entry)
        self._firmware: str | None = None
        self._last_cooling_enabled: bool | None = None
        self.last_snapshot: CoordinatorSnapshot | None = None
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
        """Persist the latest energy snapshot under the storage lock."""

        async with self._storage_lock:
            if not self._storage_dirty:
                return

            if (snapshot := self.last_snapshot) is None:
                return

            storage_data = {
                "timestamp": snapshot.timestamp.isoformat(),
                **{
                    key: {
                        "key": value.key,
                        "phys_value": value.phys_value,
                        "raw_value": value.raw_value,
                    }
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
            self._storage_dirty = self.last_snapshot is not snapshot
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
                translation_domain=DOMAIN, translation_key="cannot_connect"
            ) from err

        if self._firmware is None:
            self._firmware = firmware

        self._device_info = {}
        for name, register_id in DEVICE_INFO_KEYS.items():
            raw_value = response.get(register_id)
            if name == "model":
                # REQ-MODEL-017: Bei fehlender Kennung Unknown Model verwenden.
                model = ModelType.from_hex(raw_value or "FF")
                # REQ-MODEL-001: Unbekannte Modellcodes bleiben in den
                # Geräteinformationen für die Diagnose nachvollziehbar.
                self._device_info[name] = (
                    model if model is not None else f"Status N/A: {raw_value}"
                )
                continue
            if raw_value:
                self._device_info[name] = raw_value

        if self._firmware and self._firmware != "unknown":
            self._device_info["sw_version"] = self._firmware

        _LOGGER.debug(
            "Detected model %s, firmware %s, polling interval %s seconds",
            self._device_info.get("model"),
            self._firmware,
            self._polling,
        )

    async def async_read_all_raw_pump_data(
        self, queries: list[int], chunk_size: int = 30
    ) -> dict[int, str] | None:
        """Read all requested register groups under the pump lock."""
        async with self._lock:
            return await self._async_read_all_raw_pump_data(queries, chunk_size)

    async def _async_read_all_raw_pump_data(
        self, queries: list[int], chunk_size: int = 30
    ) -> dict[int, str] | None:
        """Read register groups with the pump lock already held by the caller."""
        result = {}

        for start in range(0, len(queries), chunk_size):
            chunk = queries[start : start + chunk_size]
            response = await self._async_read_raw_pump_data(chunk, allow_empty=True)

            if response is None:
                return None

            result.update(
                (register_id, value) for register_id, value in response.items() if value
            )

        return result or None

    async def _async_read_raw_pump_data(
        self, queries: list[int], *, allow_empty: bool = False
    ) -> dict[int, str] | None:
        """Read one register group with the pump lock already held."""
        if not queries or not self._session:
            return None

        result, firmware = await async_read_registers(self._session, self._url, queries)

        if not result and not allow_empty:
            return None

        if result and self._firmware is None:
            self._firmware = firmware

        return result

    async def _async_write_raw_pump_data(
        self, remko_id: int, values: dict
    ) -> dict[str, str] | None:
        """Write one register with the pump lock already held."""
        if not self._session:
            return None

        payload = {"SMT_ID": HTTP_SMT_ID, "query_list": [remko_id], "values": values}
        try:
            response = await self._session.post(
                self._url, json=payload, timeout=HTTP_TIMEOUT
            )
            response.raise_for_status()
        except (HTTPError, InvalidURL):
            return None

        try:
            data = response.json()
        except ValueError:
            return None

        if not isinstance(data, dict):
            return None

        response_values = data.pop("values", {})
        if not isinstance(response_values, dict):
            return None

        data.update(response_values)
        return data

    def _decode_device_values(
        self, raw_data: dict[int, str], model: ModelType | str | None
    ) -> dict[str, DeviceValue]:
        """Decode the readable registers for the model from a single poll.

        The input maps protocol register IDs to hexadecimal strings. Decode
        independent registers before resolving state-dependent definitions so
        that, for example, the cooling flag from this poll selects the room
        climate mode register. Numeric values are scaled according to their
        definitions, and boolean values must decode to zero or one.

        Return a mapping from entity or internal register keys to DeviceValue
        objects. Skip unsupported registers, missing values and invalid numeric
        or boolean responses.
        """
        data: dict = {}

        # REQ-MODEL-010: Unabhängige Register zuerst dekodieren, damit die
        # abhängige Registerauswahl auf den Werten desselben Polls basiert.
        for definition in sorted(
            READABLE_REGISTERS,
            key=lambda definition: bool(definition.register_id_by_state),
        ):
            register_id = definition.resolve_register_id(model, data)

            if register_id is None:
                continue

            raw_value = raw_data.get(register_id)
            if not isinstance(raw_value, str) or not raw_value:
                continue

            physical_value = None
            if definition.option:
                physical_value = definition.option.from_hex(raw_value)
            elif definition.data_type:
                try:
                    decoded = decode(raw_value, definition.data_type)
                except ValueError as err:
                    _LOGGER.debug(
                        "Ignoring invalid register %s (%s): %r (%s)",
                        register_id,
                        definition.key,
                        raw_value,
                        err,
                    )
                    continue

                if definition.as_bool:
                    # REQ-CODEC-009: Ungültige Zahlen dürfen nicht als
                    # Wahrheitswerte interpretiert werden.
                    if decoded not in (0, 1):
                        _LOGGER.debug(
                            "Invalid boolean value %s for register %s",
                            decoded,
                            register_id,
                        )
                        continue
                    physical_value = bool(decoded)
                else:
                    physical_value = decoded * definition.scale_type.scale

            data[definition.key] = DeviceValue(
                definition.key, physical_value, raw_value
            )

        return data

    async def _async_get_messages(
        self, definition: RemkoMessageSensorDef
    ) -> tuple[tuple[int, ...], tuple[int, ...]] | None:
        """Return confirmed message IDs for a category with an active summary."""

        queries = [msg.register_id for msg in definition.messages]
        try:
            raw_data = await self._async_read_all_raw_pump_data(queries)
        except (HTTPError, InvalidURL, RemkoResponseError) as err:
            _LOGGER.debug("Unable to read %s: %s", definition.key, err)
            return None

        if raw_data is None:
            return None
        active_messages = []
        inactive_messages = []

        for msg_definition in definition.messages:
            register_id = msg_definition.register_id
            raw_msg = raw_data.get(register_id)

            if raw_msg is None or raw_msg == "":
                continue

            if not isinstance(raw_msg, str) or len(raw_msg) != 16:
                _LOGGER.debug("Invalid message register %s: %r", register_id, raw_msg)
                return None

            try:
                decode(raw_msg[:8], RemkoDataType.UINT32)
                message_id = decode(raw_msg[8:], RemkoDataType.UINT32)
            except ValueError as err:
                _LOGGER.debug("Invalid message register %s: %s", register_id, err)
                return None

            if message_id == register_id:
                active_messages.append(register_id)
            elif message_id == 0:
                inactive_messages.append(register_id)

        if not active_messages:
            _LOGGER.debug(
                "Active summary for %s but no active detail registers",
                definition.key,
            )
            return None

        return tuple(active_messages), tuple(inactive_messages)

    async def _async_update_data(self) -> dict[str, Any]:
        """Hold the pump lock until the poll result is ready for publication.

        Prevent an older poll from overwriting a verified write.
        """
        async with self._lock:
            return await self._async_update_data_locked()

    async def _async_update_data_locked(self) -> dict[str, Any]:
        """Read, decode and store the poll result with the pump lock held.

        Read all supported registers, calculate derived values, store the
        snapshot and log changes to the last valid cooling flag. Return the
        current decoded values for publication by Home Assistant. Raise an
        update failure if the HTTP response or decoded register data is unusable.
        """
        try:
            model = self._device_info.get("model")
            queries = get_register_ids(model)
            raw_data = await self._async_read_all_raw_pump_data(queries)
        except RequestError as err:
            raise UpdateFailedUnreachable(
                translation_domain=DOMAIN, translation_key="cannot_connect"
            ) from err
        except (HTTPError, InvalidURL, RemkoResponseError) as err:
            raise UpdateFailed(
                translation_domain=DOMAIN, translation_key="cannot_connect"
            ) from err

        if raw_data is None:
            raise UpdateFailed(
                translation_domain=DOMAIN, translation_key="cannot_connect"
            )

        decoded_values = self._decode_device_values(raw_data, model)
        if not decoded_values:
            raise UpdateFailed(
                translation_domain=DOMAIN, translation_key="cannot_connect"
            )
        _LOGGER.debug(
            "Received %d of %d requested registers, decoded %d entity values",
            len(raw_data),
            len(queries),
            len(decoded_values),
        )

        now = dt_util.now()
        result = calculate_energy(
            data=decoded_values,
            previous=self.last_snapshot,
            stored=self._last_stored_energies,
            now=now,
            polling_interval=self._polling,
        )

        for definition in MESSAGE_SENSORS:
            value = result.get(definition.key)
            if value is None:
                continue
            if value.phys_value == 1:
                messages = await self._async_get_messages(definition)
                if messages is None:
                    value.active_messages = None
                    value.inactive_messages = ()
                    value.phys_value = None
                else:
                    value.active_messages, value.inactive_messages = messages
                    value.phys_value = len(value.active_messages)
            elif value.phys_value == 0:
                value.active_messages = ()
                value.inactive_messages = tuple(
                    msg.register_id for msg in definition.messages
                )
                value.phys_value = 0
            else:
                value.active_messages = None
                value.inactive_messages = ()
                value.phys_value = None

            result[definition.key] = value

        self.last_snapshot = CoordinatorSnapshot(data=deepcopy(result), timestamp=now)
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

        # REQ-COORD-015: Nur Wechsel zwischen gültigen Kühlfreigaben loggen.
        # Fehlende oder ungültige Antworten dürfen den Vergleichswert nicht löschen.
        cooling_flag = result.get(COOLING_ENABLED_KEY)
        if cooling_flag is not None and isinstance(cooling_flag.phys_value, bool):
            if (
                self._last_cooling_enabled is not None
                and self._last_cooling_enabled != cooling_flag.phys_value
            ):
                _LOGGER.info(
                    "Cooling flag changed from %s to %s",
                    self._last_cooling_enabled,
                    cooling_flag.phys_value,
                )
            self._last_cooling_enabled = cooling_flag.phys_value

        return result

    async def async_write_to_pump(
        self,
        definition: RemkoWritableDef,
        phys_value: str | float,
        *,
        publish: bool = True,
    ) -> None:
        """Write the resolved register and optionally publish its verified value.

        Resolve the writable definition using the model and coordinator data
        after acquiring the pump lock. Encode phys_value as an enum option or
        a scaled number. Write the resolved ID and read the same ID back while
        holding the lock, so a concurrent poll cannot change the selected
        register or interleave with the verification.

        For example, a room climate mode write uses register 1088 when cooling
        is enabled and 1951 when it is disabled. Reject options that are not
        valid for the resolved register before sending any request. Publish the
        decoded value under the definition's read_key only if publish is True,
        the last update succeeded and coordinator data is present.

        Raise ServiceValidationError for an unsupported room climate option,
        or HomeAssistantError for an unresolved register, unsuccessful
        write, missing or invalid readback, or a mismatch with the written raw
        value. A successful call returns None, even with publication disabled.
        """
        async with self._lock:
            # REQ-MODEL-011: Ein wartender Schreibzugriff muss das Kühlflag
            # erst nach Abschluss des laufenden Polls auswerten.
            model = self._device_info.get("model")
            register_id = definition.resolve_register_id(model, self.data or {})
            if register_id is None:
                raise HomeAssistantError(
                    translation_domain=DOMAIN,
                    translation_key="register_unavailable",
                    translation_placeholders={
                        "key": definition.key,
                        "model": str(model),
                    },
                )

            # REQ-CTRL-029: Die Auswahl kann sich während des Wartens auf
            # die Sperre geändert haben. Erst jetzt den Modus validieren.
            if isinstance(
                definition, RemkoSelectDef
            ) and phys_value not in definition.options_for_register(register_id):
                raise ServiceValidationError(
                    translation_domain=DOMAIN,
                    translation_key="unsupported_room_climate_mode",
                    translation_placeholders={"hvac_mode": str(phys_value)},
                )

            if definition.option:
                raw_value = definition.option(phys_value).hex_value
            else:
                raw_value = encode(
                    int(round_number(phys_value) / definition.scale_type.scale),
                    definition.data_type,
                )

            values = {str(register_id): raw_value}

            _LOGGER.debug(
                "Writing %s (register %s): %s (raw: %s)",
                definition.key,
                register_id,
                phys_value,
                raw_value,
            )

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

            try:
                response = await self._async_read_raw_pump_data([register_id])
            except (HTTPError, InvalidURL, RemkoResponseError) as err:
                raise HomeAssistantError(
                    translation_domain=DOMAIN, translation_key="cannot_connect"
                ) from err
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
            _LOGGER.debug(
                "Verified %s (register %s): %s (raw: %s)",
                definition.key,
                register_id,
                decoded_value,
                response_data,
            )

            if publish and self.last_update_success and self.data is not None:
                response_value = DeviceValue(
                    key=definition.read_key,
                    phys_value=decoded_value,
                    raw_value=response_data,
                )
                self.data = {**self.data, definition.read_key: response_value}
                self.async_update_listeners()
