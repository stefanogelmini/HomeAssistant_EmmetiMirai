"""Optional Eastron SDM120 energy meter on the same RS-485 bus as the heat pump.

The Modbus serial server in front of the SMART-MT serves one TCP client at a
time, so a second Modbus client (e.g. Home Assistant's ``modbus:`` YAML
integration) for a meter on the same bus fights with this integration for the
socket. The meter is therefore read here, through the same client and lock.

Registers: Eastron SDM120-Modbus protocol, input registers (function 04),
IEEE-754 float32, big-endian words. Only strictly contiguous parameters are
merged into one request (the meter is not guaranteed to answer reads that
span undefined addresses).
"""

from __future__ import annotations

import logging
from typing import Any

_LOGGER = logging.getLogger(__name__)

DEFAULT_SDM120_SLAVE_ID = 2
DEFAULT_SDM120_SCAN_INTERVAL = 10

CONF_SDM120_ENABLED = "sdm120_enabled"
CONF_SDM120_SLAVE_ID = "sdm120_slave_id"
CONF_SDM120_SCAN_INTERVAL = "sdm120_scan_interval"


def _p(
    key: str,
    name: str,
    register: int,
    unit: str | None,
    device_class: str | None,
    state_class: str | None,
    precision: int,
    icon: str | None = None,
) -> dict:
    return {
        "key": key,
        "name": name,
        "register": register,
        "unit": unit,
        "device_class": device_class,
        "state_class": state_class,
        "precision": precision,
        "icon": icon,
    }


# Same registers as the former modbus.yaml. Entity names are chosen so that
# "SDM120" + name gives the former entity_ids (sensor.sdm120_power, ...), which
# keeps dashboards, automations and long-term statistics.
SDM120_REGISTERS: list[dict] = [
    _p("voltage", "Voltage", 0, "V", "voltage", "measurement", 2),
    _p("current", "Current", 6, "A", "current", "measurement", 2),
    _p("power", "Power", 12, "W", "power", "measurement", 2),
    _p("cosphi", "CosPhi", 30, None, "power_factor", "measurement", 2, "mdi:cosine-wave"),
    _p("frequency", "Frequency", 70, "Hz", "frequency", "measurement", 1),
    _p("import_kwh", "Import kWh", 72, "kWh", "energy", "total_increasing", 2),
    _p("export_kwh", "Export kWh", 74, "kWh", "energy", "total_increasing", 2),
    _p("energy", "Energy", 342, "kWh", "energy", "total_increasing", 2),
]


def build_blocks(registers: list[dict]) -> list[tuple[int, int]]:
    """Return (start, count) requests merging only back-to-back float32 values."""
    blocks: list[tuple[int, int]] = []
    for addr in sorted(r["register"] for r in registers):
        if blocks and blocks[-1][0] + blocks[-1][1] == addr:
            start, count = blocks[-1]
            blocks[-1] = (start, count + 2)
        else:
            blocks.append((addr, 2))
    return blocks


SDM120_BLOCKS: list[tuple[int, int]] = build_blocks(SDM120_REGISTERS)


def decode_sdm120(raw: dict[int, list[int]], decode_float) -> dict[str, Any]:
    """Map {start_address: words} to {key: value} with ``decode_float(words)``."""
    words_by_addr: dict[int, list[int]] = {}
    for start, words in raw.items():
        for i in range(0, len(words) - 1, 2):
            words_by_addr[start + i] = words[i : i + 2]
    data: dict[str, Any] = {}
    for reg in SDM120_REGISTERS:
        words = words_by_addr.get(reg["register"])
        if words is None:
            continue
        try:
            data[reg["key"]] = round(decode_float(words), reg["precision"])
        except Exception as exc:  # noqa: BLE001
            _LOGGER.error("SDM120 decode error for %s: %s", reg["key"], exc)
    return data
