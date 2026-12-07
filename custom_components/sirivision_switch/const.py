"""Constants for the SiriVision Web-Smart Switch integration."""

from __future__ import annotations

from typing import Any

from homeassistant.const import Platform

DOMAIN = "sirivision_switch"
MANUFACTURER = "SiriVision / 希力威视"

PLATFORMS: list[Platform] = [
    Platform.SENSOR,
    Platform.BINARY_SENSOR,
    Platform.SWITCH,
    Platform.SELECT,
    Platform.BUTTON,
]

DEFAULT_SCAN_INTERVAL = 30
MIN_SCAN_INTERVAL = 10
MAX_SCAN_INTERVAL = 3600
DEFAULT_TIMEOUT = 10

CONF_PORTS = "ports"
CONF_EXTENDED = "extended_sensors"
CONF_ENABLE_CONTROLS = "enable_controls"
CONF_ENABLE_DANGEROUS = "enable_dangerous"
DEFAULT_PORTS = ""
DEFAULT_EXTENDED = True
DEFAULT_ENABLE_CONTROLS = True
DEFAULT_ENABLE_DANGEROUS = False

CONFIG_REFRESH_SECONDS = 300
CONFIG_PAGES: dict[str, str] = {
    "vlan_ports": "vlan.cgi?page=port_based",
    "vlans": "vlan.cgi?page=static",
    "trunk_groups": "trunk.cgi?page=group",
    "igmp": "igmp.cgi?page=dump",
    "static_mac": "mac.cgi?page=static",
    "mirroring": "port.cgi?page=mirroring",
}

# Keys cached in the config entry so they survive a switch reboot.
DATA_MODEL = "model"
DATA_MAC = "mac"
DATA_FIRMWARE = "firmware"
DATA_HARDWARE = "hardware"

PATH_INFO = "info.cgi"
PATH_PORT_CONFIG = "port.cgi"
PATH_PORT_STATS = "port.cgi?page=stats"


def entry_setting(entry: Any, key: str, default: Any) -> Any:
    """Read a setting from options, falling back to entry data."""
    if key in entry.options:
        return entry.options[key]
    return entry.data.get(key, default)


def parse_port_selection(value: str, available: list[int] | None = None) -> list[int] | None:
    """Parse '1-5,8,9' into a sorted port list.

    Returns None when no selection was configured (meaning: all ports).
    """
    if not value or not value.strip():
        return available
    wanted: set[int] = set()
    try:
        for chunk in value.replace("，", ",").split(","):
            chunk = chunk.strip().replace(" ", "")
            if not chunk:
                continue
            if "-" in chunk:
                start, end = (int(part) for part in chunk.split("-", 1))
                wanted.update(range(min(start, end), max(start, end) + 1))
            else:
                wanted.add(int(chunk))
    except ValueError:
        return available
    if not wanted:
        return available
    if available is None:
        return sorted(wanted)
    selected = [port for port in available if port in wanted]
    return selected or available
