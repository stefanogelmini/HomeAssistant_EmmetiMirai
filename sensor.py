"""Sensor platform for Emmeti Mirai."""

from __future__ import annotations

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, REGISTERS_BY_ENTITY_TYPE
from .coordinator import EmmetiMiraiCoordinator, SDM120Coordinator
from .entity_base import EmmetiMiraiEntity
from .sdm120 import SDM120_REGISTERS


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator: EmmetiMiraiCoordinator = hass.data[DOMAIN][entry.entry_id]
    registers = REGISTERS_BY_ENTITY_TYPE.get("sensor", [])
    async_add_entities(EmmetiMiraiSensor(coordinator, entry, reg) for reg in registers)
    if coordinator.sdm120 is not None:
        async_add_entities(
            SDM120Sensor(coordinator.sdm120, entry, reg) for reg in SDM120_REGISTERS
        )


class EmmetiMiraiSensor(EmmetiMiraiEntity, SensorEntity):
    def __init__(self, coordinator, config_entry, register) -> None:
        super().__init__(coordinator, config_entry, register)
        self._attr_native_unit_of_measurement = register.get("unit")
        dc = register.get("device_class")
        if dc:
            try:
                self._attr_device_class = SensorDeviceClass(dc)
            except ValueError:
                self._attr_device_class = None
        if dc == "enum":
            self._attr_options = list(register.get("options", []))
            self._attr_translation_key = register["key"]
        sc = register.get("state_class")
        if sc:
            try:
                self._attr_state_class = SensorStateClass(sc)
            except ValueError:
                self._attr_state_class = None

    @property
    def native_value(self):
        return self.raw_value


class SDM120Sensor(CoordinatorEntity[SDM120Coordinator], SensorEntity):
    """One value of the optional SDM120 meter (separate device "SDM120")."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: SDM120Coordinator, config_entry: ConfigEntry, register: dict) -> None:
        super().__init__(coordinator)
        self._key = register["key"]
        self._config_entry = config_entry
        self._attr_unique_id = f"{config_entry.entry_id}_sdm120_{self._key}"
        self._attr_name = register["name"]
        self._attr_native_unit_of_measurement = register["unit"]
        self._attr_suggested_display_precision = register["precision"]
        if register["device_class"]:
            self._attr_device_class = SensorDeviceClass(register["device_class"])
        if register["state_class"]:
            self._attr_state_class = SensorStateClass(register["state_class"])
        if register.get("icon"):
            self._attr_icon = register["icon"]

    @property
    def native_value(self):
        return (self.coordinator.data or {}).get(self._key)

    @property
    def available(self) -> bool:
        return super().available and self.native_value is not None

    @property
    def device_info(self) -> DeviceInfo:
        return DeviceInfo(
            identifiers={(DOMAIN, f"{self._config_entry.entry_id}_sdm120")},
            name="SDM120",
            manufacturer="Eastron",
            model="SDM120-Modbus",
        )
