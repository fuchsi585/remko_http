"""Konsistenztests für die REMKO-Registerdefinitionen und Konstanten."""

from collections import defaultdict

import pytest

from custom_components.remko_http.const import (
    CONF_HOST,
    CONF_SCAN_INTERVAL,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    HTTP_REQ_SERIAL_NUMBER,
    SLEEP_TIME_AFTER_SET_REQ,
)
from custom_components.remko_http.definitions import (
    BUTTONS,
    ENERGY_SENSORS,
    ENERGY_SENSORS_DEVICE_RAW,
    NUMBERS,
    SELECTORS,
    SENSORS,
    get_register_ids,
)
from custom_components.remko_http.messages import MESSAGE_SENSORS
from custom_components.remko_http.remko_enums import (
    CirculationDemandState,
    HeatingCircuitStatus,
    HeatPumpLockSignal,
    HeatPumpMode,
    HeatPumpStatus,
    HeatPumpSubStatus,
    IndexedStrEnum,
    ModelType,
    RemkoDataType,
    ScaleType,
)
from custom_components.remko_http.utils import decode, encode

ALL_DEFINITIONS = (
    *BUTTONS,
    *SELECTORS,
    *SENSORS,
    *NUMBERS,
    *ENERGY_SENSORS,
    *ENERGY_SENSORS_DEVICE_RAW,
    *MESSAGE_SENSORS,
)
READ_DEFINITIONS = (*BUTTONS, *SENSORS, *ENERGY_SENSORS_DEVICE_RAW)
MODEL_CASES = [
    *(pytest.param(model, id=model.name) for model in ModelType),
    pytest.param("Status N/A: AB", id="unknown"),
    pytest.param(None, id="missing"),
]


def test_constants() -> None:
    """Prüfe die festen Werte der Integration."""
    assert CONF_HOST == "host"
    assert CONF_SCAN_INTERVAL == "scan_interval"
    assert DOMAIN == "remko_http"
    assert DEFAULT_SCAN_INTERVAL == 20
    assert SLEEP_TIME_AFTER_SET_REQ == 0.4
    assert HTTP_REQ_SERIAL_NUMBER == 5700


def test_all_protocol_data_types() -> None:
    """Prüfe die Bytebreite und das Vorzeichen aller Protokolldatentypen."""
    assert {
        data_type: (data_type.response_size, data_type.signed)
        for data_type in RemkoDataType
    } == {
        RemkoDataType.UINT8: (1, False),
        RemkoDataType.INT8: (1, True),
        RemkoDataType.UINT16: (2, False),
        RemkoDataType.INT16: (2, True),
        RemkoDataType.UINT32: (4, False),
        RemkoDataType.INT32: (4, True),
    }


@pytest.mark.parametrize(
    "data_type", list(RemkoDataType), ids=lambda data_type: data_type.name
)
def test_all_protocol_data_types_round_trip(data_type: RemkoDataType) -> None:
    """Prüfe die Kodierung und Dekodierung an den Grenzen jedes Datentyps."""
    bits = data_type.response_size * 8
    minimum = -(2 ** (bits - 1)) if data_type.signed else 0
    maximum = 2 ** (bits - int(data_type.signed)) - 1
    for value in (minimum, 0, maximum):
        assert decode(encode(value, data_type), data_type) == value


def test_all_scaling_factors() -> None:
    """Prüfe die Skalierungsfaktoren für physikalische Messwerte."""
    assert {scale_type: scale_type.scale for scale_type in ScaleType} == {
        ScaleType.DEFAULT: 1,
        ScaleType.TENTH: 0.1,
        ScaleType.HUNDREDTH: 0.01,
        ScaleType.TEN_THOUSANDTH: 0.0001,
        ScaleType.TEMPERATURE: 0.1,
        ScaleType.POWER: 100,
    }


def test_entity_keys_are_unique() -> None:
    """Stelle eindeutige Entitätsschlüssel über alle Plattformen sicher."""
    keys = [definition.key for definition in ALL_DEFINITIONS]
    assert len(keys) == len(set(keys))


def test_configured_register_ids_are_valid() -> None:
    """Prüfe Standard- und Modellregister einschließlich inaktiver Definitionen."""
    register_ids = [definition.register_id for definition in ALL_DEFINITIONS]
    for definition in ALL_DEFINITIONS:
        register_ids.extend(definition.register_id_by_model.values())

    assert all(
        type(register_id) is int and 0 < register_id <= 0xFFFF
        for register_id in register_ids
    )


@pytest.mark.parametrize("model", MODEL_CASES)
def test_register_ids_are_complete(model: ModelType | str | None) -> None:
    """Prüfe die vollständige und eindeutige Registerliste des jeweiligen Modells."""
    expected_ids = {
        register_id
        for definition in ALL_DEFINITIONS
        if (register_id := definition.get_register_id_for_model(model)) is not None
    }
    assert get_register_ids(model) == sorted(expected_ids)


