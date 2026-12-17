"""Tests for translation key consistency."""

import json
from pathlib import Path
from string import Formatter
from typing import Any

import pytest

from custom_components.remko_http.climate import ROOM_MODE_TO_HVAC_MODE
from custom_components.remko_http.const import (
    BUTTONS,
    CLIMATE_SENSORS,
    ENERGY_SENSORS,
    ENERGY_SENSORS_DEVICE_RAW,
    HOT_WATER_SENSORS,
    NUMBERS,
    SELECTORS,
    SENSORS,
)
from custom_components.remko_http.remko_enums import HeatPumpSubStatus, HotWaterReqState

INTEGRATION_DIR = Path(__file__).parents[1] / "custom_components" / "remko_http"
LANGUAGES = ("cs", "de", "en", "fr", "it", "nl")


def _load_json(path: Path) -> dict[str, Any]:
    """Load a JSON object from a translation file."""
    with path.open(encoding="utf-8") as file:
        return json.load(file)


def _leaf_keys(value: Any, prefix: tuple[str, ...] = ()) -> set[tuple[str, ...]]:
    """Return the paths to all translated leaf values."""
    if not isinstance(value, dict):
        return {prefix}

    return {
        leaf
        for key, child in value.items()
        for leaf in _leaf_keys(child, (*prefix, key))
    }


@pytest.mark.parametrize("language", LANGUAGES)
def test_translation_keys_match_strings(language: str) -> None:
    """Every language must have exactly the keys declared in strings.json."""
    source = _load_json(INTEGRATION_DIR / "strings.json")
    translation = _load_json(INTEGRATION_DIR / "translations" / f"{language}.json")

    assert _leaf_keys(translation) == _leaf_keys(source)


@pytest.mark.parametrize("language", LANGUAGES)
@pytest.mark.parametrize(
    ("section", "key"),
    [
        ("error", "invalid_host"),
        ("error", "invalid_connection"),
        ("error", "serial_number_mismatch"),
        ("abort", "reconfigure_successful"),
        ("abort", "reconfigure_serial_number_missing"),
        ("abort", "reconfigure_unchanged"),
        ("abort", "reconfigure_entry_missing"),
    ],
)
def test_config_flow_messages_are_translated(
    language: str, section: str, key: str
) -> None:
    """Setup and reconfiguration messages must be visible in every language."""
    source = _load_json(INTEGRATION_DIR / "strings.json")["config"]
    translation = _load_json(INTEGRATION_DIR / "translations" / f"{language}.json")[
        "config"
    ]

    assert source[section][key].strip()
    assert translation[section][key].strip()


@pytest.mark.parametrize("language", LANGUAGES)
def test_invalid_diagnostic_ids_error_is_translated(language: str) -> None:
    """Show a localized error for invalid diagnostic IDs."""
    source = _load_json(INTEGRATION_DIR / "strings.json")["options"]
    translation = _load_json(INTEGRATION_DIR / "translations" / f"{language}.json")[
        "options"
    ]

    assert source["error"]["invalid_diagnostic_ids"].strip()
    assert translation["error"]["invalid_diagnostic_ids"].strip()


@pytest.mark.parametrize("language", LANGUAGES)
def test_exception_messages_are_translated(language: str) -> None:
    """Every exception message must have the placeholders used by the integration."""
    expected_placeholders = {
        "cannot_connect": set(),
        "write_failed": {"register_id", "key"},
        "readback_missing": {"register_id"},
        "readback_invalid": {"register_id", "value"},
        "readback_mismatch": {"key", "register_id", "requested", "actual"},
        "unsupported_room_climate_mode": {"hvac_mode"},
    }
    source = _load_json(INTEGRATION_DIR / "strings.json")["exceptions"]
    translation = _load_json(INTEGRATION_DIR / "translations" / f"{language}.json")[
        "exceptions"
    ]

    assert source.keys() == translation.keys() == expected_placeholders.keys()
    for key, placeholders in expected_placeholders.items():
        for messages in (source, translation):
            message = messages[key]["message"]
            assert message.strip()
            assert {
                field
                for _, field, _, _ in Formatter().parse(message)
                if field is not None
            } == placeholders


def test_entity_translation_keys_match_definitions() -> None:
    """Entity translation keys must match the configured entity definitions."""
    entity_translations = _load_json(INTEGRATION_DIR / "strings.json")["entity"]
    expected_keys = {
        "button": {definition.key for definition in BUTTONS},
        "climate": {definition.key for definition in CLIMATE_SENSORS},
        "number": {definition.key for definition in NUMBERS},
        "select": {definition.key for definition in SELECTORS},
        "sensor": {
            definition.key
            for definition in (
                *SENSORS,
                *ENERGY_SENSORS,
                *ENERGY_SENSORS_DEVICE_RAW,
            )
        },
        "water_heater": {definition.key for definition in HOT_WATER_SENSORS},
    }

    assert {
        platform: set(translations)
        for platform, translations in entity_translations.items()
    } == expected_keys


@pytest.mark.parametrize("language", LANGUAGES)
def test_heat_pump_operating_state_translations_are_complete(language: str) -> None:
    """Every heat-pump operating state must have a label in each language."""
    expected_states = {member.value for member in HeatPumpSubStatus}
    expected_names = {"de": "WP: Betriebszustand", "en": "HP: Operating state"}

    source = _load_json(INTEGRATION_DIR / "strings.json")["entity"]["sensor"][
        "heat_pump_sub_status"
    ]
    translation = _load_json(INTEGRATION_DIR / "translations" / f"{language}.json")[
        "entity"
    ]["sensor"]["heat_pump_sub_status"]

    assert source["name"] == expected_names["en"]
    assert set(source["state"]) == expected_states
    assert set(translation["state"]) == expected_states
    for state, label in translation["state"].items():
        assert label.strip(), state

    if language in expected_names:
        assert translation["name"] == expected_names[language]


@pytest.mark.parametrize("language", LANGUAGES)
def test_water_heater_state_translations_are_complete(language: str) -> None:
    """Every warm water request state has a visible label in each language."""
    translation = _load_json(INTEGRATION_DIR / "translations" / f"{language}.json")[
        "entity"
    ]["water_heater"]["hot_water"]

    assert translation["name"].strip()
    assert set(translation["state"]) == {state.value for state in HotWaterReqState}
    assert all(label.strip() for label in translation["state"].values())


@pytest.mark.parametrize("language", LANGUAGES)
def test_room_climate_translations_match_the_mode_selector(language: str) -> None:
    """Use the same labels for the four modes in both climate controls."""
    entities = _load_json(INTEGRATION_DIR / "translations" / f"{language}.json")[
        "entity"
    ]
    climate = entities["climate"]["room_temp"]
    selector_states = entities["select"]["set_room_climate_mode"]["state"]

    assert climate["state"] == {
        hvac_mode.value: selector_states[room_mode.value]
        for room_mode, hvac_mode in ROOM_MODE_TO_HVAC_MODE.items()
    }
    for attribute in ("current_temperature", "temperature"):
        assert climate["state_attributes"][attribute]["name"].strip()
