"""HTML parsers for SiriVision / XiLiWeiShi Web-Smart switch CGI pages.

This module is intentionally dependency-free (stdlib only) so it can be tested
against a real switch without Home Assistant or aiohttp installed.
"""

from __future__ import annotations

import html
import re
from dataclasses import dataclass, field
from typing import Any

# ---------------------------------------------------------------------------
# Low level helpers
# ---------------------------------------------------------------------------

_TR_RE = re.compile(r"<tr\b[^>]*>(.*?)</tr>", re.IGNORECASE | re.DOTALL)
# The firmware emits malformed closing tags such as </td align="center">,
# hence the loose "</td ...>" / "</th ...>" patterns.
_TD_RE = re.compile(r"<td\b[^>]*>(.*?)</td\b[^>]*>", re.IGNORECASE | re.DOTALL)
_TH_RE = re.compile(r"<th\b[^>]*>(.*?)</th\b[^>]*>", re.IGNORECASE | re.DOTALL)
_TAG_RE = re.compile(r"<[^>]+>")
_PORT_RE = re.compile(r"^Port\s*(\d+)$", re.IGNORECASE)


def _clean(value: str) -> str:
    """Strip tags/entities/whitespace from a HTML fragment."""
    return html.unescape(_TAG_RE.sub(" ", value)).replace("\xa0", " ").strip()


def _cells(row: str) -> list[str]:
    return [_clean(cell) for cell in _TD_RE.findall(row)]


def _rows(document: str) -> list[list[str]]:
    return [_cells(row) for row in _TR_RE.findall(document)]


def _to_int(value: str) -> int:
    match = re.search(r"-?\d+", value.replace(",", ""))
    return int(match.group()) if match else 0


def parse_speed_mbps(value: str) -> int:
    """Convert a speed string such as '2500Full', '10G/Full', '100M/Full' to Mbps.

    Returns 0 for link-down / unknown values.
    """
    cleaned = (value or "").strip()
    if (
        not cleaned
        or cleaned in ("-", "--", "N/A")
        or "断" in cleaned
        or cleaned.lower() in ("down", "link down", "disconnected", "no link")
    ):
        return 0
    match = re.search(r"(\d+(?:\.\d+)?)\s*(G|M|T)?", value, re.IGNORECASE)
    if not match:
        return 0
    number = float(match.group(1))
    unit = (match.group(2) or "").upper()
    if unit == "T":
        number *= 1_000_000
    elif unit == "G":
        number *= 1_000
    elif unit == "M":
        pass
    else:
        # Bare numbers on these switches are already Mbps (e.g. 2500Full).
        pass
    return int(number)


# ---------------------------------------------------------------------------
# Data model
# ---------------------------------------------------------------------------


@dataclass
class DeviceInfo:
    model: str = ""
    mac: str = ""
    ip: str = ""
    netmask: str = ""
    gateway: str = ""
    firmware: str = ""
    firmware_date: str = ""
    hardware: str = ""


@dataclass
class PortStatus:
    number: int
    admin_enabled: bool = True
    link_up: bool = False
    speed_config: str = ""
    speed_actual: str = ""
    speed_mbps: int = 0
    flow_config: str = ""
    flow_actual: str = ""
    tx_packets: int = 0
    tx_errors: int = 0
    rx_packets: int = 0
    rx_errors: int = 0
    tx_pps: float = 0.0
    rx_pps: float = 0.0
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass
class PortForm:
    """Option values needed to write one port back through port.cgi."""

    portid: str
    speed_options: dict[str, str] = field(default_factory=dict)
    flow_options: dict[str, str] = field(default_factory=dict)


@dataclass
class SwitchData:
    ports: dict[int, PortStatus]
    device: DeviceInfo
    forms: dict[int, PortForm] = field(default_factory=dict)
    config_snapshot: dict[str, Any] = field(default_factory=dict)


# ---------------------------------------------------------------------------
# Page parsers
# ---------------------------------------------------------------------------

_INFO_KEYS = {
    "硬件型号": "model",
    "MAC 地址": "mac",
    "MAC地址": "mac",
    "IP 地址": "ip",
    "IP地址": "ip",
    "子网掩码": "netmask",
    "网关": "gateway",
    "固件版本": "firmware",
    "固件日期": "firmware_date",
    "硬件版本": "hardware",
    # English firmwares use these labels.
    "Model": "model",
    "MAC Address": "mac",
    "IP Address": "ip",
    "Subnet Mask": "netmask",
    "Gateway": "gateway",
    "Firmware Version": "firmware",
    "Firmware Date": "firmware_date",
    "Hardware Version": "hardware",
}


