# Station HUD — 本地硬件与 API 配额桌面监控仪表盘设计文档

**日期**：2026-12-28
**状态**：已审批
**参考基线**：[dashboard-implementation-manual.md](file:///home/django/dashboard/dashboard-implementation-manual.md)

---

## 1. 背景与目标（Intent & Why）

用户希望在 Ubuntu 24.04 双屏开发机上，**每次开机登录后自动弹出一个轻量级独立桌面仪表盘**，在日常主要盯外接显示器工作时，随时一眼查看本机实时硬件性能、网络状态（局域网 / 直连公网 / 代理出口 IP 与实时上下行网速）以及 AI API 剩余配额。

当前 API 配额先对接本机已安装的 `agy usage`（Antigravity），同时在后端和前端留出清晰的插件化扩展接口，方便后续按需接入其他 API 或订阅额度。

---

## 2. 目标、非目标与反目标

### 2.1 目标（Goals）
- **开机自启与双屏友好**：通过标准 XDG Autostart（`~/.config/autostart/`）在 GNOME 登录后自动启动独立桌面窗口；自动记住上次窗口所在屏幕、位置和尺寸，并在外接屏未连接时安全回退到主屏。
- **高密度暗黑工业 HUD 视觉**：延续原手册视觉规范（`#0B0D10` / `#12151B` / 琥珀金 `#E6B86A` / 红灯告警 `#E05A4F`、36 段环形仪表盘、LED 分段进度条、60 秒趋势微折线）。
- **准确、贴合本机硬件的实时监控**：
  - `HOST`：主机名、OS/内核版本、开机时长（`UPTIME`）、数据延迟（`DATA AGE`）、SSH 只读状态、**局域网 IP + 直连公网 IP + 代理出口 IP**、**实时上下行网速（↑ / ↓）**。
  - `CPU MOD`：型号、核心/线程数、实时占用环形表盘、**CPU 封装温度（°C）**、1 分钟均值与峰值 LED 分段条、进程数、60 秒趋势折线。
  - `GPU MOD`：型号、占用环形表盘、VRAM LED 分段条、实时功耗（W，兼容功耗上限 `[N/A]` 场景）、核心温度（°C）。
  - `MEMORY`：物理内存（RAM）与 Swap 占用率及容量。
  - `STORAGE`：真实本地挂载分区（过滤虚拟/系统伪挂载，含 `efivarfs`），支持 80% 琥珀 / 90% 红色阈值高亮。
- **Antigravity 配额与插件化扩展**：
  - 实时对接 `agy usage --json`，清晰展示各模型组（`Gemini Models`、`Claude and GPT models`）的 **5 小时（5h）** 与 **每周（7d）** 两套剩余配额、LED 分段条及重置倒计时，支持手动立即刷新。
  - 提供统一的 `QuotaProvider` 接口与配置注册机制，后续接入其他 API 无需改动轮询核心或前端主框架。
- **单实例保护与静默降级**：重复启动时唤起已有窗口而非多开；外部命令（`agy`、`nvidia-smi`）或公网 IP 查询失败/断网时，对应字段优雅降级，不阻塞硬件监控 1s 刷新。

### 2.2 非目标（Non-Goals）
- **放弃 Windows / macOS 跨平台兼容**（用户已明确确认，专注 Linux / Ubuntu 最佳实践）。
- 不做多机远程监控汇总或跨机 Agent。
- 不做系统托盘常驻/隐藏模式（关闭窗口即退出；窗口以独立桌面窗口形态常开）。
- 不做全屏 Kiosk 或 OLED 防烧屏逻辑。
- 本期不内置第三方 API（如 OpenAI、Anthropic、Codex）的具体鉴权与账单查询实现，仅提供扩展接口与配置骨架。

### 2.3 反目标（Anti-Goals）
- **不能成为性能负担**：自身常驻 CPU 占用不得明显影响开发工作（目标均值 < 2%），不得因同步阻塞网络请求或子进程导致界面卡顿、掉帧或 `DATA AGE` 飙升。
- **不能误报或显示脏数据**：不得把 Clash Verge 虚拟 TUN 网卡（`Meta / 198.18.0.1`）当成本机局域网 IP，不得对虚拟网卡和物理网卡重复计流量，不得把 96% 占用的 `efivarfs` 误报为磁盘红灯告警。
- **不能依赖未公开私有接口**：不探测 Clash 或 Antigravity 的未公开内部端口/内存状态，只使用公开 CLI（`agy usage --json`）、系统 `/proc`/`/sys`、`nvidia-smi` 和公开可配置的 IP 查询端点。

---

## 3. 已验证的环境约束与硬件事实

以下为目标主机实测结果（2026-12-28）：
- **操作系统与桌面**：Ubuntu 24.04.5 LTS，GNOME on X11（`XDG_SESSION_TYPE=x11`，`DISPLAY=:1`），已有 `~/.config/autostart/` 目录。
- **双屏布局**：
  - `DP-4`（笔记本主屏）：`2560×1600+0+0`
  - `DP-1`（外接副屏）：`2560×1440+2560+0`
- **Python 与系统图形库**：Python 3.12.3；系统已预装 `python3-gi`、`Gtk 3.0`、`Gdk 3.0`、`WebKit2 4.1`（可直接 `import gi`）；未预装系统级 `psutil`（需在 `--system-site-packages` 虚拟环境中安装 `psutil`）。
- **CPU 与温度传感器**：`13th Gen Intel(R) Core(TM) i9-13900HX`（24 物理核 / 32 逻辑线程）；`/sys/class/hwmon` 中 `coretemp` 提供 `Package id 0` 封装温度。
- **GPU**：`NVIDIA GeForce RTX 4050 Laptop GPU`；`nvidia-smi` 可用，但 `power.limit` 返回 `[N/A]`，采集器必须容错解析。
- **磁盘挂载**：真实分区为 `/`（`ext4`，195G）与 `/media/django/新加卷`（`ntfs3`，732G）；存在 `/sys/firmware/efi/efivars`（`efivarfs`，96%）和 `/boot/efi`（`vfat`），必须过滤。
- **网络与代理**：物理无线网卡 `wlp0s20f3`（`192.168.1.19/24`）；Clash Verge 在 TUN 模式下创建了 `Meta` 网卡（`198.18.0.1/30`），且环境变量中未设置 `http_proxy`/`https_proxy`。
- **Antigravity CLI**：`/home/django/.local/bin/agy` 可用，`agy usage --json` 返回结构化 JSON，包含 `command.data.groups[]`，每组含 `name` 和 `buckets[]`（每项含 `id`、`name`、`window` (`"weekly"` / `"5h"`)、`remaining_fraction` (`0..1`)、可选 `reset_time` ISO-8601 UTC 时间戳）。

---

## 4. 方案对比与选型（Approaches）

在明确需求与放弃 Windows 兼容后，对比了三种可行方案（Electron 内存过重、纯终端 TUI 无法达到 HUD 视觉效果，前期已排除）：

| 方案 | 实现方式 | 优点 | 代价 / 取舍 |
|------|----------|------|-------------|
| **方案 A：`pywebview` + 原生前端** | 单进程 Python 轮询 + `pywebview` 封装 WebKit2 + `js_api` 桥接 HTML/CSS/SVG | 沿用原手册、保留 Windows 跨平台、无需本地端口 | 额外引入 `pywebview` 封装层，双屏 X11 坐标精确恢复偶尔受封装限制 |
| **方案 B：原生 PyGObject（GTK3/WebKit2 4.1）+ 进程内微 HTTP + 原生前端（已选）** | 去掉 `pywebview`，直接用本机 `Gtk`/`Gdk`/`WebKit2` 建窗；进程内 `127.0.0.1:0` 标准库 HTTP 提供快照 JSON 与静态页，前端零构建 HTML/CSS/SVG | 外部 Python 依赖仅剩 `psutil`；对双屏显示器几何、窗口位置恢复、单实例与暗黑标题栏有 100% 原生控制力；`fetch('/api/snapshot')` 规避 WebKit2 JS 桥接接口版本差异且便于 `curl` 排障 | 绑定 Linux GTK（无 Windows 兼容）；需自写约 50–80 行 GTK 窗口与 HTTP 服务胶水代码 |
| **方案 C：PySide6 / Qt 纯原生绘制** | 放弃 WebView，用 Qt + `QPainter` 手绘环形表盘和 LED 分段条 | 启动略快、纯原生绘制 | 依赖包体积大；手绘高密度工业 HUD 与后续动态扩展多 API 卡片迭代成本高 |

**最终选定：方案 B**。原因：用户已明确同意放弃 Windows 兼容，本机已具备完整 `Gtk 3.0 + WebKit2 4.1` 环境，方案 B 在依赖极简、双屏体验稳定性和 HUD 前端迭代效率之间达到最佳平衡。

---

## 5. 详细设计

### 5.1 角色分工与决定归属
- **用户明确决定**：
  - 开机自启、独立桌面窗口形态（非托盘、非桌面置底组件），主要服务于外接屏工作时的双屏查看习惯。
  - API 配额当前仅对接 `agy usage`，并为未来其他 API 预留扩展接口。
  - 在原手册 6 块卡片基础上新增：**CPU 温度**、**实时上下行网速**、**局域网 IP + 直连公网 IP + 代理出口 IP**。
  - 放弃 Windows 兼容，采用 **方案 B（原生 GTK3/WebKit2 4.1 + 原生 HTML/CSS/SVG）**。
- **设计默认决策（Agent's calls，供审批确认）**：
  - 前后端通信采用进程内 `127.0.0.1:0`（OS 分配随机空闲端口）标准库 `ThreadingHTTPServer`，仅暴露只读静态文件、`GET /api/snapshot` 和 `POST /api/refresh`。
  - 窗口单实例通过 `Gtk.Application` 唯一 `application_id`（如 `local.station.hud`）实现，重复启动直接激活已有窗口。
  - 窗口统一使用 GTK 原生暗黑标题栏，**不提供无边框（`--frameless`）模式及自定义 HTML 标题栏/窗口控制桥接**，避免引入额外 IPC 和挤占 HUD 纵向空间。
  - CPU 温度取 `coretemp` 的 `Package id 0`（若缺失则取各核最高温），告警阈值与 GPU 保持一致（`≥ 85°C` 标红，`≥ 75°C` 琥珀）。
  - 公网/代理出口 IP 通过可配置的国内直连端点列表与海外端点列表分别探测（3s 超时、5 分钟周期 + 手动刷新即时更新），仅使用公开 HTTP IP 回显服务；在 Clash 规则模式下自动呈现直连与代理出口两个不同 IP，全局模式下如实显示同一出口 IP。若配置可选 `proxy_url`，仅支持标准 `http://` / `https://` 代理（兼容 Clash Verge 混合端口，保持零额外网络依赖），不支持的协议清晰降级并记录告警。
  - 第三方 Python 依赖仅安装 `psutil`（在 `.venv --system-site-packages` 中复用系统 `gi`）。

### 5.2 目录与模块划分
```text
/home/django/dashboard/
├── dashboard-implementation-manual.md   # 原参考手册（保留）
├── docs/superpowers/specs/              # 设计文档
├── pyproject.toml
├── requirements.txt                     # 仅 psutil（开发测试可选 pytest）
├── config.example.json                  # 默认配置模板
├── main.py                              # 启动入口：加载配置、启动采集服务、HTTP 服务与 GTK 窗口
├── scripts/
│   └── install_autostart.py             # 生成/卸载 ~/.config/autostart/station-hud.desktop
├── backend/
│   ├── __init__.py
│   ├── config.py                        # 配置读取（~/.config/station-hud/config.json）与默认合并
│   ├── state.py                         # 窗口几何状态持久化（~/.config/station-hud/window-state.json）
│   ├── service.py                       # 分级后台轮询调度、60s 滑动缓冲、线程安全快照、手动刷新防抖
│   ├── server.py                        # 127.0.0.1:0 轻量 HTTP 服务（ui/ + /api/snapshot + /api/refresh）
│   ├── window.py                        # Gtk.Application + Gtk.Window + WebKit2.WebView + 双屏坐标恢复
│   └── collectors/
│       ├── __init__.py
│       ├── host.py                      # 主机名、OS/内核、Uptime、SSH 只读检测
│       ├── cpu.py                       # CPU 型号、核/线程、实时占用、1m 均值/峰值、60s 趋势、封装温度
│       ├── gpu.py                       # nvidia-smi（容错 [N/A]）+ Linux DRM sysfs 降级
│       ├── memory.py                    # RAM & Swap
│       ├── storage.py                   # 分区过滤（含 efivarfs）与空间统计
│       ├── network.py                   # 物理网卡过滤、局域网 IP、实时 ↑/↓ 网速、直连公网/代理出口 IP
│       └── quota/
│           ├── __init__.py
│           ├── base.py                  # QuotaProvider 抽象基类与标准数据结构
│           ├── registry.py              # 按配置加载/注册多个 Provider
│           ├── antigravity.py           # agy usage --json 解析器（5h + 7d 桶与倒计时）
│           └── generic.py               # 预留通用 file / command Provider，方便无代码接入简单脚本
├── ui/
│   ├── index.html                       # 三行网格骨架
│   ├── style.css                        # 暗黑工业 HUD 主题、分段条、告警配色
│   └── app.js                           # 1s 轮询 /api/snapshot、SVG 环形表盘、LED 条、多 Provider 卡片渲染
└── tests/
    ├── test_collectors.py
    ├── test_network.py
    ├── test_quota.py
    ├── test_service.py
    └── test_window_geometry.py          # 纯逻辑单元测试：双屏边界校验与回退算法
```

### 5.3 后台分级轮询与数据流
```text
[分级后台采集线程（daemon）]
  ├─ Fast   (1s)  : CPU(含温度/60s缓冲) / GPU / Memory / Network(↑↓网速) / Uptime
  ├─ Medium (10s) : Storage / Host(LAN IP, SSH, OS)
  ├─ Quota  (60s) : QuotaRegistry（当前为 agy usage --json）  ← 可由 /api/refresh 触发
  └─ NetIP  (300s): Direct Public IP + Proxy Exit IP          ← 可由 /api/refresh 触发
          │
          ▼  (threading.RLock 保护的内存快照)
[In-Process ThreadingHTTPServer (127.0.0.1:ephemeral_port)]
  ├─ GET  /               → ui/index.html 及静态资源
  ├─ GET  /api/snapshot   → 完整 JSON 快照（含即时计算的 data_age_s）
  └─ POST /api/refresh    → 异步触发 Quota + NetIP 刷新（带 3s 防抖合并，立即返回 202）
          │
          ▼  (每秒 fetch，失败保留上次画面并标红 DATA AGE)
[GTK3 Window + WebKit2 4.1 WebView]
```

**关键健壮性细节**：
- 任意采集器内部全量异常捕获，失败返回明确的降级状态，不影响其他模块更新。
- 启动时立即异步触发一次 `Medium`、`Quota`、`NetIP` 首次采集，窗口打开瞬间即可显示本地硬件数据，公网 IP 和配额在 1–2 秒内补齐，不阻塞窗口首屏弹出。
- `agy usage --json` 执行时显式查找 `agy`（支持配置自定义绝对路径，并补齐 `~/.local/bin` 到 `PATH`，避免 GNOME autostart 环境下精简 `PATH` 找不到 `~/.local/bin/agy`！）。**这是一个关键的开机自启坑点，必须在实现中处理。**

### 5.4 网络与三类 IP 采集规则（`network.py`）
1. **虚拟/隧道网卡黑名单（可配置扩展）**：默认排除 `lo`、`Meta`、`tun*`、`tap*`、`utun*`、`docker*`、`br-*`、`veth*`、`virbr*`、`wg*`、`tailscale*`、`zt*`。
2. **实时网速（1s）**：对所有处于 `UP` 状态且不在黑名单内的物理网卡求和计算 `bytes_sent` / `bytes_recv` 差值除以 `time.monotonic()` 间隔，得出 `rx_bps`、`tx_bps`（字节/秒），并记录活跃物理接口名（如 `wlp0s20f3`）。首次采样显示 `0 B/s`；若计数器回绕或接口切换则钳位为 `0`。
3. **局域网 IP（10s）**：从活跃物理网卡中取首个非链路本地（非 `169.254.*`）的 IPv4 地址（如 `192.168.1.19`）。
4. **直连公网 IP 与代理出口 IP（300s + 手动刷新）**：
   - 使用标准库 `urllib.request`（短超时 3s，按序尝试候选端点，读到合法 IPv4/IPv6 文本即止）：
     - `direct_ip_urls`（默认国内直连回显服务，如 `["https://ip.3322.net", "https://myip.ipip.net/s"]`）→ `direct_ip`
     - `proxy_ip_urls`（默认海外回显服务，如 `["https://api.ipify.org", "https://api.ip.sb/ip"]`）→ `proxy_ip`
   - 支持在 `config.json` 中可选配置 `proxy_url`（仅支持 `http://` / `https://` 代理，匹配 Clash Verge 混合端口，直接复用标准库 `urllib.request.ProxyHandler` 以保持仅 `psutil` 一个外部依赖；配置 `proxy_url` 时显式给 `proxy_ip` 走该代理、给 `direct_ip` 显式绕过代理；若填入 `socks5://` 等不支持的协议则记日志告警并降级为系统默认路由）。
   - 查询失败时返回 `null`（前端显示 `--`），记录 `updated_at` 与 `error` 状态，不抛异常。

### 5.5 硬件采集特殊处理
- **CPU 温度（`cpu.py`）**：优先读取 `psutil.sensors_temperatures()` 中 `coretemp` 的 `Package id 0`（兼容 AMD `k10temp` 的 `Tctl`/`Tdie`）；找不到则回退扫描 `/sys/class/hwmon/hwmon*/temp*_input`；均不可用返回 `null`。
- **GPU（`gpu.py`）**：
  - 调用 `nvidia-smi --query-gpu=name,utilization.gpu,memory.used,memory.total,power.draw,power.limit,temperature.gpu --format=csv,noheader,nounits`（超时 2s）。
  - 对每个数值字段做 `[N/A]` / `[Not Supported]` 安全解析为 `null`。当 `power_limit_w` 为 `null`（本机 RTX 4050 实测情况）时，前端功耗区直接展示实时瓦数（如 `3.0 W`）及可选的参考刻度条（默认参考上限可配置，如 `115 W`，或隐藏百分比只亮数值），避免出现 `NaN%`。
  - 无 `nvidia-smi` 时回退 Linux `/sys/class/drm/card*/device/`。
- **Storage（`storage.py`）**：
  - 过滤 `fstype` 属于：`tmpfs`, `devtmpfs`, `squashfs`, `overlay`, `proc`, `sysfs`, `cgroup`, `cgroup2`, `autofs`, `fuse.portal`, `efivarfs`, `tracefs`, `debugfs`, `pstore`, `securityfs`, `ramfs`, `mqueue`, `hugetlbfs`, `rpc_pipefs`, `nsfs`。
  - 过滤挂载前缀：`/snap/`, `/run/`, `/sys/`, `/proc/`, `/dev/` 以及精确 `/boot/efi`。
  - 按 `device` 去重，保留最短挂载点路径。

### 5.6 插件化 API 配额架构（`backend/collectors/quota/`）
所有 API 额度 Provider 实现统一接口：
```python
class QuotaProvider(ABC):
    provider_id: str      # 例如 "antigravity"
    display_name: str     # 例如 "ANTIGRAVITY"

    @abstractmethod
    def collect(self) -> dict:
        """返回标准 Provider 快照字典，不得抛出未捕获异常。"""
```

每个 Provider 返回统一结构，前端按数组通用渲染，后续加新 API 零前端改动：
```json
{
  "id": "antigravity",
  "name": "ANTIGRAVITY",
  "source": "agy usage --json",
  "status": "ok",
  "error": null,
  "updated_at": 1798464000.0,
  "groups": [
    {
      "name": "GEMINI",
      "buckets": [
        { "window": "5h", "label": "5H", "percent": 98.2, "reset_at": "2026-12-28T17:33:56Z" },
        { "window": "weekly", "label": "7D", "percent": 99.5, "reset_at": "2026-12-28T13:22:30Z" }
      ]
    },
    {
      "name": "CLAUDE / GPT",
      "buckets": [
        { "window": "5h", "label": "5H", "percent": 100.0, "reset_at": null },
        { "window": "weekly", "label": "7D", "percent": 100.0, "reset_at": null }
      ]
    }
  ]
}
```
- **倒计时计算**：后端输出原始 `reset_at`（ISO-8601 UTC），前端每秒按本地时钟动态计算剩余时间（如 `4h 29m`），保证在 60s 轮询间隔内倒计时依然平滑跳动。
- **扩展方式**：未来新增 OpenAI / Claude API / Codex 等 Provider 时，只需在 `backend/collectors/quota/` 新增一个继承 `QuotaProvider` 的模块并在 `registry.py` 注册，然后在 `~/.config/station-hud/config.json` 的 `quota.providers` 列表启用即可；简单场景也可直接配置内置 `file` 或 `command` Provider。

### 5.7 完整快照 JSON 契约（`GET /api/snapshot`）
```json
{
  "timestamp": 1798464000.12,
  "data_age_s": 0.2,
  "host": {
    "name": "ubuntu-dev",
    "os": "Ubuntu 24.04.5 LTS",
    "kernel": "6.8.0",
    "ssh_active": false,
    "uptime_s": 123456
  },
  "network": {
    "interface": "wlp0s20f3",
    "lan_ip": "192.168.1.19",
    "direct_ip": "203.0.113.10",
    "proxy_ip": "198.51.100.25",
    "ip_updated_at": 1798463950.0,
    "rx_bps": 1258291.0,
    "tx_bps": 45056.0
  },
  "cpu": {
    "model": "i9-13900HX",
    "cores": 24,
    "threads": 32,
    "percent": 14.2,
    "temp_c": 56.0,
    "avg_1m": 15.8,
    "peak_1m": 28.4,
    "processes": 412,
    "history_60s": [12.1, 13.5, 14.2]
  },
  "gpu": {
    "available": true,
    "model": "RTX 4050 Laptop",
    "percent": 2.0,
    "vram_used_mb": 466,
    "vram_total_mb": 6141,
    "power_w": 3.03,
    "power_limit_w": null,
    "temp_c": 41.0
  },
  "memory": {
    "percent": 38.4,
    "used_gib": 12.3,
    "total_gib": 32.0,
    "swap_percent": 0.0,
    "swap_used_gib": 0.0,
    "swap_total_gib": 8.0
  },
  "storage": [
    { "mount": "/", "label": "ROOT", "percent": 31.0, "free_gib": 130.0, "total_gib": 195.0 },
    { "mount": "/media/django/新加卷", "label": "新加卷", "percent": 43.0, "free_gib": 422.0, "total_gib": 732.0 }
  ],
  "quotas": [
    { "id": "antigravity", "name": "ANTIGRAVITY", "status": "ok", "groups": ["..."] }
  ]
}
```

### 5.8 GTK 双屏窗口与开机自启（`window.py` & `install_autostart.py`）
- **窗口几何保存与恢复**：
  - 状态文件：`~/.config/station-hud/window-state.json`，记录 `{ "x": int, "y": int, "width": int, "height": int }`。
  - 每次 `configure-event` 防抖（500ms）及 `delete-event` 时写盘。
  - 启动恢复算法（纯函数抽离，便于单测）：读取 `Gdk.Display.get_default()` 所有已连接显示器的矩形列表 `[(mx, my, mw, mh), ...]`。若上次保存窗口的中心点落在任意已连接显示器内（且至少保证标题栏可见、尺寸不超过该显示器工作区），则恢复原坐标与尺寸；否则回退至主显示器居中显示默认尺寸（`1120 × 700`）。
- **暗黑标题栏与兼容开关**：
  - 统一使用 GTK 原生窗口边框与暗黑偏好 `gtk-application-prefer-dark-theme = True`（不做无边框模式，因此前端无需自绘标题栏，后端也无需暴露窗口拖动/最小化/关闭控制接口）。
  - 启动参数支持：`--disable-compositing`（自动设置 `WEBKIT_DISABLE_COMPOSITING_MODE=1` 以防 WebKitGTK 花屏）、`--reset-window`（重置窗口位置回主屏）、`--devtools`（可选开启 WebKit Inspector 便于调试）。
- **开机自启（`scripts/install_autostart.py`）**：
  - 生成 `~/.config/autostart/station-hud.desktop`，`Exec` 指向项目 `.venv/bin/python /home/django/dashboard/main.py`，并配置 `X-GNOME-Autostart-Delay=3`（等待桌面环境、网络与 Clash 虚拟网卡初始化完成，避免开机瞬间首轮检测全空）。
  - 提供 `--uninstall` 参数方便一键移除自启项。

### 5.9 UI 视觉与三行布局规范
延续原手册配色与字体（`#0B0D10` 背景、`#12151B` 卡片、`#2A303C` 细边框、`#E6B86A` 琥珀金、`#E6EAF2` 亮白、`#8A94A6` 次要文字、`#202530` 未激活槽、`#E05A4F` 告警红；等宽字体 + `tabular-nums`）：
- **Row 1（3 列，`1.15fr | 1.5fr | 1.35fr`）**：
  - **HOST**：主机名、OS/内核、UPTIME、DATA AGE、SSH 状态徽章（未运行则弱化/隐藏）；下方紧凑网络区显示 `LAN` / `PUB`（直连公网）/ `EXIT`（代理出口）三行 IP（若 `PUB == EXIT` 可保留原值并加小标识如 `SAME`）与实时 `↑ / ↓` 网速（自适应 `KB/s` / `MB/s`）。
  - **CPU MOD**：型号与 `24C / 32T`；左侧 36 段 SVG 环形表盘，右侧展示 **CPU 封装温度**（`≥75°C` 琥珀、`≥85°C` 红）、1m Avg / Peak LED 分段条、进程数；底部 60 秒 SVG `<polyline>` 趋势折线。
  - **GPU MOD**：型号；左侧 36 段 SVG 环形表盘，右侧展示核心温度、VRAM LED 分段条与容量、实时功耗 W（有上限时配 LED 条，无上限时简洁显示实时瓦数）。
- **Row 2（通栏）**：
  - **MEMORY**：单行高密度 RAM LED 条 + Swap 指标。
  - **STORAGE**：各真实分区 LED 分段条、百分比、剩余/总容量，≥80% 琥珀、≥90% 标红。
- **Row 3（通栏）**：
  - **API QUOTA**：按 `quotas[]` 动态渲染各 Provider 子面板，右上角带数据源标识、上次更新时间与**手动刷新按钮**（点击同时刷新配额与公网/代理 IP）。
  - Antigravity 面板按模型组（`GEMINI`、`CLAUDE / GPT`）分行，每行并排展示 `5H` 和 `7D` 两条 LED 分段条、剩余百分比与动态重置倒计时；任意桶 ≤20% 琥珀、≤10% 标红。

---

## 6. 留给实施阶段决定的细节（Left to the Builder）

以下实现细节可由开发与计划阶段自行敲定，无需再次回询用户：
- 具体的 CSS 间距、SVG 半径/角度几何参数、字号微调与响应断点（保证默认 `1120 × 700` 与最小 `900 × 580` 不出现滚动条或文字裁切即可）。
- `config.json` 具体字段命名及环境变量覆盖优先级。
- `pytest` 或标准库 `unittest` 测试框架选择与 mock 结构。
- 公网 IP 查询的具体候选国内/海外纯文本回显 URL 默认列表（要求 HTTPS 优先、响应体纯文本或简单正则提取 IP、短超时、可在 `config.json` 替换）。
- 是否在 `window.py` 中禁用 WebKit 右键默认菜单（生产默认关闭，带 `--devtools` 开关可开启 WebKit Inspector 调试）。
- 是否初始化 Git 仓库进行提交管理（当前目录尚非 Git 仓库）。

---

## 7. 验收标准

1. **端到端实机运行**：在当前 Ubuntu 24.04 双屏 X11 环境下运行 `main.py`，无报错弹出暗黑 HUD 独立窗口，无花屏/黑屏。
2. **双屏位置记忆与回退**：拖动窗口到外接屏（`DP-1`）或笔记本屏（`DP-4`）并调整尺寸，关闭重启后精确恢复原位置；单元测试覆盖“外接屏拔出后自动回退主屏”场景。
3. **硬件与网络数据准确**：
   - CPU 显示 i9-13900HX（`24C / 32T`）及真实封装温度；
   - GPU 显示 RTX 4050 Laptop 且 `power.limit = [N/A]` 不报错；
   - Storage 显示 `/` 与 `/media/django/新加卷`，**不显示** `efivarfs`；
   - HOST 显示真实局域网 IP（`192.168.1.19`，非 `198.18.0.1`）、直连公网 IP、代理出口 IP 及实时 `↑ / ↓` 网速；
   - `DATA AGE` 稳定保持在 `< 1.5s`。
4. **API 配额与扩展性**：Antigravity 卡片正确展示 Gemini 和 Claude/GPT 的 `5H` 与 `7D` 剩余百分比与重置倒计时，点击手动刷新生效；通过单测验证新增自定义 `QuotaProvider` 可无缝接入快照。
5. **开机自启与单实例**：安装 `.desktop` 自启文件后，模拟在精简 `PATH` 环境下启动仍能找到 `~/.local/bin/agy`；重复执行启动命令时唤起已有窗口不产生多实例。
6. **轻量化**：稳定运行 60 秒后进程常驻 CPU 均值 `< 2%`。
