"""Consistency tests for translations and placeholders."""

import json
from pathlib import Path
from string import Formatter
from typing import Any

import pytest

from custom_components.remko_http.climate import ROOM_MODE_TO_HVAC_MODE
from custom_components.remko_http.definitions import (
    BUTTONS,
    CALCULATED_ENERGY_SENSORS,
    CLIMATE_SENSORS,
    ENERGY_SENSORS,
    HOT_WATER_SENSORS,
    NUMBERS,
    SELECTORS,
    SENSORS,
)
from custom_components.remko_http.messages import MESSAGE_SENSORS
from custom_components.remko_http.remko_enums import HeatPumpSubStatus, HotWaterReqState

INTEGRATION_DIR = Path(__file__).parents[2] / "custom_components" / "remko_http"
LANGUAGES = ("cs", "de", "en", "fr", "it", "nl")


def _load_json(path: Path) -> dict[str, Any]:
    """Lade eine Übersetzungsdatei als JSON-Objekt."""
    with path.open(encoding="utf-8") as file:
        return json.load(file)


def _leaf_keys(value: Any, prefix: tuple[str, ...] = ()) -> set[tuple[str, ...]]:
    """Ermittle die Pfade sämtlicher übersetzter Werte."""
    if not isinstance(value, dict):
        return {prefix}

    return {
        leaf
        for key, child in value.items()
        for leaf in _leaf_keys(child, (*prefix, key))
    }


@pytest.mark.requirement("REQ-I18N-001", "REQ-I18N-002")
@pytest.mark.parametrize("language", LANGUAGES)
def test_translation_keys_match_strings(language: str) -> None:
    """Check that translation keys are identical across all languages."""
    source = _load_json(INTEGRATION_DIR / "strings.json")
    translation = _load_json(INTEGRATION_DIR / "translations" / f"{language}.json")

    assert _leaf_keys(translation) == _leaf_keys(source)


@pytest.mark.requirement("REQ-I18N-005")
@pytest.mark.parametrize("language", ["strings", *LANGUAGES])
def test_extra_state_attribute_translations(language: str) -> None:
    """Check attribute names for every REMKO entity in each language."""
    path = (
        INTEGRATION_DIR / "strings.json"
        if language == "strings"
        else INTEGRATION_DIR / "translations" / f"{language}.json"
    )
    labels = {
        "strings": ("REMKO register", "Raw value", "Active messages"),
        "en": ("REMKO register", "Raw value", "Active messages"),
        "de": ("REMKO-Register", "Rohwert", "Aktive Meldungen"),
        "cs": ("Registr REMKO", "Surová hodnota", "Aktivní zprávy"),
        "fr": ("Registre REMKO", "Valeur brute", "Messages actifs"),
        "it": ("Registro REMKO", "Valore grezzo", "Messaggi attivi"),
        "nl": ("REMKO-register", "Ruwe waarde", "Actieve meldingen"),
    }
    register, raw, active = labels[language]
    entities = _load_json(path)["entity"]
    message_keys = {definition.key for definition in MESSAGE_SENSORS}

    for domain in ("button", "sensor", "number", "select"):
        for key, entity in entities[domain].items():
            expected = {"register_id": register, "raw_value": raw}
            if domain == "sensor" and key in message_keys:
                expected["active_messages"] = active
            attributes = entity.get("state_attributes", {})
            for attribute, name in expected.items():
                assert attributes.get(attribute, {}).get("name") == name, (
                    language,
                    domain,
                    key,
                    attribute,
                )


@pytest.mark.requirement("REQ-I18N-003")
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
    """Check setup and reconfiguration messages in all languages."""
    source = _load_json(INTEGRATION_DIR / "strings.json")["config"]
    translation = _load_json(INTEGRATION_DIR / "translations" / f"{language}.json")[
        "config"
    ]

    assert source[section][key].strip()
    assert translation[section][key].strip()


@pytest.mark.requirement("REQ-I18N-009")
@pytest.mark.parametrize("language", LANGUAGES)
def test_invalid_diagnostic_ids_error_is_translated(language: str) -> None:
    """Check the invalid diagnostic ID error message in every language."""
    source = _load_json(INTEGRATION_DIR / "strings.json")["options"]
    translation = _load_json(INTEGRATION_DIR / "translations" / f"{language}.json")[
        "options"
    ]

    assert source["error"]["invalid_diagnostic_ids"].strip()
    assert translation["error"]["invalid_diagnostic_ids"].strip()


@pytest.mark.requirement("REQ-I18N-004")
@pytest.mark.parametrize("language", LANGUAGES)
def test_exception_messages_are_translated(language: str) -> None:
    """Check placeholders in all translated exception messages."""
    expected_placeholders = {
        "cannot_connect": set(),
        "register_unavailable": {"key", "model"},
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


@pytest.mark.requirement("REQ-I18N-002")
def test_entity_translation_keys_match_definitions() -> None:
    """Compare entity translation keys with the entity definitions."""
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
                *CALCULATED_ENERGY_SENSORS,
                *ENERGY_SENSORS,
                *MESSAGE_SENSORS,
            )
        },
        "water_heater": {definition.key for definition in HOT_WATER_SENSORS},
    }

    assert {
        platform: set(translations)
        for platform, translations in entity_translations.items()
    } == expected_keys


@pytest.mark.requirement("REQ-I18N-007")
@pytest.mark.parametrize("language", LANGUAGES)
def test_heat_pump_operating_state_translations_are_complete(language: str) -> None:
    """Check translations for every heat pump operating state."""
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


@pytest.mark.requirement("REQ-I18N-010")
@pytest.mark.parametrize("language", LANGUAGES)
def test_water_heater_state_translations_are_complete(language: str) -> None:
    """Check translations for every hot water request state."""
    translation = _load_json(INTEGRATION_DIR / "translations" / f"{language}.json")[
        "entity"
    ]["water_heater"]["hot_water"]

    assert translation["name"].strip()
    assert set(translation["state"]) == {state.value for state in HotWaterReqState}
    assert all(label.strip() for label in translation["state"].values())


@pytest.mark.requirement("REQ-I18N-008", "REQ-I18N-011")
@pytest.mark.parametrize("language", LANGUAGES)
def test_room_climate_translations_match_the_mode_selector(language: str) -> None:
    """Check that both room climate entities use the same mode labels."""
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


@pytest.mark.requirement("REQ-I18N-006")
@pytest.mark.parametrize("language", LANGUAGES)
def test_message_translations_are_complete(language: str) -> None:
    """Check that message translations match across the three entities."""
    translations = _load_json(INTEGRATION_DIR / "translations" / f"{language}.json")[
        "common"
    ]

    for definition in MESSAGE_SENSORS:
        for message in definition.messages:
            assert translations[message.translation_key].strip()
