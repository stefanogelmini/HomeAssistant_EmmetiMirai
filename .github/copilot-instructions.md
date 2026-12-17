# Copilot instructions for Emmeti Mirai

Self-contained summary. Full details: [AGENTS.md](../AGENTS.md) (shared rules) and [CLAUDE.md](../CLAUDE.md).

## Project shape

- Home Assistant custom integration (`emmeti_mirai`) for an Emmeti Mirai SMI heat pump (SMART-MT controller) over **Modbus RTU-over-TCP** (RS-485 serial server, 9600 8E1, slave 1). Python 3.11+, HA 2024.1+, `pymodbus>=3.0.0`.
- Source is flat in the repo root and is deployed as `custom_components/emmeti_mirai/`. `ha_config/` contains two YAML dashboards (desktop with core cards only; tablet with button-card/apexcharts-card/gauge-card-pro) and a package (PV optimisation, kWh, COP) for the HA config folder.
- `brand/` holds the Emmeti logo/icon PNGs, served by HA ≥ 2026.3 from the integration folder (fixed file names; deploy it with the code).
- Register map: Emmeti manual 99002534C chapter 7.2, corrected with live readings (`# errata` in `const.py`).

## Commands

```powershell
# Smoke test (plain script). Run from the PARENT of a folder named emmeti_mirai,
# in an env with homeassistant + pymodbus; NEVER from the repo root:
python -m emmeti_mirai.test_integration
python -m emmeti_mirai.test_integration --host 192.168.1.100 --port 502 --slave 1

black <files> ; isort <files>
flake8 . --count --select=E9,F63,F7,F82 --show-source --statistics   # CI fails on this only
python -m build
```

## Architecture

- **Data path:** `const.MODBUS_REGISTERS` (dicts built by helpers) → `modbus_client.EmmetiModbusClient` (locked bus, fast/slow block reads, rounding codec, `validate_write`, unchanged-value write skip, read-back) → `coordinator.EmmetiMiraiCoordinator` (fast every scan interval, slow every `slow_interval`, `derived.compute_derived`, `async_write`).
- **Platforms:** `sensor`, `binary_sensor`, `number` (dynamic bounds), `select`, `switch` and `time` (minutes after midnight), all built from `REGISTERS_BY_ENTITY_TYPE` and sharing `entity_base.EmmetiMiraiEntity` (unique ID `{entry_id}_{key}`, category, enabled default).
- **`__init__.py`** removes stale registry entries.
- **Optional SDM120 meter** (`sdm120.py`, options `sdm120_enabled`/`sdm120_slave_id`/`sdm120_scan_interval`): same bus, slave 2 by default, read by `coordinator.SDM120Coordinator` through the **same** client (`read_input_blocks`) every 10 s. Separate device "SDM120", unique ID `{entry_id}_sdm120_{key}`, entity IDs `sensor.sdm120_<key>`.

## Rules

- **New entities** are entries in `MODBUS_REGISTERS` with all required fields. Writable ⇒ `holding`/`coil` + `poll: "slow"`.
- **Service-password parameters** use `service=True`: config category, disabled.
- **Keep keys and existing entity names stable**, because HA automations use their entity IDs.
- **Don't change addresses or make parameters writable** without manual plus live evidence. Unused addresses return filler values, not errors. C601/C602/C604 stay raw and read-only until their scale is verified.
- **Translations:** update `strings.json` and `translations/{en,it}.json` together.
- **README tables:** regenerate the "Entità create" tables when the register map changes.
- **Version bump:** `manifest.json`, `pyproject.toml`, `setup.py`, `CHANGELOG.md`, tag `vX.Y.Z`.

## Traps

- **Stdlib shadowing:** `time.py` and `select.py` are HA platform names that shadow the stdlib if Python runs with the repo root as cwd or script dir.
- **Gateway:** it speaks RTU framing, not Modbus-TCP MBAP.
- **Gateway limits:** it serves one TCP client at a time (so other devices on the bus, like the SDM120, must be read by this integration, never by HA's `modbus:`), and the SMART-MT rejects reads longer than ~46 registers (`MAX_BLOCK_SIZE = 40`).
- **Entity IDs come from names.** The `ha_config/` dashboard and package depend on them, and YAML `utility_meter` without tariffs uses `name`, not the key.
- **HACS:** `hacs.json` has `content_in_root: true`.
- **Wiki:** `HomeAssistant_EmmetiMirai.wiki` is a git submodule.
- **Context files:** keep `CLAUDE.md`, `AGENTS.md` and this file in sync.
