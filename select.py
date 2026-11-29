"""Select platform for Emmeti Mirai (configuration choices)."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN, REGISTERS_BY_ENTITY_TYPE
from .coordinator import EmmetiMiraiCoordinator
from .entity_base import EmmetiMiraiEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator: EmmetiMiraiCoordinator = hass.data[DOMAIN][entry.entry_id]
    registers = REGISTERS_BY_ENTITY_TYPE.get("select", [])
    async_add_entities(EmmetiMiraiSelect(coordinator, entry, reg) for reg in registers)


class EmmetiMiraiSelect(EmmetiMiraiEntity, SelectEntity):
    def __init__(self, coordinator, config_entry, register) -> None:
        super().__init__(coordinator, config_entry, register)
        self._options_map: dict[int, str] = register.get("options", {})
        self._reverse_map: dict[str, int] = {v: k for k, v in self._options_map.items()}
        self._attr_options = list(self._options_map.values())

    @property
    def current_option(self) -> str | None:
        raw = self.raw_value
        return None if raw is None else self._options_map.get(int(raw))

    async def async_select_option(self, option: str) -> None:
        raw = self._reverse_map.get(option)
        if raw is None:
            raise HomeAssistantError(f"Opzione '{option}' non valida per {self._key}")
        await self._async_write(raw)
