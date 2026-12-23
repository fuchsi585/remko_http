"""Integrationstests für modellspezifische Sensoren."""

from unittest.mock import AsyncMock

import pytest

from custom_components.remko_http.coordinator import RemkoCoordinator
from custom_components.remko_http.definitions import (
    READABLE_REGISTERS,
    SENSORS,
    get_register_ids,
)
from custom_components.remko_http.models import RemkoSensorDef
from custom_components.remko_http.remko_enums import ModelType
from custom_components.remko_http.sensor import RemkoSensor, async_setup_entry
from homeassistant.components.sensor import SensorDeviceClass
from homeassistant.const import UnitOfTemperature
from homeassistant.core import HomeAssistant
from tests.ha_test_helpers import MockConfigEntry


@pytest.mark.parametrize(
    ("supported_models", "model", "expected_id"),
    [
        (None, ModelType.HTS_130, 65001),
        (None, ModelType.WKF_120_F, 65000),
        (None, "Status N/A: AB", 65000),
        (None, None, 65000),
        ((), ModelType.HTS_130, None),
        ((), ModelType.WKF_120_F, None),
        ((), "Status N/A: AB", None),
        ((), None, None),
        ((ModelType.HTS_130,), ModelType.HTS_130, 65001),
        ((ModelType.HTS_130,), ModelType.WKF_120_F, None),
        ((ModelType.HTS_130,), "Status N/A: AB", None),
        ((ModelType.HTS_130,), None, None),
        ((ModelType.WKF_120_F,), ModelType.HTS_130, None),
        ((ModelType.WKF_120_F,), ModelType.WKF_120_F, 65000),
    ],
    ids=[
        "unrestricted-override",
        "unrestricted-fallback",
        "unrestricted-unknown-model",
        "unrestricted-missing-model",
        "empty-models-with-override",
        "empty-models-other-model",
        "empty-models-unknown-model",
        "empty-models-missing-model",
        "listed-model-with-override",
        "unlisted-model",
        "restricted-unknown-model",
        "restricted-missing-model",
        "unlisted-model-with-override",
        "listed-model-with-fallback",
    ],
)
@pytest.mark.asyncio
async def test_sensor_model_support(
    hass: HomeAssistant,
    coordinator: RemkoCoordinator,
    remko_entry: MockConfigEntry,
    supported_models: tuple[ModelType, ...] | None,
    model: ModelType | str | None,
    expected_id: int | None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Beachte die Modellfreigabe bei Einrichtung, Abfrage und Dekodierung."""
    sensor = RemkoSensorDef(
        key="model_dependent_sensor",
        register_id=65000,
        register_id_by_model={ModelType.HTS_130: 65001},
        supported_models=supported_models,
    )
    readable = (*READABLE_REGISTERS, sensor)
    monkeypatch.setattr(
        "custom_components.remko_http.definitions.READABLE_REGISTERS", readable
    )
    monkeypatch.setattr(
        "custom_components.remko_http.coordinator.READABLE_REGISTERS", readable
    )
    monkeypatch.setattr(
        "custom_components.remko_http.sensor.SENSORS", (*SENSORS, sensor)
    )

    if model is not None:
        coordinator._device_info["model"] = model
    # Include both register IDs to catch decoding of an excluded or wrong ID.
    raw_data = {5039: "00FA", 65000: "0064", 65001: "00C8"}
    coordinator._async_read_all_raw_pump_data = AsyncMock(return_value=raw_data)

    values = await coordinator._async_update_data()
    coordinator.data = values

    queries = coordinator._async_read_all_raw_pump_data.await_args.args[0]
    assert 5039 in queries
    expected_ids = {expected_id} if expected_id is not None else set()
    assert set(queries) & {65000, 65001} == expected_ids

    if expected_id is None:
        assert sensor.key not in values
    else:
        assert values[sensor.key].raw_value == raw_data[expected_id]
        assert values[sensor.key].phys_value == int(raw_data[expected_id], 16)

    entities: list[RemkoSensor] = []
    await async_setup_entry(hass, remko_entry, entities.extend)
    entity_keys = {entity._definition.key for entity in entities}
    assert "water_temp" in entity_keys
    assert (sensor.key in entity_keys) is (expected_id is not None)


@pytest.mark.parametrize(
    ("model", "expected_id", "expected_raw", "expected_temperature"),
    [
        (ModelType.HTS_130, 5581, "00E2", 22.6),
        (ModelType.WKF_70_F, 5581, "00E2", 22.6),
        (ModelType.WKF_120_F, 5476, "00FB", 25.1),
        (ModelType.WKF_120_DUO, 5476, "00FB", 25.1),
        (ModelType.NO_NAME, 5476, "00FB", 25.1),
        ("Status N/A: AB", 5476, "00FB", 25.1),
        (None, 5476, "00FB", 25.1),
    ],
    ids=[
        "hts130",
        "wkf70",
        "wkf120",
        "duo",
        "unknown-model",
        "unknown-code",
        "missing-model",
    ],
)
@pytest.mark.asyncio
async def test_model_specific_return_temperature(
    hass: HomeAssistant,
    coordinator: RemkoCoordinator,
    remko_entry: MockConfigEntry,
    model: ModelType | str | None,
    expected_id: int,
    expected_raw: str,
    expected_temperature: float,
) -> None:
    """Prüfe Registerauswahl, Messwert und Attribute der Rücklauftemperatur."""
    if model is not None:
        coordinator._device_info["model"] = model
    # Distinct values catch decoding the default ID despite requesting the override.
    coordinator._async_read_all_raw_pump_data = AsyncMock(
        return_value={5476: "00FB", 5581: "00E2", 5039: "00FA"}
    )

    values = await coordinator._async_update_data()

    queries = coordinator._async_read_all_raw_pump_data.await_args.args[0]
    assert queries == get_register_ids(model)
    assert set(queries) & {5476, 5581} == {expected_id}
    assert values["mixed_return_temp"].raw_value == expected_raw
    assert values["mixed_return_temp"].phys_value == pytest.approx(expected_temperature)
    # An unrelated sensor keeps its usual decoding.
    assert values["water_temp"].phys_value == 25.0

    coordinator.data = values
    entities: list[RemkoSensor] = []
    await async_setup_entry(hass, remko_entry, entities.extend)
    entities_by_key = {entity._definition.key: entity for entity in entities}

    entity = entities_by_key["mixed_return_temp"]
    assert entity.native_value == pytest.approx(expected_temperature)
    assert entity.extra_state_attributes == {
        "REMKO-Datenpunkt-ID": str(expected_id),
        "Rohwert": expected_raw,
    }
    # Resolving one model must not mutate the shared definition's default.
    assert entity._definition.register_id == 5476


@pytest.mark.parametrize(
    ("register_id", "raw_value", "expected_value"),
    [(5619, "FFE7", -2.5), (5621, "0035", 5.3)],
    ids=["superheat", "target-superheat"],
)
@pytest.mark.parametrize("model", list(ModelType), ids=lambda model: model.name)
def test_superheat_is_exposed_as_a_temperature_difference(
    coordinator: RemkoCoordinator,
    remko_entry: MockConfigEntry,
    register_id: int,
    raw_value: str,
    expected_value: float,
    model: ModelType,
) -> None:
    """Dekodiere Überhitzung als vorzeichenbehaftete Zehntel Kelvin je Modell."""
    coordinator._device_info["model"] = model
    definition = next(sensor for sensor in SENSORS if sensor.register_id == register_id)
    model_register_id = definition.register_id_by_model.get(model, register_id)
    coordinator.data = coordinator._decode_device_values(
        {model_register_id: raw_value}, model
    )
    entity = RemkoSensor(coordinator, definition, remko_entry)

    if definition.supported_models is None or model in definition.supported_models:
        assert entity.native_value == pytest.approx(expected_value)
    else:
        assert entity.native_value is None
    assert entity.native_unit_of_measurement == UnitOfTemperature.KELVIN
    assert entity.device_class == getattr(SensorDeviceClass, "TEMPERATURE_DELTA", None)
