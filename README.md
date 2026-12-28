# Station HUD

轻量级 Linux 原生暗黑工业风桌面监控仪表盘（Python 3 + GTK3 / WebKit2 4.1 + 原生 HTML/CSS/SVG），专为双屏开发机开机自启设计，一眼掌握本机实时硬件状态、网络与三类 IP，以及 AI API 剩余配额。

## 功能概览

- **独立桌面窗口与双屏记忆**：使用系统原生 GTK3 暗黑标题栏和 `WebKit2 4.1`，单实例防多开；自动记住上次关闭时的所在屏幕、位置和尺寸，外接屏拔出时安全回退至主屏工作区居中。
- **本机硬件实时监控（1s 刷新）**：
  - **HOST**：主机名、OS/内核、开机时长（`UPTIME`）、数据延迟（`DATA AGE`）、SSH 服务状态（兼容 Ubuntu 24.04 `ssh.socket`）。
  - **网络与三类 IP**：自动过滤虚拟/TUN 网卡（如 Clash `Meta`、`docker*`、`tun*`），显示物理网卡 **LAN IP**、**直连公网 IP（PUB）**、**代理出口 IP（EXIT）** 与实时上下行网速（`↓ / ↑`）。
  - **CPU MOD**：型号、核/线程数、36 段环形仪表盘、封装温度（`coretemp` / `k10temp`）、1 分钟均值与峰值 LED 分段条、进程数、60 秒趋势微折线。
  - **GPU MOD**：NVIDIA `nvidia-smi`（容错 `[N/A]` 功耗上限）及 Linux DRM sysfs 降级；独立后台线程采集，不阻塞 CPU/内存刷新。
  - **MEMORY & STORAGE**：RAM/Swap LED 分段条；真实挂载分区（自动排除 `efivarfs`、`/boot/efi`、`/snap/*` 等伪挂载），支持 80% 琥珀 / 90% 红灯告警。
- **插件化 API 配额监控**：
  - 内置 **Antigravity** Provider（对接 `agy usage --json`，自动补齐 `~/.local/bin` 兼容 GNOME 自启精简 `PATH`），同时展示各模型组 **5H** 与 **7D** 剩余百分比与动态重置倒计时，支持手动立即刷新。
  - 预留统一 `QuotaProvider` 接口及 `file` / `command` 通用 Provider，后续接入其他 API 无需改动轮询或前端框架。

## 环境要求（Ubuntu 24.04）

- Python 3.10+（仅需一个第三方 Python 依赖：`psutil`）
- 系统包：`python3-gi`、`gir1.2-gtk-3.0`、`gir1.2-webkit2-4.1`（Ubuntu 24.04 桌面版通常已预装）
- 可选：`nvidia-smi`（NVIDIA 显卡）、`agy`（Antigravity CLI）

```bash
# 如缺少系统 GTK / WebKit2 依赖，先安装：
sudo apt update
sudo apt install -y python3-gi python3-gi-cairo gir1.2-gtk-3.0 gir1.2-webkit2-4.1 python3-pip
```

## 快速开始

```bash
# 1. 创建复用系统 GTK/WebKit2 的虚拟环境并安装 psutil
python3 -m venv --without-pip --system-site-packages .venv
pip3 --python .venv/bin/python install -r requirements.txt

# 2. 启动仪表盘
.venv/bin/python main.py
```

常用启动参数：
- `--reset-window`：忽略已保存窗口位置，重置回主屏居中
- `--disable-compositing`：设置 `WEBKIT_DISABLE_COMPOSITING_MODE=1`（若遇 WebKitGTK 花屏/闪烁）
- `--devtools`：启用 WebKit Inspector 与右键菜单便于调试
- `--config /path/to/config.json`：指定自定义配置文件

## 开机自启（GNOME / XDG Autostart）

```bash
# 安装 ~/.config/autostart/station-hud.desktop（默认延迟 3 秒等待网络就绪）
.venv/bin/python scripts/install_autostart.py

# 卸载开机自启
.venv/bin/python scripts/install_autostart.py --uninstall
```

## 配置与扩展其他 API 配额

复制 [config.example.json](config.example.json) 到 `~/.config/station-hud/config.json` 按需覆盖：

- **轮询周期**：`intervals`（`fast_s` / `medium_s` / `quota_s` / `net_ip_s`）
- **公网/代理 IP 端点**：`network.direct_ip_urls`、`network.proxy_ip_urls`，以及可选 HTTP/HTTPS `network.proxy_url`
- **新增 API 配额源**：在 `quota.providers` 中追加：
  - `type: "file"`：读取任意脚本写入的本地 JSON（`{ "groups": [{ "name": "...", "buckets": [{ "window": "5h", "label": "5H", "percent": 80, "reset_at": null }] }] }`）
  - `type: "command"`：执行输出同格式 JSON 的外部命令
  - 或在 [backend/collectors/quota/](backend/collectors/quota/) 中继承 `QuotaProvider` 并在 `registry.py` 注册。

## 运行测试

```bash
.venv/bin/python -m unittest discover -s tests -v
```

## 文档导航

- 最终设计文档：[docs/superpowers/specs/2026-12-28-station-hud-design.md](docs/superpowers/specs/2026-12-28-station-hud-design.md)
- 实施计划：[docs/superpowers/plans/2026-12-28-station-hud.md](docs/superpowers/plans/2026-12-28-station-hud.md)
- 初始参考手册（已归档）：[docs/archive/dashboard-implementation-manual.md](docs/archive/dashboard-implementation-manual.md)
