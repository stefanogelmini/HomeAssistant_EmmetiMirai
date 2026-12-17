"""Modbus RTU-over-TCP client wrapper for the Emmeti Mirai heat pump.

The SMART-MT controller sits behind an RS-485 <-> TCP serial server, so the
client uses pymodbus' RTU framer on a TCP socket.

Registers are split into two polling sets (see ``poll`` in const.py):
fast = live measurements, slow = configuration parameters. Each set is read in
merged contiguous blocks to keep the slow 9600-baud bus busy as little as
possible.
"""

from __future__ import annotations

import logging
import socket
import struct
import threading
from typing import Any

from pymodbus.exceptions import ModbusException
from pymodbus.framer import FramerType

from .const import MODBUS_REGISTERS, POLL_FAST, POLL_SLOW, REGISTERS_BY_KEY

_LOGGER = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Block read configuration
# Gaps between real registers are read but discarded (unused SMART-MT
# addresses answer with filler values, not with exceptions).
# ---------------------------------------------------------------------------
MAX_BLOCK_GAP = 20  # max address gap to still merge into one block
# The SMART-MT answers exception 3 (illegal data value) to long reads: 46 registers
# work, 65 do not. Keep a margin; a failing block is retried in two halves.
MAX_BLOCK_SIZE = 40


def _build_blocks(registers: list[dict]) -> list[tuple[int, int]]:
    """Return (start_address, count) blocks covering the given holding registers."""
    holding = sorted(
        (r for r in registers if r["register_type"] == "holding"),
        key=lambda r: r["register"],
    )
    if not holding:
        return []

    blocks: list[tuple[int, int]] = []
    start = holding[0]["register"]
    end = start + _word_count(holding[0]["data_type"]) - 1

    for reg in holding[1:]:
        addr = reg["register"]
        last = addr + _word_count(reg["data_type"]) - 1
        if addr - end <= MAX_BLOCK_GAP and (last - start + 1) <= MAX_BLOCK_SIZE:
            end = max(end, last)
        else:
            blocks.append((start, end - start + 1))
            start, end = addr, last
    blocks.append((start, end - start + 1))
    return blocks


def _word_count(data_type: str) -> int:
    return 2 if data_type in ("int32", "uint32", "float32") else 1


def _regs_for_poll(poll: str) -> list[dict]:
    return [
        r
        for r in MODBUS_REGISTERS
        if r["register_type"] != "derived" and r.get("poll", POLL_FAST) == poll
    ]


# Pre-computed block layouts (static – registers don't change at runtime)
_BLOCKS: dict[str, list[tuple[int, int]]] = {
    POLL_FAST: _build_blocks(_regs_for_poll(POLL_FAST)),
    POLL_SLOW: _build_blocks(_regs_for_poll(POLL_SLOW)),
}

# Registers indexed by address for mapping block results
_REG_BY_ADDRESS: dict[int, dict] = {
    r["register"]: r for r in MODBUS_REGISTERS if r["register_type"] == "holding"
}


# ---------------------------------------------------------------------------
# Value encoding / decoding helpers
# ---------------------------------------------------------------------------


def _decode_value(
    raw_words: list[int], data_type: str, scale: float, offset: float, word_order: str = "big"
) -> Any:
    if data_type == "bool":
        return bool(raw_words[0])
    if data_type == "int16":
        v = struct.unpack(">h", struct.pack(">H", raw_words[0] & 0xFFFF))[0]
        return round(v * scale + offset, 4)
    if data_type == "uint16":
        return round((raw_words[0] & 0xFFFF) * scale + offset, 4)
    if data_type in ("int32", "uint32", "float32"):
        hi, lo = (raw_words[1], raw_words[0]) if word_order == "little" else raw_words[:2]
        combined = ((hi & 0xFFFF) << 16) | (lo & 0xFFFF)
        if data_type == "int32":
            v = struct.unpack(">i", struct.pack(">I", combined))[0]
        elif data_type == "uint32":
            v = combined
        else:
            v = struct.unpack(">f", struct.pack(">I", combined))[0]
        return round(v * scale + offset, 4)
    return raw_words[0]


