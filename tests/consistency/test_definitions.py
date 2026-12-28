"""Consistency tests for REMKO register and entity definitions."""

from collections import defaultdict
from itertools import product

import pytest

from custom_components.remko_http.definitions import (
    BUTTONS,
    ENERGY_SENSORS,
    ENERGY_SENSORS_DEVICE_RAW,
    INTERNAL_REGISTERS,
    NUMBERS,
    SELECTORS,
    SENSORS,
    get_register_ids,
)
from custom_components.remko_http.messages import MESSAGE_SENSORS
from custom_components.remko_http.models import RemkoRegisterDef
from custom_components.remko_http.remko_enums import DeviceValue, ModelType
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


REGISTER_DEFINITIONS = (*ALL_DEFINITIONS, *INTERNAL_REGISTERS)

READ_DEFINITIONS = (
    *BUTTONS,
    *SENSORS,
    *ENERGY_SENSORS_DEVICE_RAW,
    *MESSAGE_SENSORS,
    *INTERNAL_REGISTERS,
)


MODEL_CASES = [
    *(pytest.param(model, id=model.name) for model in ModelType),
    pytest.param("Status N/A: AB", id="unknown"),
    pytest.param(None, id="missing"),
]


def _configured_register_ids(definition: RemkoRegisterDef) -> list[int]:
    """Return every configured default, model-specific and state-dependent ID.

    A definition may omit its default register when a model override is
    available. Preserve duplicate values so validation can examine each
    configured ID, including values that compare equal to an integer.
    """
    register_ids = list(definition.register_id_by_model.values())
    if definition.register_id is not None:
        register_ids.append(definition.register_id)
    for mapping in definition.register_id_by_state.values():
        register_ids.extend(mapping.values())
    return register_ids


@pytest.mark.requirement("REQ-ENT-013")
def test_entity_keys_are_unique() -> None:
    """Ensure entity keys are unique across all platforms."""
    keys = [definition.key for definition in ALL_DEFINITIONS]
    assert len(keys) == len(set(keys))


@pytest.mark.requirement("REQ-MODEL-013")
def test_configured_register_ids_are_valid() -> None:
    """Validate every configured ID, including inactive and internal registers.

    Check default IDs, all model and state overrides, and individual message
    register IDs, whether currently selected or not. Every configured ID must
    be an integer from 1 to 65535.
    """
    register_ids = [
        register_id
        for definition in REGISTER_DEFINITIONS
        for register_id in _configured_register_ids(definition)
    ]
    register_ids.extend(
        message.register_id
        for definition in MESSAGE_SENSORS
        for message in definition.messages
    )

    assert all(
        type(register_id) is int and 0 < register_id <= 0xFFFF
        for register_id in register_ids
    )


@pytest.mark.requirement("REQ-MODEL-005")
@pytest.mark.parametrize("model", MODEL_CASES)
def test_register_ids_are_complete(model: ModelType | str | None) -> None:
    """Check that the poll register list is complete, unique and sorted.

    Construct the expected list from the independent readable definition
    groups, including internal registers, and add every state-dependent
    candidate for definitions supported by the selected model.
    """
    expected_ids = set()
    for definition in READ_DEFINITIONS:
        if (register_id := definition.get_register_id_for_model(model)) is None:
            continue
        expected_ids.add(register_id)
        # REQ-MODEL-005: Der Poll muss alle Kandidaten bereits vor der
        # Dekodierung des Kühlflags abfragen.
        for mapping in definition.register_id_by_state.values():
            expected_ids.update(mapping.values())
    assert get_register_ids(model) == sorted(expected_ids)


@pytest.mark.requirement("REQ-MODEL-014")
def test_shared_http_ids_have_consistent_decoders() -> None:
    """Ensure shared registers use consistent decoding across all ID mappings.

    Group every definition by its configured protocol IDs, including internal
    and state-dependent registers. Compare enum, numeric data type, scale and
    boolean interpretation. Enum-only writers may omit their numeric data type.
    """
    definitions_by_id = defaultdict(list)
    for definition in REGISTER_DEFINITIONS:
        for register_id in set(_configured_register_ids(definition)):
            definitions_by_id[register_id].append(definition)

    for definitions in definitions_by_id.values():
        options = {definition.option for definition in definitions}
        # Eine reine Enum-Schreibdefinition benötigt keinen numerischen
        # Datentyp, da sie den Wert direkt als Enum-Code schreibt.
        data_types = {
            definition.data_type
            for definition in definitions
            if definition.data_type is not None
        }
        scales = {definition.scale_type for definition in definitions}
        bool_flags = {definition.as_bool for definition in definitions}
        assert len(options) <= 1
        assert len(data_types) <= 1
        assert len(scales) <= 1
        assert len(bool_flags) <= 1


@pytest.mark.requirement("REQ-MODEL-016", "REQ-MODEL-023", "REQ-MODEL-024")
@pytest.mark.parametrize("model", MODEL_CASES)
def test_read_keys_and_button_availability_are_valid(
    model: ModelType | str | None,
) -> None:
    """Check that read and write registers match for each model and state.

    Verify each write definition references an existing readable key and
    resolves to the same register as that definition for every combination of
    boolean state dependencies. Button availability checks are also validated.
    """
    readable_by_key = {definition.key: definition for definition in READ_DEFINITIONS}

    for definition in (*BUTTONS, *SELECTORS, *NUMBERS):
        assert definition.read_key in readable_by_key
        read_definition = readable_by_key[definition.read_key]
        register_id = definition.get_register_id_for_model(model)
        if register_id is not None:
            assert register_id == read_definition.get_register_id_for_model(model)
            state_keys = sorted(
                definition.register_id_by_state.keys()
                | read_definition.register_id_by_state.keys()
            )
            # REQ-MODEL-023: Beide Definitionen müssen auch bei einem
            # Wechsel der Zustandsabhängigkeiten dieselbe ID auflösen.
            for states in product((False, True), repeat=len(state_keys)):
                data = {
                    key: DeviceValue(key, value)
                    for key, value in zip(state_keys, states, strict=True)
                }
                assert definition.resolve_register_id(
                    model, data
                ) == read_definition.resolve_register_id(model, data)

    for definition in BUTTONS:
        assert definition.availability is None or callable(definition.availability)


@pytest.mark.requirement("REQ-MODEL-025", "REQ-MODEL-026")
def test_number_ranges_are_valid_and_encodable() -> None:
    """Check ranges and increments against the register encoding."""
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


@pytest.mark.requirement("REQ-MODEL-015")
def test_read_definitions_have_a_decoder() -> None:
    """Check that every readable definition has an enum or numeric decoder.

    Include message sensors and internal registers, which are read during
    polling along with regular sensor and action definitions.
    """
    for definition in READ_DEFINITIONS:
        if definition.option is not None:
            assert callable(getattr(definition.option, "from_hex", None))
            assert definition.data_type is not None
        else:
            assert definition.data_type is not None
            assert definition.scale_type is not None


@pytest.mark.requirement("REQ-CODEC-006", "REQ-CODEC-007")
def test_enum_decoders_round_trip() -> None:
    """Check conversion to and from all configured enum values."""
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


@pytest.mark.requirement("REQ-NRG-027")
@pytest.mark.parametrize("model", MODEL_CASES)
def test_energy_sensor_dependencies_are_consistent(
    model: ModelType | str | None,
) -> None:
    """Check the calculated energy sources and register mappings for each model."""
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
