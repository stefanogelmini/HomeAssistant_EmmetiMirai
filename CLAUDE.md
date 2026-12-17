# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

@AGENTS.md

## Claude Code notes

- **Live instance via MCP.** The live Home Assistant instance is reachable through the `Home Assistant Stefano` MCP tools. The integration is installed there (config entry "Emmeti Mirai (192.168.1.200)"). The old YAML Modbus hub (`modbus.yaml`, `sensor.pdc_*`) is disabled, so use the `*.emmeti_mirai_*` entities. Use `render_template` to read values, and `homeassistant.check_config` / `homeassistant.restart` via `call_action`.
- **HA config share.** The HA config folder is mounted as `Z:` (`\\192.168.1.163\config`).
  - Deploy = since 1.3.0 the live instance installs the integration from HA's **Marketplace** (custom repository `stefanogelmini/HomeAssistant_EmmetiMirai`). Release flow: bump the version, commit, tag `vX.Y.Z`, push, `gh release create`, then update from the Marketplace and restart HA. `ha_config/*` is still copied by hand to `Z:\dashboards\` / `Z:\packages\`.
  - A manual copy to `Z:\custom_components\emmeti_mirai\` is only for a quick live test; the next Marketplace update overwrites it. Back up outside `custom_components` first: a second folder with the same `manifest.json` domain would load twice.
- **Talking to the gateway.** The Modbus gateway (192.168.1.200:502) can be read directly with RTU frames (with CRC; strip the ~6-byte prefix from replies), and it answers while HA is polling. It serves one TCP client at a time, though, so a direct read drops HA's socket for one poll. Only read, and never while testing an HA write. Don't write to the device or change HA config unless asked.
- **Shell.** The shell is Windows (PowerShell primary, Git Bash available); the repo is at `H:\Emmeti_Mirai`. The Bash tool resets cwd to the repo root, so always `cd` elsewhere (e.g. the scratchpad) before running Python.
