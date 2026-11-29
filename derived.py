"""Values computed from the raw registers (no Modbus access, no Home Assistant)."""

from __future__ import annotations

from typing import Any

from .const import (
    ALARM_KEYS,
    STATE_CIRCULATION,
    STATE_COOLING,
    STATE_DHW,
    STATE_HEATING,
    STATE_STANDBY,
)

# L208 "step di frequenza": 0 = off, 1 = idle request, 2 = MIN .. 11 = MAX
COMPRESSOR_MIN_STEP = 2
# Below this electrical power the compressor is considered stopped (standby ~6 W)
COMPRESSOR_MIN_POWER_W = 150


def _num(data: dict[str, Any], key: str) -> float | None:
    value = data.get(key)
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def compressor_running(data: dict[str, Any]) -> bool | None:
    step = _num(data, "step_frequenza")
    power = _num(data, "consumo_pdc")
    if step is None and power is None:
        return None
    return (step or 0) >= COMPRESSOR_MIN_STEP and (power or 0) >= COMPRESSOR_MIN_POWER_W


def operating_state(data: dict[str, Any]) -> str | None:
    """Return one of OPERATING_STATES, or None when there is no data."""
    running = compressor_running(data)
    if running is None:
        return None  # live values not read yet
    if running and data.get("uscita_204"):
        return STATE_DHW
    if running and (_num(data, "potenza_termica_raffrescamento") or 0) > 0:
        return STATE_COOLING
    if running:
        return STATE_HEATING
    if data.get("circolatore"):
        return STATE_CIRCULATION
    return STATE_STANDBY


def any_alarm(data: dict[str, Any]) -> bool | None:
    values = [data.get(k) for k in ALARM_KEYS if data.get(k) is not None]
    if not values:
        return None
    return any(bool(v) for v in values)


def delta_t(data: dict[str, Any]) -> float | None:
    t_out = _num(data, "t_acqua_uscita")
    t_in = _num(data, "t_acqua_entrata")
    if t_out is None or t_in is None:
        return None
    return round(t_out - t_in, 1)


def compute_derived(data: dict[str, Any]) -> dict[str, Any]:
    """Return the derived values keyed like their register entries."""
    return {
        "stato_funzionamento": operating_state(data),
        "compressore_attivo": compressor_running(data),
        "allarme_attivo": any_alarm(data),
        "delta_t_acqua": delta_t(data),
    }
