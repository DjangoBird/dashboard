# 本地硬件 + Antigravity 桌面监控仪表盘实施手册（Linux 优先 / 跨平台）

> **用途**：本手册用于在切换到 Linux 环境后直接指导开发实施。采用 **Python + pywebview + 原生 HTML/CSS/SVG** 方案，实现轻量级独立桌面窗口，视觉风格对齐高密度暗黑工业 HUD 仪表盘。

---

## 1. 需求与范围定义

### 1.1 包含功能（In Scope）
- **独立桌面窗口**：无浏览器地址栏/标签页，暗黑自定义标题栏，支持拖动、最小化、关闭、窗口缩放。
- **单机实时硬件监控**：
  - **HOST 主机卡**：主机名、操作系统与内核版本、SSH 服务状态（可选检测）、数据延迟（`DATA AGE`）、开机时长（`UPTIME`）。
  - **CPU MOD**：CPU 型号、核心/线程数（`xC / yT`）、环形分段仪表盘（实时占用 %）、1 分钟均值与峰值分段条、进程总数、最近 60 秒占用趋势微折线图。
  - **GPU MOD**：显卡型号、环形分段仪表盘（GPU 占用 %）、显存（VRAM）占用条、实时功耗（W）、核心温度（°C）。
  - **MEMORY 内存条**：物理内存（RAM）与 Swap 占用率、已用/可用/总容量。
  - **STORAGE 本机存储**：本机真实挂载分区（如 `/`, `/home`, `/data`）的 LED 分段进度条、使用率、剩余空间、总容量，支持 80%（琥珀色）/ 90%（红色）阈值告警高亮。
- **Antigravity 配额监控**：
  - 展示重置倒计时（`REMAINING`）、各模型池（如 `GEMINI`、`CLAUDE / ...`）剩余百分比与分段条、AI Credits（如数据源提供）、刷新状态与数据源标识。

### 1.2 暂不包含（Out of Scope）
- 不做多设备远程汇总（无跨机 Agent）。
- 不做开机常驻 / 全屏 Kiosk / OLED 防烧屏逻辑。
- 暂不接入 Codex 或其他第三方 AI 订阅面板（架构上保留卡片扩展位）。

---

## 2. 技术栈与架构设计

### 2.1 技术选型
- **语言与运行时**：Python 3.10+
- **桌面窗口**：`pywebview`（Linux 复用系统 GTK + WebKitGTK；Windows 复用 Edge WebView2）
- **硬件采集**：
  - `psutil`：CPU、内存、磁盘、进程数、Uptime（跨平台）
  - NVIDIA GPU：`nvidia-smi --query-gpu=... --format=csv,noheader,nounits`
  - AMD / Intel GPU（Linux 降级）：读取 `/sys/class/drm/card*/device/` 与 `hwmon`
- **前端界面**：纯原生 HTML5 + CSS3 + SVG + ES6（零 Node/Webpack 构建依赖，改动即生效）

### 2.2 目录结构
```text
station-hud/
├── pyproject.toml              # 项目元信息与依赖声明
├── requirements.txt            # psutil, pywebview
├── config.example.json         # 默认配置模板（采样频率、磁盘过滤、Antigravity 数据源）
├── main.py                     # 启动入口：加载配置、启动采集线程与 pywebview 窗口
├── backend/
│   ├── __init__.py
│   ├── config.py               # 配置读取与默认值合并
│   ├── service.py              # 后台轮询服务、60s 滑动窗口缓冲、线程安全快照
│   ├── api.py                  # 暴露给前端 JS 的桥接 API（get_snapshot, refresh_ag, window 控制）
│   └── collectors/
│       ├── __init__.py
│       ├── host.py             # 主机名、OS、Uptime、SSH 状态检测
│       ├── cpu.py              # CPU 型号、核心数、实时占用、1 分钟均值/峰值、趋势数组
│       ├── gpu.py              # NVIDIA (nvidia-smi) + Linux sysfs 降级采集
│       ├── memory.py           # RAM / Swap 采集
│       ├── storage.py          # 分区过滤与空间统计
│       └── antigravity.py      # Antigravity 配额 Provider（CLI 命令 / 本地 JSON / 降级态）
├── ui/
│   ├── index.html              # 仪表盘三行网格骨架
│   ├── style.css               # 暗黑工业 HUD 主题、分段条与告警样式
│   └── app.js                  # 定时拉取快照、SVG 环形仪表盘与 LED 分段条渲染
└── tests/
    ├── test_collectors.py      # 硬件采集器输出结构与边界测试
    └── test_antigravity.py     # Antigravity 解析与降级逻辑测试
```

### 2.3 数据流
```text
[Collectors (1s/5s/60s 分级轮询)]
        │
        ▼
[TelemetryService (内存快照 + 60s CPU 环形队列 + 时间戳)]
        │  pywebview js_api
        ▼
[WebView UI (每 1s 调用 get_snapshot() 增量更新 DOM/SVG)]
```
- **分级轮询**：CPU/GPU/RAM 每 `1s` 采集一次；磁盘每 `10s` 采集一次；Antigravity 配额每 `60s` 采集一次（支持界面点击手动立即刷新），避免频繁触发外部命令。

