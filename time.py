"""Time platform for Emmeti Mirai (h:min parameters).

The SMART-MT stores times of day as minutes after midnight (e.g. 420 = 07:00).
This module must be named time.py because it is the Home Assistant "time"
platform; never run scripts with the repository root as working directory,
or it would shadow Python's stdlib ``time`` module.
"""

from __future__ import annotations

from datetime import time as dt_time

from homeassistant.components.time import TimeEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN, MINUTES_PER_DAY, REGISTERS_BY_ENTITY_TYPE
from .coordinator import EmmetiMiraiCoordinator
from .entity_base import EmmetiMiraiEntity


def minutes_to_time(minutes: float | None) -> dt_time | None:
    if minutes is None:
        return None
    m = int(minutes)
    if not 0 <= m < MINUTES_PER_DAY:
        return None
    return dt_time(m // 60, m % 60)


def time_to_minutes(value: dt_time) -> int:
    return value.hour * 60 + value.minute


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator: EmmetiMiraiCoordinator = hass.data[DOMAIN][entry.entry_id]
    registers = REGISTERS_BY_ENTITY_TYPE.get("time", [])
    async_add_entities(EmmetiMiraiTime(coordinator, entry, reg) for reg in registers)


class EmmetiMiraiTime(EmmetiMiraiEntity, TimeEntity):
    @property
    def native_value(self) -> dt_time | None:
        return minutes_to_time(self.raw_value)

    async def async_set_value(self, value: dt_time) -> None:
        await self._async_write(time_to_minutes(value))
