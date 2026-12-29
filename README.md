# Home Assistant integration for REMKO heat pumps

[![GitHub Release](https://img.shields.io/github/v/release/fuchsi585/remko_http)](https://github.com/fuchsi585/remko_http/releases)
[![HACS](https://img.shields.io/badge/HACS-Default-41BDF5)](https://www.hacs.dev/)
[![Validate](https://github.com/fuchsi585/remko_http/actions/workflows/validate.yml/badge.svg?branch=main)](https://github.com/fuchsi585/remko_http/actions/workflows/validate.yml)
[![Tests](https://github.com/fuchsi585/remko_http/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/fuchsi585/remko_http/actions/workflows/tests.yml)
[![License](https://img.shields.io/github/license/fuchsi585/remko_http)](https://github.com/fuchsi585/remko_http/blob/main/LICENSE)

Home Assistant custom integration for REMKO heat pumps using the local HTTP/CGI interface. No MQTT broker or cloud connection is required.

> 🇩🇪 Deutsch: [README.de.md](README.de.md)

## Features

- Configuration through the Home Assistant UI
- Operating, temperature, power, and energy sensors
- Operation, warning, and error messages with active counts and activity logging
- Expansion valve opening, refrigerant temperature, and register temperature
- Control of the domestic hot water target temperature, temperature offset, and room climate mode
- One-time domestic hot water heating
- Electrical energy calculation based on measured power consumption

## Supported devices

| Device | Firmware | Status |
|---|---|---|
| WKF120 | 4.25 | Tested |
| WKF70 | 4.24 | Tested |
| HTS130 | 4.23 | Tested |

Other models and firmware versions have not been tested. Available parameters
and their REMKO IDs may differ by model and firmware.

## Requirements

- Home Assistant 2024.12.0 or newer
- REMKO heat pump with an accessible local HTTP/CGI interface
- Network connectivity between Home Assistant and the heat pump
- One heat pump per Home Assistant instance

A static IP address or DHCP reservation is recommended.

> [!IMPORTANT]
> The CGI interface does not require authentication on supported devices.
> It should only be reachable from a trusted local network and must not be
> exposed directly to the internet.

## Installation

REMKO HTTP is available in the default catalog shared by HACS and the Home Assistant Marketplace.

[![Add to Home Assistant](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=fuchsi585&repository=remko_http&category=integration)

### Marketplace (Home Assistant 2026.11 and later)

1. Open **Settings → Marketplace** in Home Assistant.
2. Search for **Remko-HTTP** and open the repository.
3. Select **Install** and confirm the installation.
4. Restart Home Assistant if prompted, then set up the integration as described under [Configuration](#configuration).

### HACS (before Home Assistant 2026.11)

1. Open HACS in Home Assistant.
2. Search for **Remko-HTTP** and open the integration repository.
3. Select **Download** and confirm the version to install.
4. Restart Home Assistant, then set up the integration as described under [Configuration](#configuration).

### Manual

1. Download the [latest release](https://github.com/fuchsi585/remko_http/releases).
2. Copy the `custom_components/remko_http` folder to `config/custom_components/`.
3. Restart Home Assistant.

## Configuration

1. Open **Settings → Devices & services → Add integration**.
2. Search for **REMKO HTTP**.
3. Enter the heat pump's local IP address and the polling interval.

The polling interval defaults to **20 seconds** for new entries and can be set
between 10 and 60 seconds in the integration options. Existing entries keep
their interval when upgraded. Changing the interval reloads the integration.

To change the IP address, choose **Reconfigure** from the integration entry's
menu. Setup and IP changes can proceed without a serial number if usable device
data is available. If the serial number is unavailable, the saved one is
retained. An IP change is rejected if the new address reports a different serial
number from the previously saved one.

## Dashboard

The [Lovelace template](docs/remko_dashboard.yaml) displays operating data,
history charts, and controls using built-in Home Assistant cards. No additional
HACS cards are required.

![REMKO dashboard](docs/images/remko-dashboard.png)

Copy the template into a dashboard's raw configuration editor and adjust the
entity IDs to match your installation.
See the [dashboard documentation](docs/dashboard.md) for setup instructions.

## Entities

The tables list the integration's display names and internal keys.
The REMKO ID identifies the parameter used by the HTTP/CGI interface.
Not every model and firmware version supports every value.

### Sensors

| Display name | Internal key | REMKO ID | Unit / value type |
|---|---|---:|---|
| Auxiliary heat generator: Mains voltage | `auxiliary_heat_generator_mains_voltage` | `5796` | V |
| Average electrical energy (day) | `energy_electrical_day_average` | `5686` | kWh |
| Average electrical energy (hour) | `energy_electrical_hour_average` | `5685` | kWh |
| Calculated energy | `energy_electrical` | `5105` | kWh |
| Compressor starts | `compressor_starts` | `5822` | – |
| Current operating mode | `operating_status` | `5001` | Enumerated |
| DHW: Circulation demand | `hot_water_circulation_demand` | `5133` | Enumerated |
| DHW: Circulation pump | `circulation_pump_state` | `5151` | On/off |
| DHW: Circulation target temp. | `hot_water_circulation_target_temperature` | `5041` | °C |
| DHW: Circulation temperature | `circulation_temp` | `5027` | °C |
| DHW: Heating energy | `hot_water_energy` | `5376` | kWh |
| DHW: hygiene function | `hot_water_hygiene_function` | `5803` | Enumerated |
| DHW: Switch valve | `hot_water_diverter_valve` | `5162` | On/off |
| DHW: Tank target temp. | `hot_water_target_temperature` | `5038` | °C |
| Electrical energy (day) | `energy_electrical_day` | `5293` | kWh |
| Electrical energy (day, temporary) | `energy_electrical_day_temporary` | `5332` | kWh |
| Electrical energy (Device) | `energy_electrical_raw` | `5105` | kWh |
| Electrical energy (hour) | `energy_electrical_hour` | `5388` | kWh |
| Electrical energy (hour, temporary) | `energy_electrical_hour_temporary` | `5389` | kWh |
| Electrical energy (month) | `energy_electrical_month` | `5295` | kWh |
| Electrical energy (week) | `energy_electrical_week` | `5294` | kWh |
| Electrical energy (year) | `energy_electrical_year` | `5296` | kWh |
| Error messages | `error_messages` | `5958` | Text (active message count) |
| Fan state (outdoor) | `fan_state` | `5135` | On/off |
| Heating water target temperature | `heating_req_temp` | `5085` | °C |
| Heating water temperature | `heating_actual_temp` | `5190` | °C |
| Hot water request | `hot_water_req_state` | `5064` | Enumerated |
| Hot water target temperature | `water_temp_req` | `1082` | °C |
| Hot water temperature | `water_temp` | `5039` | °C |
| HP: 4-way valve | `heat_pump_four_way_valve` | `5136` | On/off |
| HP: Blocking signal | `heat_pump_lock_signal` | `5174` | Enumerated |
| HP: Compressor cut-off | `heat_pump_compressor_lock` | `5005` | On/off |
| HP: Compressor frequency | `heat_pump_compressor_frequency` | `5205` | Hz |
| HP: Compressor status | `heat_pump_compressor_status` | `5625` | On/off |
| HP: Condensing pressure | `heat_pump_condensation_pressure` | `5614` | bar |
| HP: Condensing temperature | `heat_pump_condensation_temp` | `5611` | °C |
| HP: Current draw | `heat_pump_current` | `5138` | A |
| HP: Defrost status | `heat_pump_defrost_status` | `5626` | On/off |
| HP: Discharge pipe temp. | `heat_pump_hot_gas_temperature` | `5146` | °C |
| HP: Error status | `heat_pump_error_status` | `5002` | On/off |
| HP: Evaporating pressure | `heat_pump_evaporation_pressure` | `5613` | bar |
| HP: Evaporating temperature | `heat_pump_evaporation_temp` | `5627` | °C |
| HP: Mode | `heat_pump_mode` | `5006` | Enumerated |
| HP: Opening expansion valve | `heat_pump_expansion_valve_opening` | `5615` | % |
| HP: Operating state | `heat_pump_sub_status` | `5473` | Enumerated |
| HP: Outdoor unit air temperature | `heat_pump_outdoor_unit_air_temp` | `5145` | °C |
| HP: Refrigerant temperature | `heat_pump_refrigerant_temperature` | `5139` | °C |
| HP: Register temperature | `heat_pump_register_temperature` | `5200` | °C |
| HP: Release signal | `heat_pump_enable_signal` | `5004` | On/off |
| HP: Remaining blocking time | `heat_pump_lockout_time` | `5572` | min |
| HP: Runtime (minutes) | `heat_pump_runtime_minutes` | `5823` | min |
| HP: Status | `heat_pump_status` | `5049` | Enumerated |
| HP: Suction gas temperature | `heat_pump_suction_gas_temp` | `5612` | °C |
| HP: Superheat | `heat_pump_superheat` | `5619` | K |
| HP: Superheat setpoint | `heat_pump_superheat_target` | `5621` | K |
| Hydraulics: Actual flow rate | `hydraulics_actual_flow_rate` | `5582` | l/min |
| Hydraulics: Bypass valve position | `bypass_position` | `5155` | % |
| Hydraulics: Cooling energy | `hydraulics_cooling_energy` | `5010` | kWh |
| Hydraulics: Heating energy | `hydraulics_heating_energy` | `5374` | kWh |
| Hydraulics: Mixed actual flow rate | `hydraulics_actual_flow_rate_mixed` | `5740` | l/min |
| Hydraulics: Mixed flow temperature | `mixed_flow_temp` | `5741` | °C |
| Hydraulics: Mixed return temperature | `mixed_return_temp` | `5476` / `5581` | °C |
| Hydraulics: Pump speed rel. | `hydraulics_pump_speed` | `5575` | % |
| Hydraulics: Requirement | `hydraulics_demand` | `5040` | Enumerated |
| Hydraulics: Switch valve cooling | `hydraulics_cooling_diverter_valve` | `5166` | On/off |
| Hydraulics: Target volume flow | `hydraulics_target_flow_rate` | `5073` | l/min |
| Hydraulics: Thermal output | `hydraulics_thermal_power` | `5232` | W |
| Meter pulse configuration (code) | `heat_pump_meter_constant_code` | `1848` | – |
| Meter pulse count | `heat_pump_meter_pulse_count` | `5108` | – |
| Mixed outdoor temperature | `mixed_temp` | `5055` | °C |
| Operation messages | `operation_messages` | `5956` | Text (active message count) |
| Outdoor temperature | `out_temp` | `5032` | °C |
| Power | `power` | `5320` | W |
| Power input (5579) | `power_input` | `5579` | W |
| Pump speed (heating circuit) | `pump_speed` | `5576` | % |
| Room climate mode | `room_climate_mode` | `1088` / `1951` | Enumerated |
| Room humidity | `room_humidity` | `5066` | % |
| Room target temperature | `room_temp_req` | `5075` | °C |
| Room temperature | `room_temp_act` | `5050` | °C |
| Runtime | `runtime_hours` | `5824` | h |
| Thermal power | `power_thermal` | `5321` | W |
| Unmixed HC: Actual temperature | `heating_circuit_unmixed_actual_temperature` | `5034` | °C |
| Unmixed HC: Dew point | `heating_circuit_unmixed_dew_point` | `5070` | °C |
| Unmixed HC: Operating mode | `heating_circuit_unmixed_operating_mode` | `5069` | Enumerated |
| Unmixed HC: Setpoint adjustment | `heating_circuit_unmixed_setpoint_adjustment` | `5717` | °C |
| Unmixed HC: Status | `heating_circuit_unmixed_status` | `5710` | Enumerated |
| Unmixed HC: Target temperature | `heating_circuit_unmixed_target_temperature` | `5033` | °C |
| Warmer / cooler | `cold_hotter_state` | `1946` | K |
| Warning messages | `warning_messages` | `5957` | Text (active message count) |

- For `mixed_return_temp`, the **WKF 70 (F)** and **HTS 130** use ID `5581`; other models use `5476`.
- The integration currently provides sensors `5611`, `5612`, `5613`, `5614`,
  `5619`, `5621`, and `5627` only for the **HTS 130**.
- Model-specific entities are available only on supported models.
- The hot water target temperature sensor, the direct device counter, and
  additional diagnostic values for mains voltage, power input (5579),
  temporary daily energy, average energy values, and meter parameters are
  disabled by default and can be enabled as needed.
- Current draw, mains voltage, power input (5579), temporary and average
  energy values, the direct device counter, and meter parameters are marked
  as diagnostic.

### Operation, warning, and error messages

The three diagnostic sensors display the number of confirmed active messages
as translated text. If message data cannot be evaluated, the state is `Unknown`.

The `active_messages` entity attribute contains the IDs of confirmed active
messages. An empty list indicates that no active messages have been confirmed.
`null` indicates that no usable message data is available.

With the Home Assistant Logbook enabled, newly activated messages and messages
confirmed as cleared appear with their translated text under **What happened**
in the sensor's Activity details, even when the total count stays the same.

A complete message list for firmware 4.23 is not available for verification.

### Controls

| Display name | Internal key | REMKO ID | Function |
|---|---|---:|---|
| Room climate | `room_temp` | `1946`, `1088` / `1951` | `climate` entity showing the current room temperature and controlling the target temperature (10 to 30 °C) and operating mode |
| Hot water | `hot_water` | `1082` | `water_heater` entity showing the current water temperature and controlling the target temperature (35 to 80 °C) |
| 1 x DHW heating | `action_heat_warm_water` | `5693` | Start one-time domestic hot water heating |
| Warmer / cooler | `set_cold_hotter` | `1946` | Temperature offset from −10 to +10 K in 0.5 K steps |
| Room climate mode | `set_room_climate_mode` | `1088` / `1951` | Auto, heating, standby, or cooling |
| Hot water target temperature | `set_water_temp_req` | `1082` | Target from 35 to 80 °C in 0.5 K steps |

The separate setting entities `set_cold_hotter`, `set_room_climate_mode`,
and `set_water_temp_req` are disabled by default.

Cooling is offered only when enabled on the heat pump. If the cooling status
cannot be determined, the room climate mode is unknown and mode changes are
unavailable. Changed settings are displayed in Home Assistant after verification.

The one-time heating button requires valid data and a hot water request state
of **Standby**. Reaching the target temperature or an active hot water request
disables the button. It becomes available again in standby at least 0.5 °C below
the target. On startup, any temperature below the target is sufficient.
`Unknown` is normal for a button that has not been pressed. `Unavailable`
indicates a blocked action or missing data.

### Electrical energy calculation

**Calculated energy** (`energy_electrical`) is derived from electrical power
(`5320`). The device counter `5105` provides the initial and reference values.
The trapezoidal rule is applied between successful updates:

```text
additional energy [kWh]
  = (previous power [W] + current power [W]) / 2
    × time difference [h] / 1000
```

If power readings are missing, the counter is retained. Gaps exceeding four
times the polling interval are not filled during normal operation.

Energy readings are saved regularly and on normal shutdown. After a restart,
the saved value is restored and any plausible increase in the device counter
since the last save is added when possible. Because the device counter advances
in 1 kWh steps and may be unavailable, some unsaved consumption may be lost
after an unexpected restart. The direct device counter is available separately
as **Electrical energy (Device)**.

## Diagnostics

The integration's diagnostics download contains the last successfully polled
values with a timestamp and the status of the latest update. The host address
and serial number are redacted.

Additional REMKO registers can be entered as comma-separated **Diagnostic IDs**
in the integration options. Their raw values are included in the diagnostics
download under `return_diagnostic_ids`. Clear the field to remove the IDs.

## Troubleshooting

Control errors shown in the Home Assistant interface use the selected language
when a translation is available. Technical log messages are in English.

- **No connection:** Check power, the configured IP address, access to the local
  web interface, and firewall or VLAN rules.
- **Missing or unavailable values:** Compare the model and firmware with the
  supported devices and check the Home Assistant logs. Missing sensor values
  are shown as `Unknown`. A failed data update makes entities unavailable.
- **Unknown status:** Invalid or unrecognized sensor status codes are shown as
  `Unknown`. An unrecognized device model may be shown as `Status N/A: <value>`.
- **Hot water button unavailable:** Check the hot water request state, actual
  and target temperatures, and the availability conditions described above.

When opening an [issue](https://github.com/fuchsi585/remko_http/issues), include
the model, firmware version, and relevant log messages.

## Contributing

[Discussions](https://github.com/fuchsi585/remko_http/discussions) and
[pull requests](https://github.com/fuchsi585/remko_http/pulls) are welcome.

Technical details and test coverage are documented in the
[requirements catalog](docs/requirements.md).

## Acknowledgements

Thanks to **Altrec**, **jovana**, and the Home Assistant community for their
groundwork and shared experience.

## Disclaimer

This project is not affiliated with or officially supported by REMKO.
Use this integration at your own risk.

## License and author

[MIT License](LICENSE) · Developed by [fuchsi585](https://github.com/fuchsi585).
