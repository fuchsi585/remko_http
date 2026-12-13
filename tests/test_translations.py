"""Tests for translation key consistency."""

import json
from pathlib import Path
from typing import Any

import pytest

from custom_components.remko_http.const import (
    BUTTONS,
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
def test_invalid_host_error_is_translated_in_both_flows(language: str) -> None:
    """The error code returned by both forms must have a visible message."""
    source = _load_json(INTEGRATION_DIR / "strings.json")
    translation = _load_json(INTEGRATION_DIR / "translations" / f"{language}.json")

    for section in ("config", "options"):
        assert source[section]["error"]["invalid_host"]
        assert translation[section]["error"]["invalid_host"]


def test_entity_translation_keys_match_definitions() -> None:
    """Entity translation keys must match the configured entity definitions."""
    entity_translations = _load_json(INTEGRATION_DIR / "strings.json")["entity"]
    expected_keys = {
        "button": {definition.key for definition in BUTTONS},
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
