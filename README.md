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

The [REMKO Live dashboard](docs/dashboard_advanced/README.md) provides an
animated system overview and efficiency metrics using additional custom cards.

## Entities

See the [entity reference](docs/entities.md) for sensors, messages, controls,
and model-specific availability.

## Electrical energy calculation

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
  and target temperatures, and the [availability conditions](docs/entities.md#controls).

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