def parse_info(document: str) -> DeviceInfo:
    """Parse info.cgi (system information page)."""
    info = DeviceInfo()
    for row in _TR_RE.findall(document):
        labels = [_clean(value) for value in _TH_RE.findall(row)]
        values = _cells(row)
        if not labels or not values:
            continue
        key = _INFO_KEYS.get(labels[0])
        if key:
            setattr(info, key, values[0])
    return info


def parse_port_config(document: str) -> dict[int, dict[str, Any]]:
    """Parse the status table on port.cgi.

    Expected row: Port N | 启用/禁用 | 配置速率 | 实际速率 | 流控配置 | 流控实际
    The setup form above it contains <option>Port N ...</option> rows that are
    filtered out by requiring an exact 'Port N' first cell and 6 cells total.
    """
    result: dict[int, dict[str, Any]] = {}
    for cells in _rows(document):
        if len(cells) != 6:
            continue
        match = _PORT_RE.match(cells[0])
        if not match:
            continue
        number = int(match.group(1))
        actual = cells[3]
        result[number] = {
            "admin_enabled": cells[1] not in ("禁用", "Disabled", "Disable", "0"),
            "link_up": actual not in ("断开", "Down", "-", ""),
            "speed_config": cells[2],
            "speed_actual": actual,
            "speed_mbps": parse_speed_mbps(actual),
            "flow_config": cells[4],
            "flow_actual": cells[5],
        }
    return result


def parse_port_stats(document: str) -> dict[int, dict[str, int]]:
    """Parse port.cgi?page=stats.

    Expected row: Port N | 启用/禁用 | 连接/断开 | tx_ok | tx_bad | rx_ok | rx_bad
    """
    result: dict[int, dict[str, int]] = {}
    for cells in _rows(document):
        if len(cells) != 7:
            continue
        match = _PORT_RE.match(cells[0])
        if not match:
            continue
        number = int(match.group(1))
        result[number] = {
            "admin_enabled": cells[1] not in ("禁用", "Disabled", "Disable", "0"),
            "link_up": cells[2] in ("连接", "Up", "Connected", "Link Up", "1"),
            "tx_packets": _to_int(cells[3]),
            "tx_errors": _to_int(cells[4]),
            "rx_packets": _to_int(cells[5]),
            "rx_errors": _to_int(cells[6]),
        }
    return result


# ---------------------------------------------------------------------------
# Write support: port.cgi setup forms
# ---------------------------------------------------------------------------

_FORM_RE = re.compile(r"<form\b[^>]*>(.*?)</form>", re.IGNORECASE | re.DOTALL)
_SELECT_OPEN_RE = re.compile(r"<select\b[^>]*>", re.IGNORECASE)
_SELECT_NAME_RE = re.compile(r"name=[\"']?([^\"'\s>]+)", re.IGNORECASE)
_OPTION_RE = re.compile(
    r"<option\b[^>]*value=[\"']?([^\"'\s>]+)[\"']?[^>]*>(.*?)"
    r"(?=<option\b|</select\b|</td\b|$)",
    re.IGNORECASE | re.DOTALL,
)


def _select_options(form: str) -> dict[str, dict[str, str]]:
    """Extract {select name: {label: value}} even from unclosed <select> tags.

    The firmware omits </select> for the portid multi-select, so each select's
    option block ends at the next <select> (or the end of the form).
    """
    starts = list(_SELECT_OPEN_RE.finditer(form))
    result: dict[str, dict[str, str]] = {}
    for index, match in enumerate(starts):
        name_match = _SELECT_NAME_RE.search(match.group())
        if not name_match:
            continue
        end = starts[index + 1].start() if index + 1 < len(starts) else len(form)
        body = form[match.end() : end]
        options: dict[str, str] = {}
        for option in _OPTION_RE.finditer(body):
            label = _clean(option.group(2))
            if label:
                options[label] = option.group(1)
        result[name_match.group(1).lower()] = options
    return result


def parse_port_forms(document: str) -> dict[int, PortForm]:
    """Parse the two setup forms on port.cgi (copper ports 1-8, SFP port 9)."""
    forms: dict[int, PortForm] = {}
    for form in _FORM_RE.findall(document):
        selects = _select_options(form)
        portid_options = selects.get("portid", {})
        if not portid_options or "speed_duplex" not in selects:
            continue
        for label, value in portid_options.items():
            match = _PORT_RE.match(label)
            if match:
                forms[int(match.group(1))] = PortForm(
                    portid=value,
                    speed_options=selects.get("speed_duplex", {}),
                    flow_options=selects.get("flow", {}),
                )
    return forms


