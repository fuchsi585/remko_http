"""Integration tests for room climate and climate actions in Home Assistant."""

from collections.abc import Callable
from unittest.mock import AsyncMock

import pytest

from custom_components.remko_http.const import DOMAIN
from custom_components.remko_http.remko_enums import DeviceValue, RoomClimateMode
from homeassistant.components.climate import ClimateEntityFeature, HVACMode
from homeassistant.const import STATE_UNAVAILABLE, STATE_UNKNOWN
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from tests.ha_test_helpers import MockConfigEntry

ROOM_MODE_CASES = [
    pytest.param(True, 1088, RoomClimateMode.AUTO, HVACMode.AUTO, id="enabled-auto"),
    pytest.param(
        True, 1088, RoomClimateMode.HEATING, HVACMode.HEAT, id="enabled-heating"
    ),
    pytest.param(
        True, 1088, RoomClimateMode.STANDBY, HVACMode.OFF, id="enabled-standby"
    ),
    pytest.param(
        True, 1088, RoomClimateMode.COOLING, HVACMode.COOL, id="enabled-cooling"
    ),
    pytest.param(False, 1951, RoomClimateMode.AUTO, HVACMode.AUTO, id="disabled-auto"),
    pytest.param(
        False, 1951, RoomClimateMode.HEATING, HVACMode.HEAT, id="disabled-heating"
    ),
    pytest.param(
        False, 1951, RoomClimateMode.STANDBY, HVACMode.OFF, id="disabled-standby"
    ),
]


@pytest.fixture(
    params=[pytest.param("0B", id="WKF120"), pytest.param("06", id="WKF70")]
)
async def room_climate_entry(
    request: pytest.FixtureRequest,
    hass: HomeAssistant,
    entity_registry: er.EntityRegistry,
    remko_entry: MockConfigEntry,
    remko_registers: dict[int, str],
    remko_http: AsyncMock,
) -> MockConfigEntry:
    """Set up a mocked supported model with the separate room mode selector enabled.

    Use WKF 120 and WKF 70 model codes, whose local SMT data includes the
    state-dependent mappings. Pre-register the normally disabled selector as
    enabled so the tests exercise the real Home Assistant select service.
    Return the loaded config entry after all scheduled setup tasks finish.
    """
    remko_registers[5198] = request.param
    entity_registry.async_get_or_create(
        "select",
        DOMAIN,
        f"{remko_entry.entry_id}_set_room_climate_mode",
        config_entry=remko_entry,
        disabled_by=None,
    )
    assert await hass.config_entries.async_setup(remko_entry.entry_id)
    await hass.async_block_till_done()
    return remko_entry


@pytest.mark.requirement(
    "REQ-ENT-006",
    "REQ-ENT-007",
    "REQ-CTRL-005",
    "REQ-CTRL-006",
    "REQ-CTRL-021",
    "REQ-CTRL-022",
    "REQ-CTRL-027",
)
async def test_climate_displays_room_temperatures_and_controls(
    hass: HomeAssistant,
    setup_remko: MockConfigEntry,
    remko_entity_id: Callable[[str, str], str],
) -> None:
    """Check temperatures, target limits and availability in the entity state."""
    entity_id = remko_entity_id("climate", "room_temp")
    state = hass.states.get(entity_id)
    assert state.state == HVACMode.AUTO
    assert state.attributes["current_temperature"] == 21.3
    assert state.attributes["temperature"] == 21.5
    assert state.attributes["min_temp"] == 10
    assert state.attributes["max_temp"] == 30
    assert state.attributes["target_temp_step"] == 0.5
    assert (
        state.attributes["supported_features"] & ClimateEntityFeature.TARGET_TEMPERATURE
    ) == ClimateEntityFeature.TARGET_TEMPERATURE
    assert set(state.attributes["hvac_modes"]) == {
        HVACMode.AUTO,
        HVACMode.HEAT,
        HVACMode.OFF,
        HVACMode.COOL,
    }

    coordinator = setup_remko.runtime_data
    coordinator.async_set_updated_data(
        {**coordinator.data, "cold_hotter_state": DeviceValue("cold_hotter_state", 2.5)}
    )
    assert hass.states.get(entity_id).attributes["temperature"] == 22.5
    values = dict(coordinator.data)
    del values["cold_hotter_state"]
    coordinator.async_set_updated_data(values)
    assert hass.states.get(entity_id).attributes["temperature"] == 22.0

    coordinator.last_update_success = False
    coordinator.async_update_listeners()
    assert hass.states.get(entity_id).state == STATE_UNAVAILABLE
    coordinator.async_set_updated_data({})
    state = hass.states.get(entity_id)
    assert state.state == STATE_UNKNOWN
    assert state.attributes.get("current_temperature") is None
    assert state.attributes.get("temperature") is None


