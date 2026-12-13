<div align="center">

# 希力威视交换机

**希力威视 Web 网管交换机 · Home Assistant 深度集成**<br>
**A first-class Home Assistant integration for SiriVision Web-Smart switches**

*本地优先 · 无云依赖 · 无需 SNMP · 无需改固件*

[![Home Assistant Marketplace](https://img.shields.io/badge/Home%20Assistant-Marketplace-41BDF5.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=MarcPolaris&repository=SiriVision-Switch&category=integration)
[![Home Assistant](https://img.shields.io/badge/Home%20Assistant-2024.11%2B-41BDF5.svg)](https://www.home-assistant.io/)
[![Version](https://img.shields.io/github/v/release/MarcPolaris/SiriVision-Switch)](https://github.com/MarcPolaris/SiriVision-Switch/releases)
[![License](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

[![Open in Marketplace](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=MarcPolaris&repository=SiriVision-Switch&category=integration)

[English](README.md) | **简体中文**
</div>

---

让一台希力威视（SiriVision）Web 网管交换机在 Home Assistant 里成为功能完备的设备：每个端口有链路传感器、速率选择器和启停开关，收发包计数与速率变成传感器，VLAN / 聚合 / IGMP 表格以定期配置快照呈现。全程走局域网，直接轮询交换机自带 Web 管理页，不经过云端，不依赖 SNMP，也不改固件。

协议逆向自希力威视 Web 管理界面（CGI 页面渲染的 HTML 表格）。已在 **8×2.5G + 1×10G SFP** 机型、固件 **V3.0.2（2024-07-10）**、硬件 **V1.1** 上实测通过。

> 交换机只在 80 端口提供 HTTP Basic 认证。没有 HTTPS、没有 SNMP（UDP 161 无响应，v1/v2c × 8 个 community 全部超时）、没有 SSH/Telnet、也没有 JSON/REST API —— TCP 1–1024 加 22 个常见高端口全扫过，只有 80 在监听。因此集成走浏览器同款 CGI 页面。能用，也很稳，但请把交换机放在可信内网 / 管理 VLAN。

## 目录

| <div align="center">章节</div> | <div align="center">内容</div> |
| :-- | :-- |
| [适用范围与支持机型](#适用范围与支持机型) | 已实测硬件，以及如何测试自己的机型 |
| [架构](#架构) | 从交换机 Web 管理页到 HA 实体的数据流 |
| [亮点](#亮点) | 这个集成能做什么 |
| [实体清单](#实体清单) | 10 开关 · 9 选择器 · 67 传感器 · 9 二元传感器 · 3 按钮（重启默认关闭） |
| [安装](#安装) | Marketplace 或手动安装 |
| [配置](#配置) | 连接参数与轮询间隔 |
| [自动化示例](#自动化示例) | 开箱即用的 YAML 片段 |
| [工作原理与注意事项](#工作原理与注意事项) | CGI 抓取、安全写入、暂停轮询等内部机制 |
| [常见问题](#常见问题) | 常见现象与处理办法 |

## 架构

```mermaid
flowchart LR
    S["希力威视交换机<br/>CGI 管理页"] -->|"HTTP Basic<br/>HTML 表格"| P["parser.py"]
    P -->|"30 秒端口<br/>300 秒配置快照"| C["DataUpdateCoordinator"]
    C --> S1["67 传感器"]
    C --> W["10 开关"]
    C --> SEL["9 选择器"]
    C --> BS["9 二元传感器"]
    C --> B["3 按钮"]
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

> 所有流量都在局域网内。集成访问的是交换机自己的管理页 —— 与浏览器渲染的 `info.cgi` / `port.cgi` / `vlan.cgi` / `trunk.cgi` / `igmp.cgi` / `mac.cgi` 完全相同的接口。

## 亮点

| | |
| :--: | :--: |
| **🎛 完整端口控制** | 每端口启停开关 + 速率/双工选择器，选项在运行时从页面解析（电口有 Auto/10M/100M/1G/2.5G，光口只出现 100M/1G/2.5G/10G 四档）。 |
| **🛡 安全写入** | 固件一次 POST 会同时写「启用 + 速率 + 流控」三项，漏发的字段会被重置。集成每次写入都重发全部三项、未改字段从页面反查原值，并已在真机做幂等写验证。 |
| **📡 双速轮询** | 端口状态/计数每 30 秒，VLAN / 聚合 / IGMP / 静态 MAC / 镜像快照每 5 分钟；全部只读。 |
| **🔕 静默模式** | 整机级「暂停轮询」开关彻底停掉后台请求，集成不再与浏览器会话抢管理席位 —— 交换机嵌入式 Web 服务只承受得住一个会话。 |
| **📸 配置快照** | 「配置项数量」诊断传感器把 VLAN、PVID、聚合组、IGMP、静态 MAC、镜像的原始表格放进属性，每 5 分钟刷新。 |

## 适用范围与支持机型

> **范围**：本集成面向希力威视 **Web 网管（Web-Smart）** 系列交换机 —— 管理界面为 80 端口 CGI 控制台的 `SiriVision-Web-Smart` 机型。

**✅ 已实测**

| <div align="center">机型</div> | <div align="center">端口</div> | <div align="center">固件</div> |
| :-- | :-- | :--: |
| SiriVision Web-Smart（8×2.5G + 1×10G SFP） | 9 | V3.0.2（2024-07-10） |

**🧪 预计可用**（待社区验证）：共享同一 CGI 控制台的其他希力威视 Web-Smart 机型，包括 [SwitchControl_siri-vision](https://github.com/haobinnan/SwitchControl_siri-vision) 项目测过的 SR_8808MNB_8G 千兆版。解析器直接从页面读取端口列表、速率选项和表格结构，端口数与速率档位自适应。如果你的机型能用，请[提个 issue](https://github.com/MarcPolaris/SiriVision-Switch/issues) 反馈 —— 支持表靠用户报告增长。

## 实体清单

### 开关（10）

| <div align="center">开关</div> | <div align="center">底层写入</div> | <div align="center">说明</div> |
| :-- | :-- | :-- |
| 端口 N 启用状态（×9） | `POST port.cgi`（`cmd=port`） | 启用/禁用端口；改动**易失**，需按「保存配置」落盘 |
| 暂停轮询 | 本地开关 | 停止全部后台轮询；实体冻结在最后一次读数 |

### 选择器（9）

| <div align="center">选择器</div> | <div align="center">说明</div> |
| :-- | :-- |
| 端口 N 配置速率 | 选项运行时从该端口 `<select>` 生成 —— 电口与光口支持档位不同 |

### 传感器（67）

| <div align="center">分组</div> | <div align="center">实体</div> |
| :-- | :-- |
| **每端口（×9）** | 配置速率 · 发送包数 · 接收包数 · 发送包速率（pps）· 接收包速率（pps）· 发送错误包 · 接收错误包 |
| **整机** | 已连接端口数 · 总接收包数 · 总发送包数 · 配置项数量（诊断，属性带配置快照） |

> 计数是**包数不是字节数** —— 固件不提供字节计数，换算不出真实带宽。32 位计数器回绕/清零按 0 处理，不会产生负尖峰。

### 二元传感器（9）

| <div align="center">二元传感器</div> | <div align="center">属性</div> |
| :-- | :-- |
| 端口 N 链路状态 | 速率（配置/实际）、流控、包计数、pps、启用状态 |

### 按钮（3）

| <div align="center">按钮</div> | <div align="center">端点</div> | <div align="center">说明</div> |
| :-- | :-- | :-- |
| 保存配置 | `GET save.cgi` | 把易失的端口改动写入 flash |
| 清除端口统计 | `POST port.cgi?page=stats`（`cmd=stats`） | |
| 重启交换机 | `POST reboot.cgi` | **默认不创建** —— 在集成选项里开启 |

实体名通过 `translations/zh-Hans.json` 中文化。

## 安装

**Marketplace（推荐）**

[![在 Marketplace 中打开](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=MarcPolaris&repository=SiriVision-Switch&category=integration)

Home Assistant 2026.11 起，HACS 已被内置的 **Marketplace（应用市场）** 取代。本仓库不在默认目录中，需要按链接添加：

1. **设置 → Marketplace → 右上角「从链接添加」**。
2. 粘贴 `https://github.com/MarcPolaris/SiriVision-Switch`。内容类型会自动识别为**集成**；如果弹窗要求选择，请手动选「集成」。
3. 打开仓库页面，点 **安装**。
4. 若 Home Assistant 提示需要重启，从「修复」里重启，再到**设置 → 设备与服务**添加集成。

从 HACS 升级过来的用户无需任何操作——升级到 2026.11 或更新版本时，已安装内容和自定义仓库会自动迁移。

<details>
<summary>Home Assistant 2026.10 及更早（HACS）</summary>

1. HACS → 右上角 ⋮ → **自定义存储库** → 添加 `https://github.com/MarcPolaris/SiriVision-Switch`，类别选**集成**。
2. 搜索 **SiriVision Switch** 并安装。
3. 重启 Home Assistant。

</details>

**手动安装**

把 `custom_components/sirivision_switch/` 复制到 HA 的 `config/custom_components/` 目录，重启 Home Assistant。手动安装不会收到更新通知。

#### 更新

Marketplace 会为本仓库创建一个 update 实体，新版本出现在**设置 → 更新**中并附带发布说明；更新集成后需重启 Home Assistant 生效。

#### 卸载

在 Marketplace 打开本仓库页面，右上角三点菜单 → **卸载**。若集成仍在配置中，先在**设置 → 设备与服务**中删除该条目，或直接选「删除并卸载」。

## 配置

设置 → 设备与服务 → **添加集成** → 搜索 `SiriVision`。

| 字段 | 默认 | 说明 |
| :-- | :-- | :-- |
| 主机地址 | — | IP / 主机名 / 完整 URL，如 `192.168.2.7` |
| 用户名 / 密码 | `admin` / `admin` | HTTP Basic 凭据 |
| 轮询间隔 | `30` 秒 | 10–3600；配置快照固定每 300 秒 |
| 要监控的端口 | 留空 = 全部 | 支持范围写法，如 `1-5,8,9` |
| 创建错误包计数实体 | 开 | 每端口 TX/RX 错误包传感器 |
| 启用控制实体 | 开 | 关掉即纯只读监控 |
| 启用重启按钮 | 关 | 危险操作 —— 重启期间所有端口中断 |

改了交换机密码？下一次轮询收到 401 会自动弹出**重新认证**流程，填新凭据即可，所有实体 ID 保持不变。

## 自动化示例

打开网页管理前先暂停轮询（配合 iOS 快捷指令或 HA 辅助开关）：

```yaml
automation:
  - alias: "SiriVision：使用网页端时暂停轮询"
    trigger:
      - platform: state
        entity_id: input_boolean.switch_console_in_use
        to: "on"
    action:
      - service: switch.turn_on
        target:
          entity_id: switch.<你的交换机>_pause_polling
    mode: single
```

> 用完记得关回去，否则监控会一直停着。

上联口掉线告警：

```yaml
automation:
  - alias: "SiriVision：上联口断开"
    trigger:
      - platform: state
        entity_id: binary_sensor.<你的交换机>_port_9_link
        to: "off"
        for: "00:01:00"
    action:
      - service: notify.mobile_app
        data:
          title: "交换机上联口断开"
          message: "端口 9 于 {{ now().strftime('%H:%M') }} 失去链路"
```

## 工作原理与注意事项

- **传输层**：HTTP Basic 明文 `GET`，快路径访问 `info.cgi`、`port.cgi`、`port.cgi?page=stats`，配置类页面低频访问。请求串行发送 —— 嵌入式 Web 服务是单线程的。
- **解析层**：正则实现，兼容固件写出的畸形 HTML（`</td align="center">` 和不闭合的 `<select>`）。`probe.py` 可在几秒内对真机复检全部解析器。
- **写入策略**：`port.cgi` 一次 POST 同时设置 `state`、`speed_duplex`、`flow` 三项，只发一个字段会把其余项静默重置。集成因此重发全部三项，并把未改字段的当前值运行时反查回 `<option>` 编码。
- **暂停轮询**：coordinator 每次刷新前检查标志位 —— 暂停期间零 HTTP 请求，状态持久化在 `.storage/`，HA 重启后仍保持暂停。暂停不影响手动控制（开关/选择器/按钮）。
- **本地品牌图标**：HA ≥ 2026.3 直接通过 `/api/brands/integration/sirivision_switch/...` 读取集成目录内 `brand/` 下的图片，无需向 `home-assistant/brands` 提 PR。首次新增该目录需重启 HA。

**绝不开放**：VLAN 写操作、QoS、链路聚合/LACP、IP 设置、改密码、固件升级、配置恢复、恢复出厂 —— VLAN 或聚合改错一条就可能把人锁在交换机外面，这些留在厂商网页端手工操作。

## 常见问题

| 现象 | 原因 / 处理 |
| :-- | :-- |
| 网页管理端总被挤掉线 | 30 秒一次的轮询在抢交换机唯一的管理会话。用网页前先打开「暂停轮询」。 |
| 实体 `unavailable` | 交换机离线或 IP 变了；跑 `probe.py --host <ip> -u admin -p admin` 检查。 |
| 固件升级后速率选择器为空 | 页面结构变了。跑 `probe.py --forms`；表单映射为空时更新 `parser.py` 里的正则。 |
| 速率传感器显示 `unknown` | 计数需要两次轮询做差分；等一个轮询周期。 |
| 计数突然归零 | 32 位计数器回绕或被清除（按「清除端口统计」也会）。已妥善处理，不会出现负尖峰。 |
| 到处数值不对 | 跑 `python3 probe.py --host <ip> -u admin -p admin` —— 它会逐项校验解析器并打印 PASS/FAIL。 |