def test_shared_http_ids_have_consistent_decoders() -> None:
    """Stelle übereinstimmende Datentypen und Skalierung gemeinsamer Register sicher."""
    definitions_by_id = defaultdict(list)
    for definition in ALL_DEFINITIONS:
        register_ids = {definition.register_id}
        register_ids.update(definition.register_id_by_model.values())
        for register_id in register_ids:
            definitions_by_id[register_id].append(definition)

    for definitions in definitions_by_id.values():
        options = {definition.option for definition in definitions if definition.option}
        data_types = {
            definition.data_type
            for definition in definitions
            if definition.data_type is not None
        }
        scales = {definition.scale_type for definition in definitions}
        assert len(options) <= 1
        assert len(data_types) <= 1
        assert len(scales) <= 1


@pytest.mark.parametrize("model", MODEL_CASES)
def test_read_keys_and_button_availability_are_valid(
    model: ModelType | str | None,
) -> None:
    """Prüfe die Übereinstimmung der Lese- und Schreibregister je Modell."""
    readable_by_key = {definition.key: definition for definition in READ_DEFINITIONS}

    for definition in (*BUTTONS, *SELECTORS, *NUMBERS):
        assert definition.read_key in readable_by_key
        register_id = definition.get_register_id_for_model(model)
        if register_id is not None:
            assert register_id == readable_by_key[
                definition.read_key
            ].get_register_id_for_model(model)

    for definition in BUTTONS:
        assert definition.availability is None or callable(definition.availability)


def test_number_ranges_are_valid_and_encodable() -> None:
    """Prüfe Grenzen und Schrittweiten anhand der Registerkodierung."""
    for definition in NUMBERS:
        assert definition.min_value < definition.max_value
        assert definition.step > 0
        assert (definition.max_value - definition.min_value) % definition.step == 0
        for value in (definition.min_value, definition.max_value):
            raw_value = int(value / definition.scale_type.scale)
            assert (
                decode(encode(raw_value, definition.data_type), definition.data_type)
                == raw_value
            )


def test_read_definitions_have_a_decoder() -> None:
    """Prüfe für jede abgefragte Entität die Enum- oder numerische Dekodierung."""
    for definition in READ_DEFINITIONS:
        if definition.option is not None:
            assert callable(getattr(definition.option, "from_hex", None))
            assert definition.data_type is not None
        else:
            assert definition.data_type is not None
            assert definition.scale_type is not None


def test_enum_decoders_round_trip() -> None:
    """Prüfe die Hin- und Rückumwandlung der konfigurierten Enum-Werte."""
    enum_types = {
        definition.option for definition in ALL_DEFINITIONS if definition.option
    }
    enum_types.add(ModelType)

    for enum_type in enum_types:
        for member in enum_type:
            assert isinstance(member.value, str)
            assert enum_type(member.value) is member
            assert member.hex_value is not None
            assert enum_type.from_hex(member.hex_value) is member

        assert enum_type.from_hex("ZZ") == "Status N/A: ZZ"


@pytest.mark.parametrize(
    "enum_type",
    [
        HeatingCircuitStatus,
        HeatPumpStatus,
        HeatPumpSubStatus,
        HeatPumpMode,
        HeatPumpLockSignal,
        CirculationDemandState,
    ],
    ids=lambda enum_type: enum_type.__name__,
)
@pytest.mark.parametrize(
    "raw_value",
    ["-1", "FF", "ZZ"],
    ids=["negative-index", "out-of-range", "invalid-hex"],
)
def test_indexed_enum_rejects_invalid_values(
    enum_type: type[IndexedStrEnum], raw_value: str
) -> None:
    """Lehne ungültige Registerwerte als Enum-Werte ab."""
    assert enum_type.from_hex(raw_value) == f"Status N/A: {raw_value}"


def test_heat_pump_operating_states_match_remko_protocol() -> None:
    """Prüfe alle dokumentierten Betriebszustände für REMKO-Register 5473."""
    assert {member.hex_value: member.value for member in HeatPumpSubStatus} == {
        "00": "off",
        "01": "cooling",
        "02": "heating",
        "03": "alarm",
        "04": "transition_to_cooling",
        "05": "defrosting",
        "06": "waiting",
        "07": "standby",
        "08": "transition_to_heating",
        "09": "stop",
        "0A": "manual",
        "0B": "start",
        "0C": "evu_block",
    }


@pytest.mark.parametrize("model", MODEL_CASES)
def test_energy_sensor_dependencies_are_consistent(
    model: ModelType | str | None,
) -> None:
    """Prüfe Quellen und Registerzuordnung der berechneten Energie je Modell."""
    sensors_by_key = {definition.key: definition for definition in SENSORS}
    raw_by_key = {
        definition.key: definition for definition in ENERGY_SENSORS_DEVICE_RAW
    }

    for definition in ENERGY_SENSORS:
        assert definition.integrated_power in sensors_by_key
        assert definition.source_key in raw_by_key
        register_id = definition.get_register_id_for_model(model)
        if register_id is not None:
            assert register_id == raw_by_key[
                definition.source_key
            ].get_register_id_for_model(model)
