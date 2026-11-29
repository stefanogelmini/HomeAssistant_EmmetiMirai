"""Base entity for Emmeti Mirai."""

from __future__ import annotations

from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DEFAULT_NAME, DOMAIN
from .coordinator import EmmetiMiraiCoordinator

_CATEGORIES = {"config": EntityCategory.CONFIG, "diagnostic": EntityCategory.DIAGNOSTIC}


class EmmetiMiraiEntity(CoordinatorEntity[EmmetiMiraiCoordinator]):
    """Base class shared by all Emmeti Mirai entities."""

    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: EmmetiMiraiCoordinator,
        config_entry: ConfigEntry,
        register: dict,
    ) -> None:
        super().__init__(coordinator)
        self._register = register
        self._key = register["key"]
        self._config_entry = config_entry
        self._attr_unique_id = f"{config_entry.entry_id}_{self._key}"
        self._attr_name = register["name"]
        self._attr_entity_category = _CATEGORIES.get(register.get("category"))
        self._attr_entity_registry_enabled_default = register.get("enabled_default", True)
        if register.get("icon"):
            self._attr_icon = register["icon"]

    @property
    def raw_value(self) -> Any:
        """Current value of this entity's register (None when unknown)."""
        if not self.coordinator.data:
            return None
        return self.coordinator.data.get(self._key)

    @property
    def available(self) -> bool:
        return super().available and self.raw_value is not None

    async def _async_write(self, value: Any) -> None:
        await self.coordinator.async_write(self._key, value)

    @property
    def device_info(self) -> DeviceInfo:
        """Return device info shared across all entities."""
        return DeviceInfo(
            identifiers={(DOMAIN, self._config_entry.entry_id)},
            name=DEFAULT_NAME,
            manufacturer="Emmeti",
            model="Mirai SMI",
            configuration_url=f"http://{self._config_entry.data['host']}",
        )
