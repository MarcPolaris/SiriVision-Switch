"""aiohttp client for SiriVision Web-Smart switch CGI pages."""

from __future__ import annotations

import asyncio
import logging

import aiohttp

from .const import (
    CONFIG_PAGES,
    DEFAULT_TIMEOUT,
    PATH_INFO,
    PATH_PORT_CONFIG,
    PATH_PORT_STATS,
)
from .parser import DeviceInfo, parse_info

_LOGGER = logging.getLogger(__name__)


class SiriVisionError(Exception):
    """Base error."""


class SiriVisionAuthError(SiriVisionError):
    """Bad credentials (HTTP 401/403)."""


class SiriVisionConnectionError(SiriVisionError):
    """Device unreachable or returned an unexpected response."""


class SiriVisionClient:
    """Minimal HTTP Basic client. Requests are serialised by the coordinator.

    These switches run a single-threaded embedded web server; flooding it with
    concurrent requests can starve the management UI.
    """

    def __init__(
        self,
        session: aiohttp.ClientSession,
        host: str,
        username: str,
        password: str,
        timeout: int = DEFAULT_TIMEOUT,
    ) -> None:
        host = host.strip()
        if "://" not in host:
            host = f"http://{host}"
        self.base_url = host.rstrip("/")
        self._session = session
        self._auth = aiohttp.BasicAuth(username, password)
        self._timeout = aiohttp.ClientTimeout(total=timeout)

    async def _get(self, path: str) -> str:
        url = f"{self.base_url}/{path}"
        _LOGGER.debug("GET %s", url)
        try:
            async with self._session.get(
                url, auth=self._auth, timeout=self._timeout
            ) as response:
                if response.status in (401, 403):
                    raise SiriVisionAuthError(f"Authentication failed for {self.base_url}")
                if response.status != 200:
                    raise SiriVisionConnectionError(
                        f"Unexpected HTTP {response.status} for {path}"
                    )
                return await response.text(encoding="utf-8", errors="replace")
        except (aiohttp.ClientError, asyncio.TimeoutError, OSError) as err:
            raise SiriVisionConnectionError(f"Cannot reach {self.base_url}: {err}") from err

    async def _post(self, path: str, data: dict[str, str]) -> str:
        url = f"{self.base_url}/{path}"
        _LOGGER.debug("POST %s %s", url, {k: v for k, v in data.items() if k != "submit"})
        try:
            async with self._session.post(
                url, data=data, auth=self._auth, timeout=self._timeout
            ) as response:
                if response.status in (401, 403):
                    raise SiriVisionAuthError(f"Authentication failed for {self.base_url}")
                if response.status != 200:
                    raise SiriVisionConnectionError(
                        f"Unexpected HTTP {response.status} for {path}"
                    )
                return await response.text(encoding="utf-8", errors="replace")
        except (aiohttp.ClientError, asyncio.TimeoutError, OSError) as err:
            raise SiriVisionConnectionError(f"Cannot reach {self.base_url}: {err}") from err

    async def async_get_info(self) -> DeviceInfo:
        """Read system information (model, MAC, firmware versions)."""
        return parse_info(await self._get(PATH_INFO))

    async def async_get_port_pages(self) -> tuple[str, str]:
        """Read port configuration and statistics pages, in order."""
        config_html = await self._get(PATH_PORT_CONFIG)
        stats_html = await self._get(PATH_PORT_STATS)
        return config_html, stats_html

    async def async_get_config_pages(self) -> dict[str, str]:
        """Low-frequency read of the configuration pages (best effort)."""
        pages: dict[str, str] = {}
        for key, path in CONFIG_PAGES.items():
            try:
                pages[key] = await self._get(path)
            except (SiriVisionConnectionError, SiriVisionAuthError) as err:
                # One configuration page failing must not break port polling.
                _LOGGER.debug("Config page %s unavailable: %s", path, err)
        return pages

    async def async_write_port(self, data: dict[str, str]) -> str:
        """Write one port's state/speed/flow through port.cgi."""
        return await self._post(PATH_PORT_CONFIG, data)

    async def async_clear_stats(self) -> str:
        return await self._post(
            PATH_PORT_STATS, {"submit": "清除", "cmd": "stats"}
        )

    async def async_save_config(self) -> str:
        """Persist running config to flash (save.cgi is a GET endpoint)."""
        return await self._get("save.cgi")

    async def async_reboot(self) -> str:
        """Reboot the switch. The connection usually drops before a reply."""
        try:
            return await self._post("reboot.cgi", {"submit": "重启", "cmd": "reboot"})
        except SiriVisionConnectionError:
            return "reboot requested (connection dropped as expected)"
