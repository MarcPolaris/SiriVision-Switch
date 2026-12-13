<div align="center">

# SiriVision Switch

**A first-class Home Assistant integration for SiriVision Web-Smart switches**<br>
**希力威视 Web 网管交换机 · Home Assistant 深度集成**

*Local-first · No cloud · No SNMP required · No firmware modification*

[![Home Assistant Marketplace](https://img.shields.io/badge/Home%20Assistant-Marketplace-41BDF5.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=MarcPolaris&repository=SiriVision-Switch&category=integration)
[![Home Assistant](https://img.shields.io/badge/Home%20Assistant-2024.11%2B-41BDF5.svg)](https://www.home-assistant.io/)
[![Version](https://img.shields.io/github/v/release/MarcPolaris/SiriVision-Switch)](https://github.com/MarcPolaris/SiriVision-Switch/releases)
[![License](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

[![Open in Marketplace](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=MarcPolaris&repository=SiriVision-Switch&category=integration)

**English** | [简体中文](README.zh-Hans.md)
</div>

---

Turn a SiriVision Web-Smart switch into a first-class Home Assistant device: every port gets a link sensor, a speed selector and an on/off switch, packet counters and per-port rates are exposed as sensors, and VLAN / trunk / IGMP tables arrive as periodic config snapshots — all over the local network, through the switch's own web console, with no cloud relay, no SNMP and no firmware modification.

The protocol was reverse-engineered from the SiriVision web console (CGI pages rendered as HTML tables) and verified on an **8×2.5G + 1×10G SFP** model, firmware **V3.0.2 (2024-07-10)**, hardware **V1.1**.

> The switch speaks plain HTTP Basic on port 80 only. There is no HTTPS, no SNMP (UDP 161 silent, 8 communities × v1/v2c tested), no SSH/Telnet and no JSON/REST API — TCP 1–1024 plus 22 common high ports were scanned, and port 80 is the only thing listening. The integration therefore scrapes the same CGI pages the browser uses. It works, and it is stable, but keep the switch on a trusted LAN / management VLAN.

## Contents

| <div align="center">Section</div> | <div align="center">What you'll find</div> |
| :-- | :-- |
| [Supported models](#supported-models) | Verified hardware and how to test your own |
| [Architecture](#architecture) | Data flow from the switch web console to HA entities |
| [Highlights](#highlights) | What the integration can do |
| [Entities](#entities) | 10 switches · 9 selects · 67 sensors · 9 binary sensors · 3 buttons (reboot off by default) |
| [Installation](#installation) | Marketplace or manual install |
| [Configuration](#configuration) | Connection settings and polling intervals |
| [Automation examples](#automation-examples) | Ready-to-use YAML snippets |
| [How it works](#how-it-works) | CGI scraping, safe writes, pause polling and other internals |
| [Troubleshooting](#troubleshooting) | Common symptoms and fixes |

## Architecture

```mermaid
flowchart LR
    S["SiriVision switch<br/>CGI web console"] -->|"HTTP Basic<br/>HTML tables"| P["parser.py"]
    P -->|"30 s ports<br/>300 s config snapshot"| C["DataUpdateCoordinator"]
    C --> S1["67 sensors"]
    C --> W["10 switches"]
    C --> SEL["9 selects"]
    C --> BS["9 binary sensors"]
    C --> B["3 buttons"]
    S1 --> HA["Home Assistant"]
    W --> HA
    SEL --> HA
    BS --> HA
    B --> HA
    style S fill:#e8f4fd,stroke:#41BDF5
    style P fill:#e8f4fd,stroke:#41BDF5
    style C fill:#e8f4fd,stroke:#41BDF5
    style HA fill:#e8f4fd,stroke:#41BDF5
```

> All traffic stays on your LAN. The integration talks to the switch's own web console — the same `info.cgi` / `port.cgi` / `vlan.cgi` / `trunk.cgi` / `igmp.cgi` / `mac.cgi` pages the browser renders.

## Highlights

| | |
| :--: | :--: |
| **🎛 Full port control** | Per-port on/off switch and a speed/duplex selector whose options are parsed from the page at runtime (copper ports get Auto/10M/100M/1G/2.5G, the SFP port only shows 100M/1G/2.5G/10G). |
| **🛡 Safe writes** | Every write re-posts the port's **full state + speed + flow-control** triple with unchanged fields read back from the page, because the firmware resets unspecified fields. Idempotency verified on real hardware. |
| **📡 Two-speed polling** | Port status/counters every 30 s, VLAN / trunk / IGMP / static-MAC / mirroring snapshot every 5 min; both paths read-only. |
| **🔕 Quiet on demand** | A local-only *Pause polling* switch stops all background requests so the integration never fights the browser session — the switch's embedded web server only tolerates one admin session. |
| **📸 Config snapshots** | The *Configuration entries* diagnostic sensor keeps the raw tables (VLAN, PVID, LAG, IGMP, static MAC, mirroring) as attributes, refreshed every 5 minutes. |

## Supported models

> **Scope**: this integration targets SiriVision (希力威视) **Web-Smart** switches — the `SiriVision-Web-Smart` family whose admin UI is the CGI console on port 80.

**✅ Verified**

| <div align="center">Model</div> | <div align="center">Ports</div> | <div align="center">Firmware</div> |
| :-- | :-- | :--: |
| SiriVision Web-Smart (8×2.5G + 1×10G SFP) | 9 | V3.0.2 (2024-07-10) |

**🧪 Expected to work** (community testing needed): other SiriVision Web-Smart models sharing the same CGI console, including the SR_8808MNB_8G gigabit variant tested by the [SwitchControl_siri-vision](https://github.com/haobinnan/SwitchControl_siri-vision) project. The parser reads the port list, speed options and table layout from the pages themselves, so port counts and speed tiers adapt automatically. If your model works, please [open an issue](https://github.com/MarcPolaris/SiriVision-Switch/issues) and report it — the table grows from user reports.

## Entities

### Switches (10)

| <div align="center">Switch</div> | <div align="center">Underlying write</div> | <div align="center">Notes</div> |
| :-- | :-- | :-- |
| Port N admin state (×9) | `POST port.cgi` (`cmd=port`) | Enables/disables the port; changes are **volatile** until *Save configuration* is pressed |
| Pause polling | local only | Stops all background polling; entities freeze at their last state |

### Selects (9)

| <div align="center">Select</div> | <div align="center">Notes</div> |
| :-- | :-- |
| Port N configured speed | Options generated from the port's `<select>` at runtime — copper and SFP ports advertise different tiers |

### Sensors (67)

| <div align="center">Group</div> | <div align="center">Entities</div> |
| :-- | :-- |
| **Per port (×9)** | Configured speed · TX packets · RX packets · TX packet rate (pps) · RX packet rate (pps) · TX errors · RX errors |
| **Device** | Connected ports · Total RX packets · Total TX packets · Configuration entries (diagnostic, carries the config snapshot attributes) |

> Counters are **packets, not bytes** — the firmware exposes no byte counters, so true bandwidth cannot be derived. 32-bit counter wraps/resets are treated as 0 instead of producing negative spikes.

### Binary sensors (9)

| <div align="center">Binary sensor</div> | <div align="center">Attributes</div> |
| :-- | :-- |
| Port N link state | Speed (configured/actual), flow control, packet counters, pps, enable state |

### Buttons (3)

| <div align="center">Button</div> | <div align="center">Endpoint</div> | <div align="center">Notes</div> |
| :-- | :-- | :-- |
| Save configuration | `GET save.cgi` | Persists volatile port changes to flash |
| Clear port statistics | `POST port.cgi?page=stats` (`cmd=stats`) | |
| Reboot switch | `POST reboot.cgi` | **Not created by default** — enable it in the integration options |

Entity names are localized via `translations/zh-Hans.json`.

## Installation

**Marketplace (recommended)**

[![Open in Marketplace](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=MarcPolaris&repository=SiriVision-Switch&category=integration)

Home Assistant 2026.11 replaced HACS with the built-in **Marketplace**. This repository is not in the default catalog, so add it by link:

1. **Settings → Marketplace → Add from link** (top right).
2. Paste `https://github.com/MarcPolaris/SiriVision-Switch`. The content type is detected as **Integration**; pick it manually if the dialog asks.
3. Open the repository and select **Install**.
4. If Home Assistant asks for a restart, restart from the repair, then add the integration under **Settings → Devices & services**.

Already on HACS? Nothing to do - HACS content and custom repositories are migrated automatically when Home Assistant upgrades to 2026.11 or newer.

<details>
<summary>Home Assistant 2026.10 and older (HACS)</summary>

1. HACS → ⋮ → **Custom repositories** → add `https://github.com/MarcPolaris/SiriVision-Switch`, category **Integration**.
2. Search for **SiriVision Switch** and install it.
3. Restart Home Assistant.

</details>

**Manual**

Copy `custom_components/sirivision_switch/` into your HA `config/custom_components/` directory and restart Home Assistant. A manual install gets no update notifications.

#### Updating

The Marketplace creates an update entity for this repository. New versions show up under **Settings → Updates** together with their release notes; after updating an integration, restart Home Assistant to apply it.

#### Removing

Open the repository page in the Marketplace, select the three-dot menu → **Uninstall**. If the integration is still configured, remove its entry under **Settings → Devices & services** first, or use **Delete and uninstall**.

## Configuration

Settings → Devices & services → **Add integration** → search **SiriVision**.

| Field | Default | Description |
| :-- | :-- | :-- |
| Host | — | IP / hostname / full URL, e.g. `192.168.2.7` |
| Username / password | `admin` / `admin` | HTTP Basic credentials |
| Scan interval | `30` s | 10–3600; the config snapshot always runs every 300 s |
| Ports to monitor | empty = all | Supports ranges, e.g. `1-5,8,9` |
| Create error-packet counters | on | Per-port TX/RX error sensors |
| Enable control entities | on | Turn off for a read-only integration |
| Enable reboot button | off | Dangerous — all ports drop while the switch restarts |

Changed the switch password? The next poll returns 401 and Home Assistant starts a **re-authentication** flow — enter the new credentials and every entity ID stays the same.

## Automation examples

Pause polling before opening the web console (e.g. an iOS Shortcut or a HA helper switch):

```yaml
automation:
  - alias: "SiriVision: pause polling while web console is in use"
    trigger:
      - platform: state
        entity_id: input_boolean.switch_console_in_use
        to: "on"
    action:
      - service: switch.turn_on
        target:
          entity_id: switch.<your_switch>_pause_polling
    mode: single
```

> Turn it back **off** when you are done, or monitoring stays frozen.

Alert when an uplink port goes down:

```yaml
automation:
  - alias: "SiriVision: uplink down"
    trigger:
      - platform: state
        entity_id: binary_sensor.<your_switch>_port_9_link
        to: "off"
        for: "00:01:00"
    action:
      - service: notify.mobile_app
        data:
          title: "Switch uplink down"
          message: "Port 9 lost link at {{ now().strftime('%H:%M') }}"
```

## How it works

- **Transport**: plain `GET` with HTTP Basic against `info.cgi`, `port.cgi` and `port.cgi?page=stats` (fast path), plus six config pages on a slower cadence. Requests are serial — the embedded web server is single-threaded.
- **Parsing**: regex-based, tolerant of the firmware's malformed HTML (`</td align="center">` and unclosed `<select>` tags). `probe.py` re-checks all parsers against a live device in seconds.
- **Writes**: a `port.cgi` POST sets `state`, `speed_duplex` **and** `flow` at once; sending only one field silently resets the others. The integration therefore re-posts all three, mapping unchanged values back to their `<option>` codes at runtime.
- **Pause polling**: flips a flag the coordinator checks before every refresh — zero HTTP requests while paused, state persisted in `.storage/`, survives HA restarts. Manual controls (switch/select/button) still work while paused.
- **Local brand images**: HA ≥ 2026.3 serves `brand/` PNGs from the integration folder itself via `/api/brands/integration/sirivision_switch/...`, no `home-assistant/brands` PR needed. First-time addition of the folder requires an HA restart.

**Never exposed**: VLAN writes, QoS, LAG/LACP, IP settings, password change, firmware upgrade, config restore, factory reset — one wrong VLAN/LAG change can lock you out of the switch, so those stay on the vendor web console.

## Troubleshooting

| Symptom | Cause / fix |
| :-- | :-- |
| Web console keeps logging you out | The 30 s poll competes for the switch's single admin session. Turn on *Pause polling* before using the web UI. |
| Entities `unavailable` | Switch offline or IP changed; check `probe.py --host <ip> -u admin -p admin` output. |
| Speed selector empty after firmware update | Page layout changed. Run `probe.py --forms`; if the form map is empty, update the regexes in `parser.py`. |
| `unknown` on rate sensors | Counters need two polls to differentiate; wait one scan interval. |
| Counters reset to 0 | 32-bit counters wrapped or were cleared (also happens when you press *Clear port statistics*). Handled gracefully, no negative spikes. |
| Wrong values everywhere | Run `python3 probe.py --host <ip> -u admin -p admin` — it validates every parser against the live device and prints per-field PASS/FAIL. |
