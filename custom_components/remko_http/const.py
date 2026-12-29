"""General constants for the REMKO heat pump integration."""

from typing import Final

CONF_HOST: Final = "host"
CONF_SCAN_INTERVAL: Final = "scan_interval"
CONF_DIAGNOSTIC_IDS: Final = "diagnostic_ids"
COOLING_ENABLED_KEY: Final = "cooling_enabled"

DOMAIN: Final = "remko_http"
DEFAULT_SCAN_INTERVAL: Final = 20  # seconds
SLEEP_TIME_AFTER_SET_REQ: Final = 0.4

HTTP_SMT_ID: Final = "0" * 16
HTTP_REQ_SERIAL_NUMBER: Final = 5700
HTTP_TIMEOUT: Final = 15
MAX_DIFF_TIME_ENERGY_FACTOR: Final = 4  # scan_intervall * MAX_DIFF_TIME_ENERGY_FACTOR
STORAGE_VERSION: Final = 1
STORAGE_KEYS: tuple[str, ...] = ("energy_electrical", "energy_electrical_raw")

DEVICE_INFO_KEYS: dict[str, int] = {
    "model": 5198,
    "serial_number": HTTP_REQ_SERIAL_NUMBER,
}
