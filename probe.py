#!/usr/bin/env python3
"""Standalone probe/self-test for the SiriVision Home Assistant integration.

Runs without Home Assistant, aiohttp or any third-party package. Use it to
check credentials, discover your switch and validate the HTML parsers before
copying the integration into Home Assistant.

    python3 probe.py --host 192.168.2.7 --user admin --password admin
    python3 probe.py --host 192.168.2.7 -u admin -p admin --samples 2 --interval 5
    python3 probe.py --host 192.168.2.7 -u admin -p admin --json
"""

from __future__ import annotations

import argparse
import base64
import importlib.util
import json
import pathlib
import sys
import time
import urllib.error
import urllib.parse
import urllib.request

PARSER = pathlib.Path(__file__).parent / "custom_components" / "sirivision_switch" / "parser.py"
spec = importlib.util.spec_from_file_location("sv_parser", PARSER)
assert spec and spec.loader
sv = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = sv  # required for @dataclass resolution
spec.loader.exec_module(sv)


def fetch(base: str, path: str, user: str, password: str, timeout: float = 10) -> str:
    token = base64.b64encode(f"{user}:{password}".encode()).decode()
    request = urllib.request.Request(
        base.rstrip("/") + "/" + path.lstrip("/"),
        headers={"Authorization": f"Basic {token}", "User-Agent": "sirivision-probe/1.0"},
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read().decode("utf-8", errors="replace")


def post(base: str, path: str, data: dict, user: str, password: str, timeout: float = 10) -> str:
    token = base64.b64encode(f"{user}:{password}".encode()).decode()
    body = urllib.parse.urlencode(data).encode("utf-8")
    request = urllib.request.Request(
        base.rstrip("/") + "/" + path.lstrip("/"),
        data=body,
        headers={
            "Authorization": f"Basic {token}",
            "Content-Type": "application/x-www-form-urlencoded",
            "User-Agent": "sirivision-probe/1.0",
        },
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return response.read().decode("utf-8", errors="replace")


def verify_write(base: str, number: int, user: str, password: str) -> int:
    """Idempotent write test: re-submit a port's current values unchanged."""
    before_html = fetch(base, "port.cgi", user, password)
    stats_html = fetch(base, "port.cgi?page=stats", user, password)
    forms = sv.parse_port_forms(before_html)
    merged = sv.merge_data(before_html, stats_html)
    form, port = forms.get(number), merged.ports.get(number)
    if form is None or port is None:
        print(f"Port {number} not found / no form mapping", file=sys.stderr)
        return 2
    payload = sv.build_port_post_data(form, port)
    before = sv.parse_port_config(before_html).get(number, {})
    print(f"\n=== idempotent write test on port {number} ===")
    print("POST /port.cgi", payload)
    try:
        post(base, "port.cgi", payload, user, password)
    except urllib.error.HTTPError as err:
        print(f"POST failed: HTTP {err.code}", file=sys.stderr)
        return 1
    after = sv.parse_port_config(fetch(base, "port.cgi", user, password)).get(number, {})
    changed = {k: (before.get(k), after.get(k)) for k in before if before.get(k) != after.get(k)}
    print("config before:", before)
    print("config after :", after)
    if changed:
        print("WARNING: settings changed!", changed, file=sys.stderr)
        return 1
    print("[OK] write endpoint accepted, port configuration unchanged")
    return 0


def show_forms(base: str, user: str, password: str) -> None:
    html = fetch(base, "port.cgi", user, password)
    forms = sv.parse_port_forms(html)
    print(f"\n=== port.cgi form mapping ({len(forms)} ports) ===")
    for number, form in sorted(forms.items()):
        print(f"  Port {number}: portid={form.portid} "
              f"speed={form.speed_options} flow={form.flow_options}")


def snapshot(base: str, user: str, password: str, previous=None, elapsed: float = 0.0):
    info_html = fetch(base, "info.cgi", user, password)
    config_html = fetch(base, "port.cgi", user, password)
    stats_html = fetch(base, "port.cgi?page=stats", user, password)
    info = sv.parse_info(info_html)
    return sv.merge_data(config_html, stats_html, info, previous, elapsed), (
        info_html,
        config_html,
        stats_html,
    )


def main() -> int:
    ap = argparse.ArgumentParser(description="Probe a SiriVision Web-Smart switch")
    ap.add_argument("--host", default="192.168.2.7", help="IP / hostname / full URL")
    ap.add_argument("-u", "--user", default="admin")
    ap.add_argument("-p", "--password", default="admin")
    ap.add_argument("--samples", type=int, default=1, help="number of polls (>=2 shows packet rates)")
    ap.add_argument("--interval", type=float, default=5.0, help="seconds between polls")
    ap.add_argument("--json", action="store_true", help="print raw snapshot as JSON")
    ap.add_argument("--forms", action="store_true", help="show port.cgi write form mapping")
    ap.add_argument(
        "--verify-write", type=int, metavar="PORT",
        help="idempotent POST test on one port (re-sends its current values)",
    )
    args = ap.parse_args()

    host = args.host.strip()
    base = host if "://" in host else f"http://{host}"

    if args.forms:
        show_forms(base, args.user, args.password)
    if args.verify_write:
        code = verify_write(base, args.verify_write, args.user, args.password)
        if code:
            raise SystemExit(code)
    if args.forms or args.verify_write:
        return 0

    last = None
    last_ts = None
    try:
        for index in range(max(1, args.samples)):
            now = time.monotonic()
            elapsed = (now - last_ts) if last_ts else 0.0
            data, pages = snapshot(base, args.user, args.password, last, elapsed)
            last, last_ts = data, now

            if args.json:
                print(
                    json.dumps(
                        {
                            "device": data.device.__dict__,
                            "ports": {str(k): v.__dict__ for k, v in data.ports.items()},
                        },
                        ensure_ascii=False,
                        indent=2,
                    )
                )
            else:
                d = data.device
                print(f"\n=== {d.model or 'SiriVision Web-Smart Switch'} ===")
                print(
                    f"MAC {d.mac} | IP {d.ip} | FW {d.firmware} ({d.firmware_date}) | HW {d.hardware}"
                )
                print(
                    f"{'Port':<6} {'Link':<6} {'Admin':<6} {'Speed':<12} "
                    f"{'TX pkts':>12} {'RX pkts':>12} {'TX pps':>9} {'RX pps':>9} {'Err':>6}"
                )
                for number, p in data.ports.items():
                    print(
                        f"{number:<6} {'UP' if p.link_up else 'DOWN':<6} "
                        f"{'on' if p.admin_enabled else 'off':<6} {p.speed_actual:<12} "
                        f"{p.tx_packets:>12,} {p.rx_packets:>12,} "
                        f"{p.tx_pps:>9.1f} {p.rx_pps:>9.1f} "
                        f"{p.tx_errors + p.rx_errors:>6}"
                    )

            # Parser self-checks on the first sample.
            if index == 0:
                checks = {
                    "info.cgi parsed (MAC present)": bool(data.device.mac),
                    "port.cgi parsed (ports found)": len(sv.parse_port_config(pages[1])) > 0,
                    "stats parsed (ports found)": len(sv.parse_port_stats(pages[2])) > 0,
                    "port sets match": set(sv.parse_port_config(pages[1]))
                    == set(sv.parse_port_stats(pages[2])),
                    "speed parsed": any(p.speed_mbps > 0 for p in data.ports.values()),
                    "counters parsed": any(p.tx_packets > 0 for p in data.ports.values()),
                }
                print("\n--- parser self-check ---")
                for name, ok in checks.items():
                    print(f"  [{'OK' if ok else 'FAIL'}] {name}")
                if not all(checks.values()):
                    print("\nSome checks failed: the firmware HTML may differ.", file=sys.stderr)
                    return 2

            if index + 1 < max(1, args.samples):
                time.sleep(args.interval)
    except urllib.error.HTTPError as err:
        print(f"HTTP {err.code}: check credentials (realm Switch). {err.reason}", file=sys.stderr)
        return 1
    except (urllib.error.URLError, TimeoutError, OSError) as err:
        print(f"Cannot reach {base}: {err}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