def _encode_value(
    value: Any, data_type: str, scale: float, offset: float = 0, word_order: str = "big"
) -> list[int]:
    if data_type == "bool":
        return [1 if value else 0]
    raw = (value - offset) / scale if scale else value - offset
    if data_type == "float32":
        words = list(struct.unpack(">HH", struct.pack(">f", float(raw))))
    else:
        raw = int(round(raw))  # round, never truncate (20.3 / 0.1 = 202.999…)
        if data_type == "int16":
            return [struct.unpack(">H", struct.pack(">h", raw))[0]]
        if data_type == "uint16":
            return [raw & 0xFFFF]
        if data_type == "int32":
            words = list(struct.unpack(">HH", struct.pack(">i", raw)))
        elif data_type == "uint32":
            words = list(struct.unpack(">HH", struct.pack(">I", raw & 0xFFFFFFFF)))
        else:
            return [raw & 0xFFFF]
    return words[::-1] if word_order == "little" else words


def _decode_register(reg: dict, raw_words: list[int]) -> Any:
    return _decode_value(
        raw_words, reg["data_type"], reg["scale"], reg["offset"], reg.get("word_order", "big")
    )


def decode_blocks(blocks: dict[int, list[int]]) -> dict[str, Any]:
    """Map raw block reads {start_address: words} to {key: value}."""
    data: dict[str, Any] = {}
    for start_addr, words in blocks.items():
        for offset in range(len(words)):
            reg = _REG_BY_ADDRESS.get(start_addr + offset)
            if reg is None:
                continue  # gap filler word
            needed = _word_count(reg["data_type"])
            if offset + needed > len(words):
                _LOGGER.warning("Register %s extends beyond block boundary", reg["key"])
                continue
            try:
                data[reg["key"]] = _decode_register(reg, words[offset : offset + needed])
            except Exception as exc:  # noqa: BLE001
                _LOGGER.error("Decode error for %s: %s", reg["key"], exc)
    return data


def resolve_bounds(reg: dict, data: dict[str, Any]) -> tuple[float | None, float | None]:
    """Return the effective (min, max) of a register, applying min_key/max_key."""
    low = reg.get("min_value")
    high = reg.get("max_value")
    for ref_field, is_min in (("min_key", True), ("max_key", False)):
        ref = reg.get(ref_field)
        ref_value = data.get(ref) if ref else None
        if ref_value is None:
            continue
        if is_min:
            low = ref_value if low is None else max(low, ref_value)
        else:
            high = ref_value if high is None else min(high, ref_value)
    return low, high


def validate_write(key: str, value: Any, data: dict[str, Any]) -> Any:
    """Return the value to write, or raise ValueError if it is not allowed."""
    reg = REGISTERS_BY_KEY.get(key)
    if reg is None or not reg.get("writable"):
        raise ValueError(f"{key} is not a writable register")
    if reg["entity_type"] in ("switch",) or reg["data_type"] == "bool":
        return 1 if value else 0
    if reg["entity_type"] == "select":
        if int(value) not in reg.get("options", {}):
            raise ValueError(f"{value} is not a valid option for {key}")
        return int(value)
    value = float(value)
    low, high = resolve_bounds(reg, data)
    if low is not None and value < low - 1e-9:
        raise ValueError(f"{key}={value} below minimum {low}")
    if high is not None and value > high + 1e-9:
        raise ValueError(f"{key}={value} above maximum {high}")
    return value


def _tcp_reachable(host: str, port: int, timeout: float = 5.0) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def _call_modbus(fn, address: int, count: int, slave_id: int):
    """Call a pymodbus read function trying all known keyword variants."""
    for kwargs in [
        {"count": count, "slave": slave_id},
        {"count": count, "device_id": slave_id},
        {"count": count},
    ]:
        try:
            return fn(address, **kwargs)
        except TypeError:
            continue
    return fn(address, count, slave_id)


# ---------------------------------------------------------------------------
# Main client
# ---------------------------------------------------------------------------