---

## 3. Linux 环境适配要点

### 3.1 系统依赖安装（`pywebview` WebKitGTK 后端）
- **Ubuntu / Debian**：
  ```bash
  sudo apt update
  sudo apt install -y python3-venv python3-gi python3-gi-cairo gir1.2-gtk-3.0 gir1.2-webkit2-4.1
  # 注：较老的 Ubuntu 20.04/22.04 若无 4.1，改装 gir1.2-webkit2-4.0
  ```
- **Arch Linux**：
  ```bash
  sudo pacman -S --needed python gtk3 webkit2gtk-4.1 python-gobject
  ```
- **Fedora**：
  ```bash
  sudo dnf install -y python3-gobject gtk3 webkit2gtk4.1
  ```
- **Python 虚拟环境**（注意加 `--system-site-packages` 以复用系统 `python3-gi`）：
  ```bash
  python3 -m venv --system-site-packages .venv
  source .venv/bin/activate
  pip install psutil pywebview
  ```

### 3.2 Wayland 与 X11 兼容性
- 部分 Wayland 合成器下，GTK 无边框窗口（`frameless=True`）拖拽或 WebKit 硬件加速可能出现异常。
- 启动脚本需支持环境变量开关：
  - 默认使用系统窗口或标准 `frameless=False`（带系统深色标题栏，最稳）；提供 `--frameless` 参数开启无边框模式。
  - 若遇 WebKitGTK 黑屏/闪烁，在启动前自动或手动设置 `WEBKIT_DISABLE_COMPOSITING_MODE=1`。

### 3.3 Linux 硬件采集细节
- **CPU 型号**：解析 `/proc/cpuinfo` 的 `model name`（兼容 ARM/x86，失败回退 `platform.processor()`）。
- **SSH 状态**：检测 `sshd` 进程或 `systemctl is-active sshd`/`ssh`（仅只读检测，失败则隐藏该标签）。
- **GPU 采集优先级**：
  1. 检测到 `nvidia-smi`：查询 `name, utilization.gpu, memory.used, memory.total, power.draw, power.limit, temperature.gpu`。
  2. 无 `nvidia-smi`：尝试读取 `/sys/class/drm/card*/device/gpu_busy_percent` 与对应 `hwmon/temp1_input`。
  3. 均不可用：返回 `available: false`，卡片优雅显示 `NO GPU TELEMETRY`。
- **磁盘过滤规则**：
  - 过滤掉 `fstype` 属于 `tmpfs`, `devtmpfs`, `squashfs`, `overlay`, `proc`, `sysfs`, `cgroup*`, `autofs`, `fuse.portal` 的挂载点。
  - 过滤 `/snap/*`, `/boot/efi`, `/run/*`。
  - 按 `device` 去重，避免 bind mount 重复显示。

---

## 4. Antigravity 配额采集设计

仅使用公开、用户显式配置的数据源（不探测未公开的内部进程或私有端口），提供 2 种可切换 Provider：

1. **CLI / 自定义命令模式（`provider: "command"`）**：
   - 在 `config.json` 中配置命令（例如用户本机已安装的 `agy` 或社区配额查询工具/自定义脚本，输出 JSON 或文本）。
   - 解析字段：`remaining_label`（如 `5 h`）、`pools`（数组：`[{ "name": "GEMINI", "percent": 100 }, { "name": "CLAUDE / ...", "percent": 100 }]`）、`credits`（可选）、`updated_at`。
2. **本地 JSON 文件模式（`provider: "file"`）**：
   - 读取 `~/.config/station-hud/antigravity.json`（或配置文件指定路径），方便用户通过外部脚本或定时任务更新。
3. **未配置 / 异常降级**：
   - 当命令不存在或文件未创建时，UI 不报错、不卡顿，卡片显示 `OFFLINE / NOT CONFIGURED` 与简短配置提示，硬件监控正常刷新。

### 统一快照 JSON 契约（示例）
```json
{
  "timestamp": 1735389000.12,
  "data_age_s": 0.1,
  "host": {
    "name": "LINUX-DEV",
    "os": "Ubuntu 24.04 LTS",
    "ssh_active": true,
    "uptime_s": 682800
  },
  "cpu": {
    "model": "Ryzen AI 9 HX 370",
    "cores": 12,
    "threads": 24,
    "percent": 13.0,
    "avg_1m": 16.0,
    "peak_1m": 20.0,
    "processes": 421,
    "history_60s": [12, 14, 16, 13]
  },
  "gpu": {
    "available": true,
    "model": "RTX 4060 Laptop",
    "percent": 0.0,
    "vram_used_mb": 1024,
    "vram_total_mb": 8192,
    "power_w": 12.5,
    "power_limit_w": 115.0,
    "temp_c": 46
  },
  "memory": {
    "percent": 42.5,
    "used_gib": 13.6,
    "total_gib": 32.0,
    "swap_percent": 0.0
  },
  "storage": [
    { "mount": "/", "label": "ROOT", "percent": 45.2, "free_gib": 260.4, "total_gib": 476.0 }
  ],
  "antigravity": {
    "status": "ok",
    "source": "command",
    "remaining": "5 h",
    "pools": [
      { "name": "GEMINI", "percent": 100 },
      { "name": "CLAUDE / GPT", "percent": 100 }
    ],
    "updated_at": 1735388980
  }
}
```

