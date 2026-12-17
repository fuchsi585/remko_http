"""Pytest configuration for tests without a Home Assistant installation."""

from datetime import UTC
from enum import StrEnum
from importlib.util import find_spec
import sys
import types

# The stubs skip Home Assistant's startup, where it installs this alias.
# The 2024.6 compatibility job provides only voluptuous.
if find_spec("probatio") is not None:
    from probatio.compat import install_as_voluptuous

    install_as_voluptuous()

import voluptuous as vol  # noqa: E402, TID251

# ---------------------------------------------------------------------------
# Home Assistant stubs
# ---------------------------------------------------------------------------

homeassistant = types.ModuleType("homeassistant")
homeassistant.__path__ = []

homeassistant_const = types.ModuleType("homeassistant.const")


class Platform:
    """Minimal Home Assistant Platform stub."""

    BUTTON = "button"
    CLIMATE = "climate"
    NUMBER = "number"
    SELECT = "select"
    SENSOR = "sensor"
    WATER_HEATER = "water_heater"


class UnitOfEnergy:
    """Stub the energy unit used by the integration."""

    KILO_WATT_HOUR = "kWh"


class UnitOfElectricCurrent:
    """Stub the unit for electric current readings."""

    AMPERE = "A"


class UnitOfElectricPotential:
    """Stub the unit for voltage readings."""

    VOLT = "V"


class UnitOfPower:
    """Stub the unit for power readings."""

    WATT = "W"


class UnitOfPressure:
    """Stub the unit for pressure readings."""

    BAR = "bar"


class UnitOfRatio:
    """Stub the percentage unit used by ratio sensors."""

    PERCENTAGE = "%"


class UnitOfTemperature:
    """Stub the temperature units used by the integration."""

    CELSIUS = "°C"
    KELVIN = "K"


class UnitOfTime:
    """Stub the units used by duration sensors."""

    HOURS = "h"
    MINUTES = "min"


homeassistant_const.ATTR_TEMPERATURE = "temperature"
homeassistant_const.Platform = Platform
homeassistant_const.UnitOfElectricCurrent = UnitOfElectricCurrent
homeassistant_const.UnitOfElectricPotential = UnitOfElectricPotential
homeassistant_const.UnitOfEnergy = UnitOfEnergy
homeassistant_const.UnitOfPower = UnitOfPower
homeassistant_const.UnitOfPressure = UnitOfPressure
homeassistant_const.UnitOfRatio = UnitOfRatio
homeassistant_const.UnitOfTemperature = UnitOfTemperature
homeassistant_const.UnitOfTime = UnitOfTime

homeassistant_core = types.ModuleType("homeassistant.core")


class HomeAssistant:
    """Minimal Home Assistant stub."""


homeassistant_core.HomeAssistant = HomeAssistant
homeassistant_core.callback = lambda func: func

homeassistant_config_entries = types.ModuleType("homeassistant.config_entries")


class ConfigEntry:
    """Minimal ConfigEntry stub."""

    data: dict = {}
    options: dict = {}


homeassistant_config_entries.ConfigEntry = ConfigEntry


class ConfigFlow:
    """Minimal config-flow base class."""

    def __init_subclass__(cls, **kwargs):
        """Allow test config flows to declare a Home Assistant domain."""
        return super().__init_subclass__()


class OptionsFlow:
    """Minimal options-flow base class."""


homeassistant_config_entries.ConfigFlow = ConfigFlow
homeassistant_config_entries.OptionsFlow = OptionsFlow

homeassistant_exceptions = types.ModuleType("homeassistant.exceptions")


class HomeAssistantError(Exception):
    """Minimal HomeAssistantError stub."""

    def __init__(
        self,
        *args: object,
        translation_domain: str | None = None,
        translation_key: str | None = None,
        translation_placeholders: dict[str, str] | None = None,
    ) -> None:
        """Store translation metadata supplied by the integration."""
        if not args and translation_domain and translation_key:
            args = (translation_key,)
        super().__init__(*args)
        self.translation_domain = translation_domain
        self.translation_key = translation_key
        self.translation_placeholders = translation_placeholders


class ConfigEntryNotReady(HomeAssistantError):
    """Minimal ConfigEntryNotReady stub."""


class ServiceValidationError(HomeAssistantError):
    """Minimal ServiceValidationError stub."""


homeassistant_exceptions.HomeAssistantError = HomeAssistantError
homeassistant_exceptions.ConfigEntryNotReady = ConfigEntryNotReady
homeassistant_exceptions.ServiceValidationError = ServiceValidationError

# ---------------------------------------------------------------------------
# Home Assistant sensor component stub
# ---------------------------------------------------------------------------

homeassistant_components = types.ModuleType("homeassistant.components")
homeassistant_components.__path__ = []

homeassistant_sensor = types.ModuleType("homeassistant.components.sensor")


class EntityCategory:
    """Minimal Home Assistant EntityCategory stub."""

    CONFIG = "config"
    DIAGNOSTIC = "diagnostic"


