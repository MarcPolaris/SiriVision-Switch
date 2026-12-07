"""The SiriVision Web-Smart Switch integration."""

from __future__ import annotations

import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_SCAN_INTERVAL, CONF_USERNAME
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.storage import Store

from .api import SiriVisionAuthError, SiriVisionClient, SiriVisionConnectionError
from .const import (
    CONF_ENABLE_CONTROLS,
    CONF_ENABLE_DANGEROUS,
    CONF_EXTENDED,
    CONF_PORTS,
    DATA_FIRMWARE,
    DATA_HARDWARE,
    DATA_MAC,
    DATA_MODEL,
    DEFAULT_ENABLE_CONTROLS,
    DEFAULT_ENABLE_DANGEROUS,
    DEFAULT_EXTENDED,
    DEFAULT_PORTS,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    PLATFORMS,
    entry_setting,
    parse_port_selection,
)
from .coordinator import SiriVisionCoordinator
from .parser import DeviceInfo

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up a switch from a config entry."""
    client = SiriVisionClient(
        async_get_clientsession(hass),
        entry.data[CONF_HOST],
        entry.data[CONF_USERNAME],
        entry.data[CONF_PASSWORD],
    )

    try:
        info = await client.async_get_info()
    except SiriVisionAuthError as err:
        raise ConfigEntryAuthFailed(str(err)) from err
    except SiriVisionConnectionError as err:
        raise ConfigEntryNotReady(str(err)) from err

    # Fall back to the values captured when the integration was added, e.g.
    # if a firmware update slightly changes the info page layout.
    cached = DeviceInfo(
        model=entry.data.get(DATA_MODEL, ""),
        mac=entry.data.get(DATA_MAC, ""),
        firmware=entry.data.get(DATA_FIRMWARE, ""),
        hardware=entry.data.get(DATA_HARDWARE, ""),
    )
    if not info.mac:
        info.mac = cached.mac
    if not info.model:
        info.model = cached.model

    interval = int(
        entry_setting(entry, CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
    )
    ports = parse_port_selection(
        str(entry_setting(entry, CONF_PORTS, DEFAULT_PORTS))
    )
    # Persist the "pause polling" flag so restarting HA does not silently
    # resume polling while someone is using the switch's web UI.
    store = Store(hass, 1, f"{DOMAIN}.{entry.entry_id}")
    saved = await store.async_load() or {}
    coordinator = SiriVisionCoordinator(
        hass,
        client,
        info,
        interval,
        ports,
        store=store,
        paused=bool(saved.get("paused", False)),
    )
    coordinator.extended = bool(
        entry_setting(entry, CONF_EXTENDED, DEFAULT_EXTENDED)
    )
    coordinator.enable_controls = bool(
        entry_setting(entry, CONF_ENABLE_CONTROLS, DEFAULT_ENABLE_CONTROLS)
    )
    coordinator.enable_dangerous = bool(
        entry_setting(entry, CONF_ENABLE_DANGEROUS, DEFAULT_ENABLE_DANGEROUS)
    )

    await coordinator.async_config_entry_first_refresh()

    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_options_changed))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        hass.data[DOMAIN].pop(entry.entry_id, None)
    return unloaded


async def _async_options_changed(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Reload when options (poll interval, port filter) change."""
    await hass.config_entries.async_reload(entry.entry_id)
