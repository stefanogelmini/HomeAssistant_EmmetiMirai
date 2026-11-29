"""DataUpdateCoordinator for Emmeti Mirai."""

from __future__ import annotations

import logging
import time as _time
from datetime import timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import DOMAIN, POLL_FAST, POLL_SLOW
from .derived import compute_derived
from .modbus_client import EmmetiModbusClient

_LOGGER = logging.getLogger(__name__)


class EmmetiMiraiCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Polls the heat pump and distributes data to all entities.

    Live measurements are read every ``scan_interval``; configuration
    parameters only every ``slow_interval`` (and right after a write).
    """

    config_entry: ConfigEntry  # type: ignore[assignment]

    def __init__(
        self,
        hass: HomeAssistant,
        client: EmmetiModbusClient,
        scan_interval: int,
        slow_interval: int,
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=timedelta(seconds=scan_interval),
        )
        self.client = client
        self._slow_interval = slow_interval
        self._slow_data: dict[str, Any] = {}
        self._last_slow: float | None = None

    def _slow_due(self) -> bool:
        return self._last_slow is None or (
            _time.monotonic() - self._last_slow >= self._slow_interval
        )

    def _read(self, include_slow: bool) -> tuple[dict[str, Any], dict[str, Any] | None]:
        fast = self.client.read(POLL_FAST)
        slow = self.client.read(POLL_SLOW) if include_slow else None
        return fast, slow

    def _merge(self, fast: dict[str, Any]) -> dict[str, Any]:
        data = {**self._slow_data, **fast}
        data.update(compute_derived(data))
        return data

    async def _async_update_data(self) -> dict[str, Any]:
        include_slow = self._slow_due()
        try:
            fast, slow = await self.hass.async_add_executor_job(self._read, include_slow)
        except ConnectionError as exc:
            raise UpdateFailed(f"Modbus connection error: {exc}") from exc
        except Exception as exc:  # pylint: disable=broad-except
            raise UpdateFailed(f"Unexpected error: {exc}") from exc
        if slow is not None:
            self._slow_data = slow
            self._last_slow = _time.monotonic()
        return self._merge(fast)

    async def async_write(self, key: str, value: Any) -> None:
        """Write one register and publish the read-back value immediately."""
        current = dict(self.data or {})
        try:
            readback = await self.hass.async_add_executor_job(
                self.client.write_register, key, value, current
            )
        except ValueError as exc:
            raise HomeAssistantError(str(exc)) from exc
        except (OSError, ConnectionError) as exc:
            raise HomeAssistantError(f"Scrittura di {key} fallita: {exc}") from exc
        if readback is None:
            # Write succeeded but read-back failed: re-read parameters next poll.
            self._last_slow = None
            await self.async_request_refresh()
            return
        if key in self._slow_data:
            self._slow_data[key] = readback
        current[key] = readback
        current.update(compute_derived(current))
        self.async_set_updated_data(current)
