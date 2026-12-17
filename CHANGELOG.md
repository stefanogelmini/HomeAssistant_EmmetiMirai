# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.3.0] - 2026-12-17

### Added
- Optional Eastron SDM120 meter on the same RS-485 bus (options: enable, slave ID,
  poll interval, default slave 2 every 10 s). It is read through the integration's own
  Modbus client, because the serial server serves one TCP client at a time and HA's
  `modbus:` integration on the same gateway made the heat pump drop out ("Broken pipe").
  New device "SDM120" with voltage, current, power, power factor, frequency and energy
  (import, export, total); entity_ids `sensor.sdm120_*` match the former `modbus:` YAML.

## [1.2.1] - 2026-12-04

### Added
- `brand/`: Emmeti logo and icon (light and dark theme), shown by Home Assistant 2026.3
  or later. Older versions ignore the folder.

## [1.2.0] - 2026-11-29

### Added
- `ha_config/dashboards/emmeti_mirai_tablet.yaml`: "PDC Tablet" dashboard for a wall
  tablet (1340×800 landscape).
  - **Ora:** animated operating state, electricity → heat flow with live COP, gauges
    (COP, DHW, compressor capacity), coloured temperature tiles and a 24 h temperature
    chart.
  - **Storico:** daily kWh (electric vs thermal) with daily COP, 48 h power, 30-day
    energy.
  - **Comandi:** large touch controls (DHW, comfort, PV optimisation, compressor bands)
    and the screed set-point curve drawn as in the manual (§8.3), overlaid with the
    actual return set point and the real return temperature.
  - Requires the HACS cards `button-card`, `apexcharts-card` and `gauge-card-pro`.

## [1.1.0] - 2026-11-29

### Added
- Register map rebuilt from the Emmeti manual 99002534C (chapter 7.2) and verified
  against a live EH1015DC-F: 134 entities (was 65).
- `time` platform for the h:min parameters (stored as minutes after midnight):
  comfort/attenuation, P2–P4 screed curve points, compressor bands F2–F4, DHW slots,
  anti-legionella.
- Compressor capacity bands F1–F4, climatic curve (C553–C558), DHW modulation target
  (C706), power-limit reference (C600), dehumidifier, secondary generator, anti-freeze
  and other *Service* parameters (config category, disabled by default).
- Derived entities: operating state, compressor running, any alarm active, ΔT.
- Separate fast/slow polling: live values every scan interval, parameters every
  `slow_interval` (new option, default 600 s) and right after each write.
- Write safety: manual ranges, dynamic bounds between parameters (`min_key`/`max_key`),
  write skipped when the value does not change, read-back after every write.
- `ha_config/`: "Pompa di calore" dashboard and a package with photovoltaic
  surplus optimisation (DHW and screed boost), kWh meters and daily/monthly COP.
- Snapshot replay checks in `test_integration.py`.

### Changed
- I/O states and alarms are now `binary_sensor` entities (previously `sensor`).
- Corrected ranges: heating P1–P4 14–40 °C (was 20–60), cooling P1–P4 10–30 °C
  (was 7–25), DHW set points 10–55 °C (was 40–70).
- C601 power limit is shown as a raw read-only value until its scale is verified.
- Stale entities of removed or moved registers are removed from the entity registry.

### Fixed
- Encoding truncated instead of rounding (e.g. 20.3 °C was written as 20.2 °C).
- Polling and writes could overlap on the same pymodbus client (now serialised).
- Block reads are limited to 40 registers: the SMART-MT answers exception 3 to longer
  reads (65 registers fail, 46 work); a failing block is retried in two halves.
- Reads and writes reconnect and retry once when the serial server has dropped the
  socket (it serves one TCP client at a time).

### Removed
- `offset_acqua_uscita` / `offset_acqua_entrata` (addresses 8996/8997 are not offsets)
  and `ingresso_100` (duplicate of the DHW temperature).

## [1.0.0] - 2026-03-31

### Added
- Initial release of Emmeti Mirai Home Assistant integration
- Full Modbus TCP RTU support for Emmeti Mirai heat pump
- Config flow UI for easy setup
- Support for sensor, binary_sensor, number, select, and switch platforms
- Italian and English translations
- Customizable polling interval (5-3600s)
- Home Assistant UI configuration (no YAML required)
- Comprehensive entity definitions in const.py
- Custom SVG icon for the integration

### Features
- Temperature monitoring (ambient, outlet, inlet, ACS)
- Energy consumption tracking
- COP (Coefficient of Performance) monitoring
- Compressor hour tracking
- Setpoint temperature control
- Comfort/eco mode selection
- Humidity monitoring
- Manual switchable functions (resistor, circulation pump, solar central)