def _normalize_label(value: str) -> str:
    """'10G Full' / '10G/Full' / '10G-Full' -> '10gfull'; keep CJK labels."""
    return re.sub(r"[\s/\\\-_().]+", "", (value or "").lower())


def lookup_option(options: dict[str, str], label: str) -> str | None:
    """Find an option value by its (possibly slightly different) label."""
    if not options:
        return None
    target = _normalize_label(label)
    for text, value in options.items():
        if _normalize_label(text) == target:
            return value
    # Bare-number fallback, e.g. '2500Full' -> option '2500M/Full'.
    number = re.search(r"\d+(?:\.\d+)?", label or "")
    if number:
        for text, value in options.items():
            if re.search(r"\d+(?:\.\d+)?", text or "").group() == number.group():
                return value
    return None


def build_port_post_data(
    form: PortForm,
    port: PortStatus,
    *,
    state: bool | None = None,
    speed_duplex: str | None = None,
    flow: bool | None = None,
) -> dict[str, str]:
    """Build the POST body for port.cgi.

    port.cgi writes state, speed and flow control in a single submit. To avoid
    clobbering unrelated settings we always re-send the current values for the
    fields we are not changing (same technique as the SwitchControl project).
    """
    speed_value = speed_duplex
    if speed_value is None:
        speed_value = lookup_option(form.speed_options, port.speed_config)
    flow_value = (
        ("1" if flow else "0")
        if flow is not None
        else lookup_option(form.flow_options, port.flow_config)
    )
    if speed_value is None or flow_value is None:
        raise ValueError(
            f"Cannot map current port {port.number} settings to form options"
        )
    return {
        "portid": form.portid,
        "state": "1" if (port.admin_enabled if state is None else state) else "0",
        "speed_duplex": speed_value,
        "flow": flow_value,
        "submit": "应用",
        "cmd": "port",
    }


def parse_config_rows(document: str) -> list[list[str]]:
    """Extract plain-text data rows from a configuration page."""
    rows: list[list[str]] = []
    for cells in _rows(document):
        if len(cells) < 2 or not any(cell.strip() for cell in cells):
            continue
        if any(len(cell) > 60 for cell in cells):
            continue
        rows.append(cells)
    return rows[:40]


def merge_data(
    document_config: str,
    document_stats: str,
    info: DeviceInfo | None = None,
    previous: SwitchData | None = None,
    elapsed: float = 0.0,
    config_snapshot: dict[str, Any] | None = None,
) -> SwitchData:
    """Combine port.cgi + stats into one snapshot and derive packet rates."""
    config = parse_port_config(document_config)
    stats = parse_port_stats(document_stats)
    ports: dict[int, PortStatus] = {}

    for number in sorted(set(config) | set(stats)):
        cfg = config.get(number, {})
        stat = stats.get(number, {})
        port = PortStatus(
            number=number,
            admin_enabled=stat.get("admin_enabled", cfg.get("admin_enabled", True)),
            link_up=stat.get("link_up", cfg.get("link_up", False)),
            speed_config=cfg.get("speed_config", ""),
            speed_actual=cfg.get("speed_actual", ""),
            speed_mbps=cfg.get("speed_mbps", 0),
            flow_config=cfg.get("flow_config", ""),
            flow_actual=cfg.get("flow_actual", ""),
            tx_packets=stat.get("tx_packets", 0),
            tx_errors=stat.get("tx_errors", 0),
            rx_packets=stat.get("rx_packets", 0),
            rx_errors=stat.get("rx_errors", 0),
        )
        if previous and number in previous.ports and elapsed > 0:
            old = previous.ports[number]
            # 32-bit counters wrap (or the switch resets them); treat a
            # decrease as a reset rather than a huge negative spike.
            for attr, rate_attr in (
                ("tx_packets", "tx_pps"),
                ("rx_packets", "rx_pps"),
            ):
                new_value = getattr(port, attr)
                old_value = getattr(old, attr)
                delta = new_value - old_value
                if delta < 0:
                    delta = 0
                setattr(port, rate_attr, round(delta / elapsed, 2))
        ports[number] = port

    return SwitchData(
        ports=ports,
        device=info or (previous.device if previous else DeviceInfo()),
        forms=parse_port_forms(document_config),
        config_snapshot=config_snapshot
        if config_snapshot is not None
        else (previous.config_snapshot if previous else {}),
    )
