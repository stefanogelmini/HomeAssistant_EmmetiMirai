"""Config flow for Emmeti Mirai integration."""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry, ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.core import callback

from .const import (
    CONF_SCAN_INTERVAL,
    CONF_SLAVE_ID,
    CONF_SLOW_INTERVAL,
    DEFAULT_NAME,
    DEFAULT_PORT,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_SLAVE_ID,
    DEFAULT_SLOW_INTERVAL,
    DOMAIN,
)
from .sdm120 import (
    CONF_SDM120_ENABLED,
    CONF_SDM120_SCAN_INTERVAL,
    CONF_SDM120_SLAVE_ID,
    DEFAULT_SDM120_SCAN_INTERVAL,
    DEFAULT_SDM120_SLAVE_ID,
)

_LOGGER = logging.getLogger(__name__)


class EmmetiMiraiConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle the Emmeti Mirai configuration flow."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Handle the initial step."""
        errors: dict[str, str] = {}

        if user_input is not None:
            host = user_input[CONF_HOST]
            port = user_input[CONF_PORT]
            slave_id = user_input[CONF_SLAVE_ID]

            await self.async_set_unique_id(f"{host}:{port}:{slave_id}")
            self._abort_if_unique_id_configured()

            # Test connessione Modbus
            from .modbus_client import EmmetiModbusClient

            client = EmmetiModbusClient(host=host, port=port, slave_id=slave_id)
            try:
                connected = await self.hass.async_add_executor_job(client.test_connection)
                if not connected:
                    errors["base"] = "cannot_connect"
            except Exception:
                _LOGGER.exception("Unexpected error during connection test")
                errors["base"] = "unknown"
            finally:
                await self.hass.async_add_executor_job(client.close)

            if not errors:
                return self.async_create_entry(
                    title=f"{DEFAULT_NAME} ({host})",
                    data=user_input,
                )

        schema = vol.Schema(
            {
                vol.Required(CONF_HOST, default=""): str,
                vol.Required(CONF_PORT, default=DEFAULT_PORT): vol.All(
                    vol.Coerce(int), vol.Range(min=1, max=65535)
                ),
                vol.Required(CONF_SLAVE_ID, default=DEFAULT_SLAVE_ID): vol.All(
                    vol.Coerce(int), vol.Range(min=1, max=247)
                ),
                vol.Required(CONF_SCAN_INTERVAL, default=DEFAULT_SCAN_INTERVAL): vol.All(
                    vol.Coerce(int), vol.Range(min=5, max=3600)
                ),
            }
        )

        return self.async_show_form(
            step_id="user",
            data_schema=schema,
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Return the options flow."""
        return EmmetiMiraiOptionsFlow()


class EmmetiMiraiOptionsFlow(OptionsFlow):
    """Handle Emmeti Mirai options."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Manage the options."""
        errors: dict[str, str] = {}
        if user_input is not None:
            if user_input.get(CONF_SDM120_ENABLED) and user_input.get(
                CONF_SDM120_SLAVE_ID
            ) == user_input.get(CONF_SLAVE_ID):
                errors[CONF_SDM120_SLAVE_ID] = "same_slave_id"
            else:
                return self.async_create_entry(title="", data=user_input)

        current = self.config_entry.options or self.config_entry.data

        schema = vol.Schema(
            {
                vol.Required(
                    CONF_SCAN_INTERVAL,
                    default=int(current.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)),
                ): vol.All(vol.Coerce(int), vol.Range(min=5, max=3600)),
                vol.Required(
                    CONF_SLOW_INTERVAL,
                    default=int(current.get(CONF_SLOW_INTERVAL, DEFAULT_SLOW_INTERVAL)),
                ): vol.All(vol.Coerce(int), vol.Range(min=60, max=3600)),
                vol.Required(
                    CONF_SLAVE_ID,
                    default=int(current.get(CONF_SLAVE_ID, DEFAULT_SLAVE_ID)),
                ): vol.All(vol.Coerce(int), vol.Range(min=1, max=247)),
                vol.Required(
                    CONF_SDM120_ENABLED,
                    default=bool(current.get(CONF_SDM120_ENABLED, False)),
                ): bool,
                vol.Required(
                    CONF_SDM120_SLAVE_ID,
                    default=int(current.get(CONF_SDM120_SLAVE_ID, DEFAULT_SDM120_SLAVE_ID)),
                ): vol.All(vol.Coerce(int), vol.Range(min=1, max=247)),
                vol.Required(
                    CONF_SDM120_SCAN_INTERVAL,
                    default=int(
                        current.get(CONF_SDM120_SCAN_INTERVAL, DEFAULT_SDM120_SCAN_INTERVAL)
                    ),
                ): vol.All(vol.Coerce(int), vol.Range(min=2, max=3600)),
            }
        )

        return self.async_show_form(step_id="init", data_schema=schema, errors=errors)