---

## 5. UI 视觉与布局规范（对齐参考图）

### 5.1 色彩系统
- **背景底色**：`#0B0D10`
- **卡片底色**：`#12151B`（微弱内阴影 + `1px solid #2A303C` 细边框，圆角 `6px`）
- **主强调色（琥珀金）**：`#E6B86A`（用于主标题、CPU/GPU 仪表高亮、高占用存储条、Antigravity 进度条）
- **中性亮白**：`#E6EAF2`（核心数值、普通存储条）
- **次要文字**：`#8A94A6`（标签、表头、单位）
- **未激活刻度槽**：`#202530`
- **高危告警色**：`#E05A4F`（磁盘 ≥ 90%、GPU 温度 ≥ 85°C、配额 ≤ 10%）

### 5.2 排版与组件
- **字体**：等宽字体优先（`'JetBrains Mono', 'Fira Code', 'DejaVu Sans Mono', monospace`），全局启用 `font-variant-numeric: tabular-nums` 避免数值跳动。
- **核心视觉组件**：
  1. **SVG 分段环形表盘**（CPU% / GPU%）：36 段扇形刻度，按百分比点亮，中心显示图标 + 大号数字 + 标签。
  2. **LED 分段进度条**（CPU 1m Avg/Peak、GPU VRAM/Power、Storage、Antigravity）：由等宽小矩形格组成（`gap: 2px`），替代普通平滑进度条，精准还原参考图质感。
  3. **60 秒趋势微折线图**：CPU 卡片底部轻量 SVG `<polyline>`。
- **三行网格布局（建议默认窗口尺寸 `1080 × 680`，最小 `860 × 560`）**：
  - **Row 1（3 列）**：`HOST`（1fr） | `CPU MOD`（1.6fr） | `GPU MOD`（1.4fr）
  - **Row 2（通栏）**：`MEMORY`（顶部紧凑一行） + `STORAGE`（本机分区列表）
  - **Row 3（通栏）**：`ANTIGRAVITY`（重置倒计时 + 各模型池分段条 + 手动刷新按钮与数据源状态）

---

## 6. 分步实施清单（切换 Linux 后按序执行）

- [ ] **Step 1：环境自检与依赖安装**
  - 确认 Linux 发行版、桌面环境（X11/Wayland）、Python 版本、显卡类型（`nvidia-smi` / DRM）、是否已装 `agy`。
  - 安装 GTK/WebKitGTK 系统包，创建 `.venv` 并安装 `psutil` 与 `pywebview`。
- [ ] **Step 2：初始化项目骨架与配置模块**
  - 建立 `station-hud/` 目录、`requirements.txt`、`config.example.json` 和 `backend/config.py`。
- [ ] **Step 3：实现本机硬件采集器**
  - 依次完成 `host.py`、`cpu.py`、`gpu.py`、`memory.py`、`storage.py`。
  - 编写并运行 `tests/test_collectors.py`，确认真实本机数据可正常采集且无未捕获异常。
- [ ] **Step 4：实现 Antigravity Provider**
  - 完成 `antigravity.py`（支持 `command` 与 `file` 两种模式 + 优雅降级）。
  - 编写 `tests/test_antigravity.py` 验证解析和异常降级。
- [ ] **Step 5：实现后台采样服务与 JS 桥接 API**
  - 完成 `backend/service.py`（分级轮询 + 60s 历史缓冲 + `data_age_s` 计算）与 `backend/api.py`。
- [ ] **Step 6：实现工业 HUD 前端界面**
  - 完成 `ui/index.html`、`ui/style.css`、`ui/app.js`，还原分段环形表盘、LED 分段条、微折线图与告警配色。
- [ ] **Step 7：集成 `pywebview` 独立窗口与端到端验证**
  - 完成 `main.py` 启动脚本。
  - 实机启动窗口，验证：
    1. 窗口正常弹出、无渲染花屏、支持缩放；
    2. CPU / GPU / RAM / Storage 数值实时跳动且 `DATA AGE < 1.5s`；
    3. Antigravity 卡片正常展示（或未配置时优雅降级）；
    4. 自身资源占用处于轻量水平（CPU < 2%，内存占用合理）。

---

## 7. 切到 Linux 后的开干方式

切换到 Linux 后，进入本目录并告诉我：**「按 `dashboard-implementation-manual.md` 开始实施」**。
届时我会先自动检测你的 Linux 发行版、显卡和 `agy` 环境，然后严格按第 6 节的 Step 1 → Step 7 一步步把可运行的桌面仪表盘搭起来。
