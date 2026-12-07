"""DataUpdateCoordinator for SiriVision Web-Smart switches."""

from __future__ import annotations

import logging
import time
from datetime import datetime, timedelta, timezone
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, HomeAssistantError
from homeassistant.helpers.device_registry import DeviceInfo, CONNECTION_NETWORK_MAC
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import SiriVisionAuthError, SiriVisionClient, SiriVisionConnectionError
from .const import CONFIG_REFRESH_SECONDS, DOMAIN, MANUFACTURER
from .parser import (
    DeviceInfo as SwitchInfo,
    SwitchData,
    build_port_post_data,
    merge_data,
    parse_config_rows,
)

_LOGGER = logging.getLogger(__name__)


class SiriVisionCoordinator(DataUpdateCoordinator):
    """Polls the switch and derives packet rates between polls."""

    def __init__(
        self,
        hass: HomeAssistant,
        client: SiriVisionClient,
        info: SwitchInfo,
        scan_interval: int,
        enabled_ports: list[int] | None = None,
        store: Any = None,
        paused: bool = False,
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=timedelta(seconds=scan_interval),
        )
        self.client = client
        self.info = info
        self.enabled_ports = enabled_ports
        self.extended = True
        self.enable_controls = True
        self.enable_dangerous = False
        self.uid = (info.mac or client.base_url).replace(":", "").lower()
        self._previous: SwitchData | None = None
        self._previous_ts: float | None = None
        self._config_cache: dict[str, Any] = {}
        self._config_ts: float | None = None
        self._store = store
        # When paused, no HTTP request of any kind is made to the switch.
        # The embedded web server only tolerates one active management
        # session, so a background poll kicks the browser UI offline.
        self.paused = paused
        self.poll_count = 0
        self.last_poll: str | None = None
        self.ha_device_info = self._build_device_info(info)

    def _build_device_info(self, info: SwitchInfo) -> DeviceInfo:
        data: dict[str, Any] = {
            "identifiers": {(DOMAIN, self.uid)},
            "name": f"SiriVision {info.model}" if info.model else "SiriVision Switch",
            "manufacturer": MANUFACTURER,
            "model": info.model or "Web-Smart Switch",
            "configuration_url": self.client.base_url,
        }
        if info.firmware:
            data["sw_version"] = info.firmware
        if info.hardware:
            data["hw_version"] = info.hardware
        if info.mac:
            data["connections"] = {(CONNECTION_NETWORK_MAC, info.mac.upper())}
        return DeviceInfo(**data)

    def ports(self) -> list[int]:
        """Return the port numbers that should get entities."""
        available = sorted(self.data.ports) if self.data else []
        if not self.enabled_ports:
            return available
        return [port for port in available if port in self.enabled_ports]

    async def _async_update_data(self) -> SwitchData:
        if self.paused and self._previous is not None:
            _LOGGER.debug("Polling paused - serving cached data, no HTTP request")
            return self._previous
        try:
            config_html, stats_html = await self.client.async_get_port_pages()
        except SiriVisionAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except SiriVisionConnectionError as err:
            raise UpdateFailed(str(err)) from err

        now = time.monotonic()
        elapsed = (now - self._previous_ts) if self._previous_ts else 0.0
        snapshot = await self._config_snapshot(now)
        data = merge_data(
            config_html, stats_html, self.info, self._previous, elapsed, snapshot
        )
        if not data.ports:
            raise UpdateFailed("No ports found - firmware page layout may have changed")
        self._previous = data
        self._previous_ts = now
        self.poll_count += 1
        self.last_poll = datetime.now(timezone.utc).isoformat(timespec="seconds")
        return data

    async def _config_snapshot(self, now: float) -> dict[str, Any]:
        """Read the slower-changing configuration pages every few minutes."""
        if self._config_ts is not None and now - self._config_ts < CONFIG_REFRESH_SECONDS:
            return self._config_cache
        pages = await self.client.async_get_config_pages()
        snapshot = {
            key: [[cell[:40] for cell in row[:8]] for row in parse_config_rows(html)[:10]]
            for key, html in pages.items()
        }
        self._config_cache = snapshot
        self._config_ts = now
        return snapshot

    async def async_write_port(
        self,
        number: int,
        *,
        state: bool | None = None,
        speed_duplex: str | None = None,
        flow: bool | None = None,
    ) -> None:
        """Write one port, preserving all settings we are not changing."""
        data = self.data
        form = data.forms.get(number) if data else None
        port = data.ports.get(number) if data else None
        if form is None or port is None:
            raise HomeAssistantError(f"Port {number} is not writable on this firmware")
        try:
            payload = build_port_post_data(
                form, port, state=state, speed_duplex=speed_duplex, flow=flow
            )
        except ValueError as err:
            raise HomeAssistantError(str(err)) from err
        try:
            await self.client.async_write_port(payload)
        except (SiriVisionAuthError, SiriVisionConnectionError) as err:
            raise HomeAssistantError(f"Failed to write port {number}: {err}") from err
        await self.async_request_refresh()

    async def async_save_config(self) -> None:
        try:
            await self.client.async_save_config()
        except (SiriVisionAuthError, SiriVisionConnectionError) as err:
            raise HomeAssistantError(f"Failed to save switch config: {err}") from err

    async def async_clear_stats(self) -> None:
        try:
            await self.client.async_clear_stats()
        except (SiriVisionAuthError, SiriVisionConnectionError) as err:
            raise HomeAssistantError(f"Failed to clear statistics: {err}") from err
        await self.async_request_refresh()

    async def async_reboot(self) -> None:
        try:
            await self.client.async_reboot()
        except SiriVisionAuthError as err:
            raise HomeAssistantError(f"Failed to reboot switch: {err}") from err

    async def async_set_paused(self, paused: bool) -> None:
        """Suspend/resume every polling HTTP request to the switch.

        Control actions (port writes, save, clear stats) are still allowed
        while paused - they are explicit user requests, not background polls.
        The flag is persisted so a HA restart does not silently resume polling.
        """
        if self.paused == paused:
            return
        self.paused = paused
        if self._store is not None:
            await self._store.async_save({"paused": paused})
        self.async_update_listeners()
        if paused:
            _LOGGER.info("Polling paused for %s", self.client.base_url)
        else:
            _LOGGER.info("Polling resumed for %s", self.client.base_url)
            await self.async_refresh()
