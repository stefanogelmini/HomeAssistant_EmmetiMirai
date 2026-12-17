"""Emmeti Mirai Heat Pump – Home Assistant integration."""

from __future__ import annotations

import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_PORT, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er

from .const import (
    CONF_SCAN_INTERVAL,
    CONF_SLAVE_ID,
    CONF_SLOW_INTERVAL,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_SLAVE_ID,
    DEFAULT_SLOW_INTERVAL,
    DOMAIN,
    MODBUS_REGISTERS,
)
from .coordinator import EmmetiMiraiCoordinator, SDM120Coordinator
from .modbus_client import EmmetiModbusClient
from .sdm120 import (
    CONF_SDM120_ENABLED,
    CONF_SDM120_SCAN_INTERVAL,
    CONF_SDM120_SLAVE_ID,
    DEFAULT_SDM120_SCAN_INTERVAL,
    DEFAULT_SDM120_SLAVE_ID,
    SDM120_REGISTERS,
)

_LOGGER = logging.getLogger(__name__)

PLATFORMS: list[Platform] = [
    Platform.SENSOR,
    Platform.BINARY_SENSOR,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.SWITCH,
    Platform.TIME,
]


def _option(entry: ConfigEntry, key: str, default):
    return entry.options.get(key, entry.data.get(key, default))


def _remove_stale_entities(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Remove registry entries of this entry whose register no longer exists.

    Happens when a register is removed from const.py or moves to another
    platform (e.g. sensor -> binary_sensor in 1.1.0).
    """
    expected = {(reg["entity_type"], f"{entry.entry_id}_{reg['key']}") for reg in MODBUS_REGISTERS}
    if _option(entry, CONF_SDM120_ENABLED, False):
        expected |= {("sensor", f"{entry.entry_id}_sdm120_{reg['key']}") for reg in SDM120_REGISTERS}
    registry = er.async_get(hass)
    for ent in er.async_entries_for_config_entry(registry, entry.entry_id):
        if (ent.domain, ent.unique_id) not in expected:
            _LOGGER.info("Removing stale entity %s", ent.entity_id)
            registry.async_remove(ent.entity_id)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    client = EmmetiModbusClient(
        host=entry.data[CONF_HOST],
        port=entry.data[CONF_PORT],
        slave_id=_option(entry, CONF_SLAVE_ID, DEFAULT_SLAVE_ID),
    )
    coordinator = EmmetiMiraiCoordinator(
        hass,
        client,
        _option(entry, CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL),
        _option(entry, CONF_SLOW_INTERVAL, DEFAULT_SLOW_INTERVAL),
    )
    try:
        await coordinator.async_config_entry_first_refresh()
    except Exception as err:  # noqa: BLE001
        _LOGGER.warning("First refresh failed: %s", err)
    coordinator.sdm120 = None
    if _option(entry, CONF_SDM120_ENABLED, False):
        sdm120 = SDM120Coordinator(
            hass,
            client,
            _option(entry, CONF_SDM120_SLAVE_ID, DEFAULT_SDM120_SLAVE_ID),
            _option(entry, CONF_SDM120_SCAN_INTERVAL, DEFAULT_SDM120_SCAN_INTERVAL),
        )
        try:
            await sdm120.async_config_entry_first_refresh()
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning("SDM120 first refresh failed: %s", err)
        coordinator.sdm120 = sdm120
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator
    _remove_stale_entities(hass, entry)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_update_options))
    return True


async def _async_update_options(hass: HomeAssistant, entry: ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        coordinator = hass.data[DOMAIN].pop(entry.entry_id)
        await hass.async_add_executor_job(coordinator.client.close)
    return unload_ok
