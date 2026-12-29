"""Tests for model support and register resolution."""

from dataclasses import replace

import pytest

from custom_components.remko_http.definitions import SELECTORS
from custom_components.remko_http.models import (
    RemkoEnergySensorDef,
    RemkoRegisterDef,
    RemkoSensorDef,
)
from custom_components.remko_http.remko_enums import DeviceValue, ModelType


@pytest.mark.parametrize(
    ("state", "expected"),
    [
        pytest.param(
            DeviceValue("cooling_enabled", True),
            1088,
            marks=pytest.mark.requirement("REQ-MODEL-009"),
            id="enabled",
        ),
        pytest.param(
            DeviceValue("cooling_enabled", False),
            1951,
            marks=pytest.mark.requirement("REQ-MODEL-009"),
            id="disabled",
        ),
        pytest.param(
            None, None, marks=pytest.mark.requirement("REQ-MODEL-020"), id="missing"
        ),
        pytest.param(
            DeviceValue("cooling_enabled", None),
            None,
            marks=pytest.mark.requirement("REQ-MODEL-020"),
            id="unknown-value",
        ),
        pytest.param(
            DeviceValue("cooling_enabled", 1),
            None,
            marks=pytest.mark.requirement("REQ-MODEL-020"),
            id="integer-not-bool",
        ),
        pytest.param(
            DeviceValue("cooling_enabled", "01"),
            None,
            marks=pytest.mark.requirement("REQ-MODEL-020"),
            id="raw-not-decoded",
        ),
    ],
)
def test_resolve_state_dependent_register_id(
    state: DeviceValue | None, expected: int | None
) -> None:
    """Resolve only explicit, valid boolean state mappings for room climate.

    Check both valid cooling flag values and ensure missing or invalid values
    produce no register ID.
    """
    definition = SELECTORS[0]
    data = {"cooling_enabled": state} if state is not None else {}
    assert definition.resolve_register_id(ModelType.WKF_120_F, data) == expected


@pytest.mark.requirement("REQ-MODEL-020")
def test_unmapped_state_register_is_unavailable() -> None:
    """Reject a valid state if the definition has no corresponding register.

    Use a mapping that specifies a register for the enabled flag only. Verify
    that a disabled flag does not fall back to the default register ID.
    """
    unmapped = replace(
        SELECTORS[0], register_id_by_state={"cooling_enabled": {True: 1088}}
    )
    assert (
        unmapped.resolve_register_id(
            ModelType.WKF_120_F,
            {"cooling_enabled": DeviceValue("cooling_enabled", False)},
        )
        is None
    )


@pytest.mark.requirement("REQ-CTRL-028")
@pytest.mark.parametrize(
    ("register_id", "expected"),
    [
        pytest.param(
            1088, ["auto", "heating", "standby", "cooling"], id="cooling-enabled"
        ),
        pytest.param(1951, ["auto", "heating", "standby"], id="cooling-disabled"),
        pytest.param(None, [], id="unavailable"),
        pytest.param(1249, [], id="unconfirmed-register"),
    ],
)
def test_room_climate_options_for_register(
    register_id: int | None, expected: list[str]
) -> None:
    """Check the exact supported option list for each known register.

    The non-cooling register must exclude cooling, and no options may be
    offered when a restricted definition has no confirmed register.
    """
    assert SELECTORS[0].options_for_register(register_id) == expected


@pytest.mark.requirement("REQ-MODEL-002", "REQ-MODEL-004")
@pytest.mark.parametrize(
    ("supported_models", "model", "expected_default", "expected_override"),
    [
        pytest.param(None, ModelType.HTS_130, 1000, 1001, id="all-hts"),
        pytest.param(None, ModelType.WKF_70_F, 1000, 1002, id="all-wkf70"),
        pytest.param(None, ModelType.WKF_120_F, 1000, 1000, id="all-fallback"),
        pytest.param(None, None, 1000, 1000, id="all-missing-model"),
        pytest.param(None, "Status N/A: AB", 1000, 1000, id="all-unknown-model"),
        pytest.param(
            (ModelType.HTS_130, ModelType.WKF_120_F),
            ModelType.HTS_130,
            1000,
            1001,
            id="supported-override",
        ),
        pytest.param(
            (ModelType.HTS_130, ModelType.WKF_120_F),
            ModelType.WKF_120_F,
            1000,
            1000,
            id="supported-fallback",
        ),
        pytest.param(
            (ModelType.HTS_130,),
            ModelType.WKF_70_F,
            None,
            None,
            id="unsupported-despite-override",
        ),
        pytest.param(
            (ModelType.HTS_130,), None, None, None, id="restricted-missing-model"
        ),
        pytest.param((), ModelType.HTS_130, None, None, id="no-models"),
    ],
)
def test_model_support_and_register_id_resolution(
    supported_models: tuple[ModelType, ...] | None,
    model: ModelType | str | None,
    expected_default: int | None,
    expected_override: int | None,
) -> None:
    """Check model support independently of model-specific register IDs."""
    register = RemkoRegisterDef(
        key="register", register_id=1000, supported_models=supported_models
    )
    register_with_overrides = replace(
        register,
        register_id_by_model={ModelType.HTS_130: 1001, ModelType.WKF_70_F: 1002},
    )

    assert register.supports_model(model) is (expected_default is not None)
    assert register.get_register_id_for_model(model) == expected_default
    assert register_with_overrides.get_register_id_for_model(model) == expected_override


@pytest.mark.requirement("REQ-MODEL-004")
@pytest.mark.parametrize(
    "definition_type", [RemkoSensorDef, RemkoEnergySensorDef], ids=["Sensor", "Energie"]
)
def test_sensor_definitions_inherit_register_resolution(
    definition_type: type[RemkoRegisterDef],
) -> None:
    """Check shared register resolution for sensors and energy counters."""
    register = definition_type(
        key="register",
        register_id=1000,
        supported_models=(ModelType.HTS_130, ModelType.WKF_120_F),
        register_id_by_model={ModelType.HTS_130: 1001},
    )

    assert register.get_register_id_for_model(ModelType.HTS_130) == 1001
    assert register.get_register_id_for_model(ModelType.WKF_120_F) == 1000
    assert register.get_register_id_for_model(ModelType.WKF_70_F) is None


@pytest.mark.requirement("REQ-MODEL-004")
@pytest.mark.parametrize(
    ("model", "expected_id"),
    [(ModelType.HTS_130, 1001), (ModelType.WKF_70_F, None)],
    ids=["matching-override", "missing-default"],
)
def test_register_resolution_without_default(
    model: ModelType, expected_id: int | None
) -> None:
    """Resolve a model override even without a default register ID."""
    register = RemkoRegisterDef(
        key="register", register_id_by_model={ModelType.HTS_130: 1001}
    )

    assert register.get_register_id_for_model(model) == expected_id
