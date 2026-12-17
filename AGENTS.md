# AGENTS.md

Shared rules for AI coding agents (Claude Code, Codex, GitHub Copilot) working in this repository.

## Project shape

- Home Assistant custom integration (`domain: emmeti_mirai`) for an Emmeti **Mirai SMI** heat pump (EH0615DC-F … EH1615DC-F, SMART-MT controller) over **Modbus RTU-over-TCP**: an RS-485 ↔ TCP serial server on the FEBOS-HP bus (9600 8E1, slave 1). pymodbus ≥ 3.0, Python 3.11+, Home Assistant 2024.1+.
- The integration source lives **flat in the repository root**; in a Home Assistant install it is deployed as `<config>/custom_components/emmeti_mirai/`.
- `ha_config/` holds files for the HA config folder, not part of the integration: `dashboards/emmeti_mirai.yaml` (YAML dashboard, core cards only), `dashboards/emmeti_mirai_tablet.yaml` (wall-tablet dashboard, 1340×800, needs the HACS cards `button-card`, `apexcharts-card`, `gauge-card-pro`) and `packages/emmeti_mirai.yaml` (PV optimisation automations, kWh meters, COP).
- The register map comes from the Emmeti manual **99002534C**, chapter 7.2 "Lista parametri" (`Manuali/`, not committed). Where its "Address" column is wrong, the live device decides (`# errata` in `const.py`).
- `brand/` holds the Emmeti logo and icon (`icon.png`, `logo.png`, `dark_logo.png`, `@2x` logos), derived from `https://emmeti.com/assets/img/logo-black.png` with a transparent background. HA ≥ 2026.3 serves them from the deployed integration folder, so deploy `brand/` too; the file names are fixed by HA.
- Metadata: `manifest.json` (HA), `hacs.json` (HACS), `pyproject.toml` + `setup.py` (packaging).

## Commands

Smoke test (a plain script, not a pytest suite — it runs at import time, uses `argparse` and `sys.exit`):

```powershell
python -m emmeti_mirai.test_integration                                   # offline checks
python -m emmeti_mirai.test_integration --host 192.168.1.100 --port 502 --slave 1   # + live read (read-only)
```

- **Where to run it:** it imports `emmeti_mirai.*` (and the package `__init__` imports `homeassistant`), so run it from the **parent** of a folder named `emmeti_mirai`, in an environment with `homeassistant` and `pymodbus` installed.
- **Windows:** `homeassistant` needs `lru-dict`, which does not build without a C compiler. Install HA with `--no-deps` plus its other requirements, and use a pure-Python `lru` stand-in for import checks.
- **What it checks:** field and address consistency of `MODBUS_REGISTERS`, encode/decode round-trips, the block layout, and a **replay of a real register snapshot** (expected decoded values, derived values, write validation).

Lint / format (config in `pyproject.toml`: line length 100, isort profile `black`). Run them with absolute paths from **outside** the repo root (see the trap about module names):

```powershell
black <files> ; isort <files>
flake8 . --count --select=E9,F63,F7,F82 --show-source --statistics   # what CI fails on
flake8 . --count --exit-zero --max-complexity=10 --max-line-length=100 --statistics
python -m build    # output in dist/
```

CI (`.github/workflows/python-lint.yml`, Python 3.11) only fails on the strict flake8 pass. `black --check` runs with `continue-on-error`, and isort is installed but not run.

## Architecture

Data flows one way: **`const.MODBUS_REGISTERS` → `modbus_client` → `coordinator` (+ `derived`) → platform entities**; writes go back through `coordinator.async_write`.

- **`const.py`** is the single source of truth.
  - `MODBUS_REGISTERS` is a list of dicts built by helpers (`_temp`, `_set_temp`, `_set_num`, `_time`, `_binary`, `_alarm`, `_select`, `_switch`, `_derived`), plus the lookups `REGISTERS_BY_KEY` and `REGISTERS_BY_ENTITY_TYPE`.
  - Platforms never declare their own register lists; adding an entity means adding an entry here.
- **`modbus_client.py`** wraps a synchronous pymodbus client in `EmmetiModbusClient`, with a `threading.Lock` around every bus access.
  - Registers are split by `poll` into **fast** (live values) and **slow** (parameters). Each set is read in merged blocks built by `_build_blocks` (`MAX_BLOCK_GAP=20`, `MAX_BLOCK_SIZE=40`). A failing block is retried split in two halves.
  - It also owns the decode/encode helpers (`word_order` for 32-bit values; encode **rounds**), `decode_blocks`, `resolve_bounds` and `validate_write` (range plus `min_key`/`max_key`), and `_call_modbus`. `_call_modbus` tries the `slave` / `device_id` keyword variants across pymodbus versions; keep it when adding calls.
  - `write_register` skips writes when the value does not change, which spares the SMART-MT EEPROM, and reads the value back.
