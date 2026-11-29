"""Number platform for Emmeti Mirai (writable parameters)."""

from __future__ import annotations

from homeassistant.components.number import NumberDeviceClass, NumberEntity, NumberMode
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN, REGISTERS_BY_ENTITY_TYPE
from .coordinator import EmmetiMiraiCoordinator
from .entity_base import EmmetiMiraiEntity
from .modbus_client import resolve_bounds


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator: EmmetiMiraiCoordinator = hass.data[DOMAIN][entry.entry_id]
    registers = REGISTERS_BY_ENTITY_TYPE.get("number", [])
    async_add_entities(EmmetiMiraiNumber(coordinator, entry, reg) for reg in registers)


class EmmetiMiraiNumber(EmmetiMiraiEntity, NumberEntity):
    _attr_mode = NumberMode.BOX

    def __init__(self, coordinator, config_entry, register) -> None:
        super().__init__(coordinator, config_entry, register)
        self._attr_native_unit_of_measurement = register.get("unit")
        self._attr_native_step = register.get("step", 1)
        dc = register.get("device_class")
        if dc:
            try:
                self._attr_device_class = NumberDeviceClass(dc)
            except ValueError:
                self._attr_device_class = None

    def _bounds(self) -> tuple[float, float]:
        low, high = resolve_bounds(self._register, self.coordinator.data or {})
        return (
            low if low is not None else self._register.get("min_value", 0),
            high if high is not None else self._register.get("max_value", 100),
        )

    @property
    def native_min_value(self) -> float:
        return self._bounds()[0]

    @property
    def native_max_value(self) -> float:
        return self._bounds()[1]

    @property
    def native_value(self) -> float | None:
        return self.raw_value

    async def async_set_native_value(self, value: float) -> None:
        await self._async_write(value)
