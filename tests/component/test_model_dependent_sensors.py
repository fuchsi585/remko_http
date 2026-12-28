"""Component test for decoding model-specific sensor values."""

import pytest

from custom_components.remko_http.coordinator import RemkoCoordinator
from custom_components.remko_http.definitions import SENSORS
from custom_components.remko_http.remko_enums import ModelType
from custom_components.remko_http.sensor import RemkoSensor
from homeassistant.components.sensor import SensorDeviceClass
from homeassistant.const import UnitOfTemperature
from tests.ha_test_helpers import MockConfigEntry


@pytest.mark.requirement("REQ-MODEL-008", "REQ-MODEL-018", "REQ-ENT-005", "REQ-ENT-021")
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
    """Decode superheat as signed tenths of a kelvin for each model."""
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