class SensorDeviceClass:
    """Minimal Home Assistant SensorDeviceClass stub."""

    TEMPERATURE = "temperature"
    TEMPERATURE_DELTA = "temperature_delta"
    HUMIDITY = "humidity"
    POWER = "power"
    PRESSURE = "pressure"
    ENERGY = "energy"
    DURATION = "duration"
    ENUM = "enum"
    CURRENT = "current"
    VOLTAGE = "voltage"


class SensorStateClass:
    """Minimal Home Assistant SensorStateClass stub."""

    MEASUREMENT = "measurement"
    TOTAL = "total"
    TOTAL_INCREASING = "total_increasing"


homeassistant_const.EntityCategory = EntityCategory
homeassistant_sensor.SensorDeviceClass = SensorDeviceClass
homeassistant_sensor.SensorStateClass = SensorStateClass

# ---------------------------------------------------------------------------
# Home Assistant helpers stubs
# ---------------------------------------------------------------------------

homeassistant_helpers = types.ModuleType("homeassistant.helpers")
homeassistant_helpers.__path__ = []

homeassistant_update_coordinator = types.ModuleType(
    "homeassistant.helpers.update_coordinator"
)


class DataUpdateCoordinator:
    """Minimal DataUpdateCoordinator stub."""

    def __init__(
        self,
        hass=None,
        logger=None,
        name=None,
        update_interval=None,
        **kwargs,
    ) -> None:
        """Record coordinator settings and initialize the stub's update state."""
        self.hass = hass
        self.logger = logger
        self.name = name
        self.update_interval = update_interval
        self.data = None
        self.last_update_success = True

    async def async_shutdown(self) -> None:
        """Shut down the coordinator."""

    def async_set_updated_data(self, data) -> None:
        """Store updated data."""
        self.data = data


class UpdateFailed(Exception):
    """Minimal UpdateFailed stub."""


homeassistant_update_coordinator.DataUpdateCoordinator = DataUpdateCoordinator
homeassistant_update_coordinator.UpdateFailed = UpdateFailed


class CoordinatorEntity:
    """Minimal coordinator-backed entity."""

    @classmethod
    def __class_getitem__(cls, item):
        """Allow the stub to be subscripted as a generic base class."""
        return cls

    def __init__(self, coordinator) -> None:
        """Attach the supplied coordinator to the entity stub."""
        self.coordinator = coordinator

    @property
    def available(self) -> bool:
        """Mirror the outcome of the coordinator's last update."""
        return self.coordinator.last_update_success


homeassistant_update_coordinator.CoordinatorEntity = CoordinatorEntity

homeassistant_httpx_client = types.ModuleType("homeassistant.helpers.httpx_client")


def get_async_client(*args: object, **kwargs: object) -> None:
    """Return None until a test supplies an HTTP client."""


homeassistant_httpx_client.get_async_client = get_async_client

homeassistant_selector = types.ModuleType("homeassistant.helpers.selector")


class TextSelector:
    """Validate the string expected by Home Assistant's text selector."""

    def __call__(self, value: str) -> str:
        """Validate a text field."""
        return vol.Schema(str)(value)


homeassistant_selector.TextSelector = TextSelector

homeassistant_event = types.ModuleType("homeassistant.helpers.event")


def async_track_time_interval(*args, **kwargs):
    """Return a no-op unsubscribe callback."""
    return lambda: None


homeassistant_event.async_track_time_interval = async_track_time_interval

homeassistant_storage = types.ModuleType("homeassistant.helpers.storage")


class Store:
    """Minimal Home Assistant Store stub."""

    def __init__(self, *args, **kwargs) -> None:
        """Initialize an empty in-memory store."""
        self.data = None

    async def async_load(self):
        """Load stored data."""
        return self.data

    async def async_save(self, data) -> None:
        """Save stored data."""
        self.data = data


homeassistant_storage.Store = Store

homeassistant_device_registry = types.ModuleType(
    "homeassistant.helpers.device_registry"
)
homeassistant_device_registry.DeviceInfo = dict

homeassistant_entity_platform = types.ModuleType(
    "homeassistant.helpers.entity_platform"
)
homeassistant_entity_platform.AddEntitiesCallback = object

homeassistant_number = types.ModuleType("homeassistant.components.number")
homeassistant_number.NumberEntity = type("NumberEntity", (), {})
homeassistant_number.NumberMode = types.SimpleNamespace(BOX="box")

homeassistant_select = types.ModuleType("homeassistant.components.select")
homeassistant_select.SelectEntity = type("SelectEntity", (), {})

homeassistant_button = types.ModuleType("homeassistant.components.button")
homeassistant_button.ButtonEntity = type("ButtonEntity", (), {})