class EmmetiModbusClient:
    """RTU-over-TCP Modbus client for the Emmeti Mirai heat pump.

    All methods are blocking: call them from Home Assistant's executor.
    A lock serialises polling and writes on the single pymodbus client.
    """

    def __init__(self, host: str, port: int, slave_id: int) -> None:
        self._host = host
        self._port = port
        self._slave_id = slave_id
        self._client = None
        self._lock = threading.Lock()

    def _get_client(self):
        if self._client is None:
            from pymodbus.client import ModbusTcpClient

            self._client = ModbusTcpClient(
                self._host,
                port=self._port,
                timeout=5,
                framer=FramerType.RTU,
            )
        return self._client

    def _ensure_connected(self) -> bool:
        c = self._get_client()
        return True if c.connected else c.connect()

    def test_connection(self) -> bool:
        """Quick TCP reachability check (used by config flow)."""
        return _tcp_reachable(self._host, self._port)

    def close(self) -> None:
        with self._lock:
            self._close_unlocked()

    def _close_unlocked(self) -> None:
        if self._client:
            try:
                self._client.close()
            except Exception:  # noqa: BLE001
                pass
            self._client = None

    def _read_block(self, start: int, count: int, quiet: bool = False) -> list[int] | None:
        log = _LOGGER.debug if quiet else _LOGGER.warning
        fn = self._get_client().read_holding_registers
        try:
            result = _call_modbus(fn, start, count, self._slave_id)
        except Exception as exc:  # noqa: BLE001
            log("Block read error at addr=%s count=%s: %s", start, count, exc)
            return None
        if result is None or result.isError():
            log("Block read returned error at addr=%s count=%s: %s", start, count, result)
            return None
        return list(result.registers)

    def _read_span(self, start: int, count: int, raw: dict[int, list[int]], depth: int = 0) -> None:
        """Read a block into ``raw``; on failure retry it split in two halves."""
        can_split = count > 1 and depth < 2
        words = self._read_block(start, count, quiet=can_split)
        if words is not None:
            raw[start] = words
            return
        if can_split:
            half = count // 2
            self._read_span(start, half, raw, depth + 1)
            self._read_span(start + half, count - half, raw, depth + 1)

    def _read_individual(self, poll: str) -> dict[str, Any]:
        """Read non-holding registers (coil, discrete, input) of a polling set."""
        regs = [r for r in _regs_for_poll(poll) if r["register_type"] != "holding"]
        if not regs:
            return {}
        c = self._get_client()
        fn_map = {
            "input": c.read_input_registers,
            "coil": c.read_coils,
            "discrete_input": c.read_discrete_inputs,
        }
        data: dict[str, Any] = {}
        for reg in regs:
            try:
                result = _call_modbus(
                    fn_map[reg["register_type"]],
                    reg["register"],
                    _word_count(reg["data_type"]),
                    self._slave_id,
                )
                if result is None or result.isError():
                    _LOGGER.warning("Read error for %s: %s", reg["key"], result)
                    continue
                raw = result.registers if hasattr(result, "registers") else [int(result.bits[0])]
                data[reg["key"]] = _decode_register(reg, raw)
            except Exception as exc:  # noqa: BLE001
                _LOGGER.error("Read error for %s: %s", reg["key"], exc)
        return data

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def read(self, poll: str) -> dict[str, Any]:
        """Read one polling set ("fast" or "slow") and return key -> value."""
        with self._lock:
            blocks = _BLOCKS[poll]
            raw: dict[int, list[int]] = {}
            for attempt in (1, 2):
                if not self._ensure_connected():
                    raise ConnectionError(f"Cannot connect to {self._host}:{self._port}")
                for start, count in blocks:
                    self._read_span(start, count, raw)
                if raw or not blocks:
                    break
                # Nothing answered: the serial server may have dropped our socket
                # (it keeps one client at a time). Reconnect and retry once.
                self._close_unlocked()
                if attempt == 2:
                    raise ConnectionError(f"No answer from {self._host}:{self._port} ({poll})")
            data = decode_blocks(raw)
            data.update(self._read_individual(poll))
        _LOGGER.debug("read(%s): %d values", poll, len(data))
        return data

    def read_input_blocks(
        self, slave_id: int, blocks: list[tuple[int, int]]
    ) -> dict[int, list[int]]:
        """Read input registers of another device on the same bus (e.g. SDM120).

        Uses the same socket and lock as the heat pump polling: the serial
        server serves a single TCP client, so every device on the bus must go
        through this client. Returns {start_address: words} of the blocks that
        answered; raises ConnectionError when none did.
        """
        with self._lock:
            for attempt in (1, 2):
                if not self._ensure_connected():
                    raise ConnectionError(f"Cannot connect to {self._host}:{self._port}")
                fn = self._get_client().read_input_registers
                raw: dict[int, list[int]] = {}
                for start, count in blocks:
                    try:
                        result = _call_modbus(fn, start, count, slave_id)
                    except Exception as exc:  # noqa: BLE001
                        _LOGGER.debug("Slave %s read error at %s+%s: %s", slave_id, start, count, exc)
                        continue
                    if result is None or result.isError():
                        _LOGGER.debug("Slave %s read error at %s+%s: %s", slave_id, start, count, result)
                        continue
                    raw[start] = list(result.registers)
                if raw or not blocks:
                    return raw
                self._close_unlocked()
                if attempt == 2:
                    raise ConnectionError(
                        f"No answer from slave {slave_id} at {self._host}:{self._port}"
                    )
        return {}

    def read_all(self) -> dict[str, Any]:
        """Read both polling sets (used by the standalone smoke test)."""
        data = self.read(POLL_FAST)
        data.update(self.read(POLL_SLOW))
        return data

    def read_key(self, key: str) -> Any:
        """Read a single register back."""
        reg = REGISTERS_BY_KEY[key]
        with self._lock:
            if not self._ensure_connected():
                return None
            words = self._read_block(reg["register"], _word_count(reg["data_type"]))
        return None if words is None else _decode_register(reg, words)

    def _write_words(self, address: int, words: list[int]):
        """Send one write request (caller holds the lock). Raises on socket errors."""
        if not self._ensure_connected():
            raise ConnectionError(f"Cannot connect to {self._host}:{self._port}")
        c = self._get_client()
        fn = c.write_register if len(words) == 1 else c.write_registers
        val = words[0] if len(words) == 1 else words
        for kw in [{"slave": self._slave_id}, {"device_id": self._slave_id}, {}]:
            try:
                return fn(address, val, **kw)
            except TypeError:
                continue
        return None

    def write_register(self, key: str, value: Any, current: dict[str, Any] | None = None) -> Any:
        """Validate, write and read back one register.

        Returns the value read back from the device (or the current value when
        the write was skipped because nothing changes). Raises ValueError for
        invalid values and ConnectionError/IOError when the write fails.
        """
        current = current or {}
        value = validate_write(key, value, current)
        reg = REGISTERS_BY_KEY[key]

        old = current.get(key)
        if old is not None and abs(float(old) - float(value)) < 1e-6:
            # Same value: skip the write (spares the controller's EEPROM).
            _LOGGER.debug("Write of %s skipped: value unchanged (%s)", key, value)
            return old

        words = _encode_value(
            value, reg["data_type"], reg["scale"], reg["offset"], reg.get("word_order", "big")
        )
        address = reg["register"]
        with self._lock:
            for attempt in (1, 2):
                try:
                    result = self._write_words(address, words)
                    break
                except (OSError, ConnectionError, ModbusException) as exc:
                    # Stale socket (e.g. the serial server accepted another client):
                    # reconnect and retry once.
                    self._close_unlocked()
                    if attempt == 2:
                        raise OSError(f"Write of {key}={value} at {address} failed: {exc}") from exc
                    _LOGGER.debug("Write of %s failed (%s), reconnecting", key, exc)
            if result is None or result.isError():
                raise OSError(f"Write of {key}={value} at {address} failed: {result}")
        readback = self.read_key(key)
        if readback is not None and abs(float(readback) - float(value)) > reg["scale"] / 2:
            _LOGGER.warning("Read-back of %s is %s after writing %s", key, readback, value)
        _LOGGER.info("Wrote %s = %s (read back %s)", key, value, readback)
        return readback