@pytest.mark.requirement(
    "REQ-CTRL-008", "REQ-MODEL-009", "REQ-MODEL-006", "REQ-ENT-009"
)
@pytest.mark.parametrize(
    ("cooling_enabled", "register_id", "room_mode", "hvac_mode"), ROOM_MODE_CASES
)
async def test_climate_reads_and_writes_the_room_mode(
    hass: HomeAssistant,
    room_climate_entry: MockConfigEntry,
    remko_entity_id: Callable[[str, str], str],
    remko_http: AsyncMock,
    remko_registers: dict[int, str],
    room_mode: RoomClimateMode,
    hvac_mode: HVACMode,
    cooling_enabled: bool,
    register_id: int,
) -> None:
    """Read and write every supported room climate mode for both flag states.

    Return different values for registers 1088 and 1951 in the mocked poll.
    Verify that the Home Assistant climate state and the room mode sensor's
    register and raw value attributes match the active register. Check that
    the mode action writes and verifies the same register.
    """
    entity_id = remko_entity_id("climate", "room_temp")
    coordinator = room_climate_entry.runtime_data
    different_mode = (
        RoomClimateMode.STANDBY
        if room_mode != RoomClimateMode.STANDBY
        else RoomClimateMode.AUTO
    )
    # REQ-MODEL-009: Unterschiedliche Rohwerte machen eine falsche Auswahl
    # zwischen den beiden Raumklima-Registern direkt erkennbar.
    remko_registers.update(
        {1088: different_mode.hex_value, 1951: different_mode.hex_value}
    )
    remko_registers[5763] = "01" if cooling_enabled else "00"
    remko_registers[register_id] = room_mode.hex_value
    await coordinator.async_refresh()

    assert hass.states.get(entity_id).state == hvac_mode
    sensor_id = remko_entity_id("sensor", "room_climate_mode")
    sensor_state = hass.states.get(sensor_id)
    assert sensor_state.state == room_mode
    assert sensor_state.attributes["register_id"] == str(register_id)
    assert sensor_state.attributes["raw_value"] == room_mode.hex_value
    remko_http.reset_mock()

    await hass.services.async_call(
        "climate",
        "set_hvac_mode",
        {"entity_id": entity_id, "hvac_mode": hvac_mode},
        blocking=True,
    )
    requests = [request.kwargs["json"] for request in remko_http.await_args_list]
    assert [request["query_list"] for request in requests] == [
        [register_id],
        [register_id],
    ]
    assert requests[0]["values"] == {str(register_id): room_mode.hex_value}
    assert "values" not in requests[1]
    assert hass.states.get(entity_id).state == hvac_mode


@pytest.mark.requirement("REQ-CTRL-020", "REQ-MODEL-009")
@pytest.mark.parametrize(
    ("cooling_enabled", "register_id", "room_mode", "hvac_mode"), ROOM_MODE_CASES
)
async def test_select_writes_room_climate_mode(
    hass: HomeAssistant,
    room_climate_entry: MockConfigEntry,
    remko_entity_id: Callable[[str, str], str],
    remko_http: AsyncMock,
    remko_registers: dict[int, str],
    cooling_enabled: bool,
    register_id: int,
    room_mode: RoomClimateMode,
    hvac_mode: HVACMode,
) -> None:
    """Change each supported room mode via the registered select entity.

    Poll the cooling flag and a different initial room mode, call Home
    Assistant's select service, and verify a single write followed by readback
    on the active register. Both the select and climate entities must reflect
    the verified mode after publication.
    """
    entity_id = remko_entity_id("select", "set_room_climate_mode")
    initial_mode = (
        RoomClimateMode.STANDBY
        if room_mode != RoomClimateMode.STANDBY
        else RoomClimateMode.AUTO
    )
    remko_registers[5763] = "01" if cooling_enabled else "00"
    remko_registers[register_id] = initial_mode.hex_value
    await room_climate_entry.runtime_data.async_refresh()
    assert hass.states.get(entity_id).state == initial_mode
    remko_http.reset_mock()

    await hass.services.async_call(
        "select",
        "select_option",
        {"entity_id": entity_id, "option": room_mode.value},
        blocking=True,
    )

    requests = [request.kwargs["json"] for request in remko_http.await_args_list]
    assert [request["query_list"] for request in requests] == [
        [register_id],
        [register_id],
    ]
    assert requests[0]["values"] == {str(register_id): room_mode.hex_value}
    assert "values" not in requests[1]
    assert hass.states.get(entity_id).state == room_mode
    assert hass.states.get(remko_entity_id("climate", "room_temp")).state == hvac_mode