class TemperatureControlEntity:
    """Temperature attributes shared by the climate and water heater stubs."""

    @property
    def min_temp(self) -> float:
        """Return the configured minimum temperature."""
        return self._attr_min_temp

    @property
    def max_temp(self) -> float:
        """Return the configured maximum temperature."""
        return self._attr_max_temp

    @property
    def native_temperature_unit(self) -> str:
        """Return the configured native temperature unit."""
        return self._attr_native_temperature_unit

    @property
    def target_temperature_step(self) -> float:
        """Return the configured setpoint increment."""
        return self._attr_target_temperature_step


homeassistant_water_heater = types.ModuleType("homeassistant.components.water_heater")
homeassistant_water_heater.WaterHeaterEntity = TemperatureControlEntity
homeassistant_water_heater.WaterHeaterEntityFeature = types.SimpleNamespace(
    TARGET_TEMPERATURE=1
)


class HVACMode(StrEnum):
    """Stub the HVAC modes used by the climate tests."""

    AUTO = "auto"
    HEAT = "heat"
    OFF = "off"
    COOL = "cool"
    DRY = "dry"


class ClimateEntity(TemperatureControlEntity):
    """Minimal climate entity stub."""

    @property
    def hvac_modes(self) -> list[HVACMode]:
        """Return the configured list of available HVAC modes."""
        return self._attr_hvac_modes

    @property
    def supported_features(self) -> int:
        """Return the configured climate feature flags."""
        return self._attr_supported_features


homeassistant_climate = types.ModuleType("homeassistant.components.climate")
homeassistant_climate.ATTR_HVAC_MODE = "hvac_mode"
homeassistant_climate.ClimateEntity = ClimateEntity
homeassistant_climate.ClimateEntityFeature = types.SimpleNamespace(TARGET_TEMPERATURE=1)
homeassistant_climate.HVACMode = HVACMode

homeassistant_sensor.SensorEntity = type("SensorEntity", (), {})

homeassistant_data_entry_flow = types.ModuleType("homeassistant.data_entry_flow")
homeassistant_data_entry_flow.FlowResult = dict

homeassistant_util = types.ModuleType("homeassistant.util")
homeassistant_dt = types.ModuleType("homeassistant.util.dt")


def now():
    """Return the current datetime."""
    from datetime import datetime

    return datetime.now(UTC)


homeassistant_dt.now = now
homeassistant_util.dt = homeassistant_dt

# ---------------------------------------------------------------------------
# httpx stub
# ---------------------------------------------------------------------------

httpx = types.ModuleType("httpx")


class AsyncClient:
    """Minimal httpx AsyncClient placeholder."""


class HTTPError(Exception):
    """Minimal httpx HTTPError stub."""


class HTTPStatusError(HTTPError):
    """Minimal httpx HTTPStatusError stub."""


class RequestError(HTTPError):
    """Minimal httpx RequestError stub."""


class InvalidURL(Exception):
    """Minimal httpx InvalidURL stub."""


httpx.AsyncClient = AsyncClient
httpx.HTTPError = HTTPError
httpx.HTTPStatusError = HTTPStatusError
httpx.RequestError = RequestError
httpx.InvalidURL = InvalidURL

# Register stubs before importing the integration.
sys.modules["homeassistant"] = homeassistant
sys.modules["homeassistant.const"] = homeassistant_const
sys.modules["homeassistant.core"] = homeassistant_core
sys.modules["homeassistant.components"] = homeassistant_components
sys.modules["homeassistant.components.climate"] = homeassistant_climate
sys.modules["homeassistant.components.sensor"] = homeassistant_sensor
sys.modules["homeassistant.components.number"] = homeassistant_number
sys.modules["homeassistant.components.select"] = homeassistant_select
sys.modules["homeassistant.components.button"] = homeassistant_button
sys.modules["homeassistant.components.water_heater"] = homeassistant_water_heater
sys.modules["homeassistant.config_entries"] = homeassistant_config_entries
sys.modules["homeassistant.data_entry_flow"] = homeassistant_data_entry_flow
sys.modules["homeassistant.exceptions"] = homeassistant_exceptions
sys.modules["homeassistant.helpers"] = homeassistant_helpers
sys.modules["homeassistant.helpers.update_coordinator"] = (
    homeassistant_update_coordinator
)
sys.modules["homeassistant.helpers.httpx_client"] = homeassistant_httpx_client
sys.modules["homeassistant.helpers.selector"] = homeassistant_selector
sys.modules["homeassistant.helpers.event"] = homeassistant_event
sys.modules["homeassistant.helpers.storage"] = homeassistant_storage
sys.modules["homeassistant.helpers.device_registry"] = homeassistant_device_registry
sys.modules["homeassistant.helpers.entity_platform"] = homeassistant_entity_platform
sys.modules["homeassistant.util"] = homeassistant_util
sys.modules["homeassistant.util.dt"] = homeassistant_dt
sys.modules["httpx"] = httpx

# Diagnostics redaction is supplied by Home Assistant in production.
homeassistant_diagnostics = types.ModuleType("homeassistant.components.diagnostics")
homeassistant_diagnostics.async_redact_data = lambda data, keys: data
sys.modules["homeassistant.components.diagnostics"] = homeassistant_diagnostics