- **`coordinator.py`** reads the fast set on every poll and the slow set every `slow_interval` (option, default 600 s). It merges both and adds `derived.compute_derived()`. `async_write()` validates, writes, then publishes the read-back value with `async_set_updated_data`, without a full refresh.
- **`derived.py`** holds pure functions (no HA) for operating state, compressor running, any alarm, and ΔT.
- **`__init__.py`** builds the client and coordinator, does the first refresh (a failure is only logged), and forwards to `PLATFORMS` (including `time`). It also **removes registry entries of this config entry whose `(domain, unique_id)` no longer exists**, so moving a register to another platform orphans nothing.
- **`config_flow.py`** handles setup and options (scan interval 5–3600 s, slow interval 60–3600 s, slave ID, optional SDM120: enabled, slave ID ≠ heat pump's, interval 2–3600 s).
- **`sdm120.py`** (no HA imports): optional Eastron SDM120 meter on the same bus, slave 2 by default. Input registers, float32; only back-to-back values are merged into one request. `SDM120Coordinator` (in `coordinator.py`) reads it through the **same** `EmmetiModbusClient` (`read_input_blocks`, same lock) every `sdm120_scan_interval` (default 10 s), so a meter fault never makes the heat pump unavailable. Entities: device "SDM120", unique ID `f"{entry_id}_sdm120_{key}"`, names chosen so the entity_ids are `sensor.sdm120_<key>` (the ids of the former `modbus:` YAML). Never read another device on this gateway with a second client.
- **`entity_base.py`** defines `EmmetiMiraiEntity`: unique ID `f"{entry_id}_{key}"`, one shared device `(DOMAIN, entry_id)`, entity category, enabled-by-default and icon taken from the register dict.
- **Platform modules** are thin adapters: `sensor.py`, `binary_sensor.py`, `number.py` (dynamic min/max via `resolve_bounds`), `select.py`, `switch.py`, and `time.py` (minutes after midnight ↔ `datetime.time`).
- **Not wired in:** `template_manager.py` and `hourly_setpoints.py` are old standalone prototypes; nothing imports them.
- **UI text:** `strings.json` + `translations/en.json` + `translations/it.json` (options and states of the enum sensor). Update all three together.

## Register-map rules

- **Required fields:** `key`, `name`, `register`, `register_type` (`holding|input|coil|discrete_input|derived`), `data_type` (`int16|uint16|int32|uint32|float32|bool`), `scale`, `offset`, `unit`, `device_class`, `state_class`, `entity_type` (`sensor|binary_sensor|number|select|switch|time`), `writable`.
- **Optional fields:** `poll`, `category`, `enabled_default`, `service`, `icon`, `min_value`/`max_value`/`step`, `min_key`/`max_key`, `options`, `word_order`.
- **Writable entries** must be `holding`/`coil` with `poll: "slow"`.
- **Times** are minutes after midnight (verified: C520 = 420 = 07:00).
- **Service parameters** (`service=True`, protected by the SMART-MT service password) default to category `config` and disabled.
- **`key` is stable API:** it is the coordinator data key and the unique-ID suffix, and HA automations reference the derived entity IDs (e.g. `number.emmeti_mirai_acs_temperatura_mantenimento`). Don't rename keys or entity names of existing entities.
- **Addresses are device-specific.** Don't change them, or make a parameter writable, without the manual plus live evidence.
- **Unused addresses** answer with filler values (progressive counters such as 16414–16427 = 15…28), not with Modbus exceptions. A plausible-looking value is no proof that a register is real.
- **Unverified scale:** C601/C602/C604 are exposed raw and read-only, and C552 is not exposed, because their scale does not match the manual. Make them writable only after comparing with the Emmeti app.

## Known traps

- **Module names shadow the stdlib.** The root is the package and contains `time.py` and `select.py`, both required HA platform names. Any Python started with the repo root as working directory or script directory gets them instead of the stdlib (`import select` breaks asyncio). Run scripts, tests and tools from elsewhere.
- **Gateway framing.** It is **RTU over TCP**: plain Modbus-TCP (MBAP) requests time out. It also prepends ~6 garbage bytes to replies, which pymodbus' RTU framer tolerates.
- **SMART-MT read limit.** It answers Modbus exception 3 to reads longer than ~46 registers (65 fail). Keep `MAX_BLOCK_SIZE` ≤ 40; the test enforces ≤ 46.
- **One TCP client at a time.** The serial server serves a single TCP client: a second connection (a diagnostic script, the Emmeti app) silently kills HA's socket. The client reconnects and retries once, but avoid direct reads while testing HA writes. The same RS-485 bus also has an SDM120 meter at slave 2, read by this integration (option) — not by HA's `modbus:` integration, which would be a second client.
- **`ha_config/` entity IDs.**
  - Entity IDs come from names. Integration entities are `<domain>.emmeti_mirai_<slugify(name)>`. YAML `utility_meter` entities without tariffs take their ID from `name`, not from the key, so the package keeps key and name identical.
  - Check every reference in the dashboard and the package against `const.py` (HA's `slugify`) after renaming anything.
- **README tables are generated.** The "Entità create" tables in the README mirror `const.py`; regenerate or update them when `MODBUS_REGISTERS` changes.
- **HACS layout.** `hacs.json` uses `"content_in_root": true` because the code sits in the repo root.
- **Wiki submodule.** `HomeAssistant_EmmetiMirai.wiki` is a git submodule (the GitHub wiki repo, see `.gitmodules`); after cloning run `git submodule update --init`.
- **Version bump.** The version is duplicated in `manifest.json`, `pyproject.toml` and `setup.py`. A release updates all three plus `CHANGELOG.md`, then gets an annotated tag `vX.Y.Z`.
- **Repository name.** The canonical repository is `github.com/stefanogelmini/HomeAssistant_EmmetiMirai`. `GITHUB_SETUP.md` and `SETUP_REPORT.md` are historical notes that still use the old `Emmeti_Mirai` name.

## Agent context files

`CLAUDE.md`, `AGENTS.md` and `.github/copilot-instructions.md` must stay in sync: when a change alters documented commands, architecture or rules, update all of them in the same change set.