@pytest.mark.requirement(
    "REQ-CTRL-004", "REQ-CTRL-027", "REQ-CTRL-028", "REQ-CTRL-029", "REQ-CTRL-031"
)
async def test_room_climate_modes_follow_cooling_flag(
    hass: HomeAssistant,
    room_climate_entry: MockConfigEntry,
    remko_entity_id: Callable[[str, str], str],
    remko_http: AsyncMock,
    remko_registers: dict[int, str],
) -> None:
    """Update both entities' offered choices when the cooling flag changes.

    Poll the enabled, disabled, missing, invalid and restored flag states.
    Verify the exact options and current modes of both entities, including
    an invalid cooling value on register 1951. Reject cooling service calls
    while disabled without sending any further HTTP requests.
    """
    climate_id = remko_entity_id("climate", "room_temp")
    select_id = remko_entity_id("select", "set_room_climate_mode")
    coordinator = room_climate_entry.runtime_data
    all_hvac = [HVACMode.AUTO, HVACMode.HEAT, HVACMode.OFF, HVACMode.COOL]
    all_options = ["auto", "heating", "standby", "cooling"]

    for raw_flag, raw_mode_1951, hvac_modes, options, climate_state, select_state in (
        ("01", "02", all_hvac, all_options, HVACMode.AUTO, "auto"),
        ("00", "02", all_hvac[:3], all_options[:3], HVACMode.HEAT, "heating"),
        ("00", "04", all_hvac[:3], all_options[:3], STATE_UNKNOWN, STATE_UNKNOWN),
        (None, "02", [], [], STATE_UNKNOWN, STATE_UNKNOWN),
        ("02", "02", [], [], STATE_UNKNOWN, STATE_UNKNOWN),
        ("01", "02", all_hvac, all_options, HVACMode.AUTO, "auto"),
    ):
        if raw_flag is None:
            remko_registers.pop(5763, None)
        else:
            remko_registers[5763] = raw_flag
        remko_registers[1088] = "01"
        remko_registers[1951] = raw_mode_1951
        await coordinator.async_refresh()

        climate = hass.states.get(climate_id)
        select = hass.states.get(select_id)
        assert climate.attributes["hvac_modes"] == hvac_modes
        assert select.attributes["options"] == options
        assert climate.state == climate_state
        assert select.state == select_state

        if raw_flag == "00":
            remko_http.reset_mock()
            with pytest.raises(HomeAssistantError):
                await hass.services.async_call(
                    "climate",
                    "set_hvac_mode",
                    {"entity_id": climate_id, "hvac_mode": HVACMode.COOL},
                    blocking=True,
                )
            with pytest.raises(HomeAssistantError):
                await hass.services.async_call(
                    "select",
                    "select_option",
                    {"entity_id": select_id, "option": "cooling"},
                    blocking=True,
                )
            with pytest.raises(HomeAssistantError):
                await hass.services.async_call(
                    "climate",
                    "set_temperature",
                    {
                        "entity_id": climate_id,
                        "temperature": 22,
                        "hvac_mode": HVACMode.COOL,
                    },
                    blocking=True,
                )
            remko_http.assert_not_awaited()


@pytest.mark.requirement("REQ-CTRL-010")
@pytest.mark.parametrize(
    ("cooling_enabled", "register_id"),
    [
        pytest.param(True, 1088, id="cooling-enabled"),
        pytest.param(False, 1951, id="cooling-disabled"),
    ],
)
async def test_climate_set_temperature_can_also_change_mode(
    hass: HomeAssistant,
    setup_remko: MockConfigEntry,
    remko_entity_id: Callable[[str, str], str],
    remko_http: AsyncMock,
    remko_registers: dict[int, str],
    cooling_enabled: bool,
    register_id: int,
) -> None:
    """Write the operating mode before the target value in a combined action.

    Poll each cooling flag state before issuing the combined temperature and
    mode service call. Verify the mode write uses the active register and
    occurs before the temperature offset write to register 1946.
    """
    remko_registers[5763] = "01" if cooling_enabled else "00"
    await setup_remko.runtime_data.async_refresh()
    entity_id = remko_entity_id("climate", "room_temp")
    remko_http.reset_mock()
    await hass.services.async_call(
        "climate",
        "set_temperature",
        {"entity_id": entity_id, "temperature": 21.5, "hvac_mode": HVACMode.HEAT},
        blocking=True,
    )
    assert [
        request.kwargs["json"]["values"]
        for request in remko_http.await_args_list
        if "values" in request.kwargs["json"]
    ] == [{str(register_id): RoomClimateMode.HEATING.hex_value}, {"1946": "000F"}]
    state = hass.states.get(entity_id)
    assert state.state == HVACMode.HEAT
    assert state.attributes["temperature"] == 21.5
