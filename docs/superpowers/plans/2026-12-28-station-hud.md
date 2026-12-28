# Station HUD Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a Linux-native dark industrial HUD desktop dashboard that auto-starts on Ubuntu GNOME login, remembers dual-monitor window placement, and displays real-time hardware telemetry, LAN/Direct/Proxy IPs, network speed, and pluggable API quotas (starting with `agy usage --json`).

**Architecture:** Single-process Python 3.12 application using preinstalled PyGObject (`Gtk 3.0`, `Gdk 3.0`, `WebKit2 4.1`) for the native dark-titlebar window and single-instance lifecycle, backed by tiered daemon polling threads (`1s` fast hardware/net, `10s` storage/host, `60s` API quotas, `300s` public/proxy IPs) behind a `threading.RLock` snapshot store. An in-process `127.0.0.1:0` stdlib `ThreadingHTTPServer` serves the zero-build native HTML/CSS/SVG HUD and exposes `GET /api/snapshot` + `POST /api/refresh`.

**Tech Stack:** Python 3.12, PyGObject (`Gtk 3.0`, `Gdk 3.0`, `WebKit2 4.1`), `psutil` (sole third-party Python dependency), `nvidia-smi` / Linux sysfs, `agy usage --json`, stdlib `http.server` + `urllib.request` + `unittest`, native HTML5/CSS3/SVG/ES6, XDG Autostart `.desktop`.

**Spec:** [2026-12-28-station-hud-design.md](file:///home/django/dashboard/docs/superpowers/specs/2026-12-28-station-hud-design.md)

## Global Constraints

- **Linux-only (Ubuntu 24.04 GNOME/X11):** No Windows/macOS compatibility branches; use native `Gtk 3.0` + `Gdk 3.0` + `WebKit2 4.1` via `--system-site-packages` venv.
- **Single third-party Python dependency:** Only `psutil` may be installed into `.venv`; use Python stdlib for HTTP server, IP requests (`urllib.request`), JSON, threading, and tests (`unittest`).
- **Native dark titlebar only:** No `--frameless` mode, no custom HTML titlebar, and no JS-to-GTK window control IPC.
- **No undocumented private probes:** Read only public CLI (`agy usage --json`), `/proc`, `/sys`, `nvidia-smi`, `systemctl`, and configurable public HTTPS IP-echo endpoints; never probe private local Clash/Antigravity ports.
- **Non-blocking resilience:** Every collector catches all exceptions internally and degrades cleanly (`null` / `offline` / `error`); fast `1s` hardware snapshots must never block on `agy` or external IP HTTP calls.
- **Virtual environment creation without `python3.12-venv`:** Host lacks `ensurepip` (`python3.12-venv` not installed), so create `.venv` via `python3 -m venv --without-pip --system-site-packages .venv` and install `psutil` via `pip3 install --python .venv/bin/python psutil`.
- **Steady-state performance:** Target resident CPU mean `< 2%` and `DATA AGE < 1.5s`.

## Review Focus

- **Minimal `PATH` under GNOME autostart:** `~/.config/autostart/` launches often omit `~/.local/bin`, breaking `agy` discovery; `AntigravityProvider` must search `~/.local/bin` explicitly (pinned in Task 4).
- **Corrupted user JSON files:** Hand-edited or half-written `config.json` or `window-state.json` must fall back to defaults instead of crashing at login (pinned in Task 1).
- **Slow or hanging external collectors & refresh button spam:** Hanging `agy` or IP lookups must not stall `1s` hardware updates, and rapid `POST /api/refresh` bursts must coalesce within a 3s debounce window (pinned in Task 5).
- **External monitor unplugged or oversized saved window:** Saved coordinates on `DP-1` (`+2560+0`) must fall back to primary monitor center when only `DP-4` is connected, and saved sizes exceeding monitor bounds must clamp cleanly (pinned in Task 1).
- **Interface counter reset & GPU `[N/A]` fields:** Wi-Fi reconnect counter drops must clamp speed to `0.0` (never negative), and RTX 4050 `power.limit = [N/A]` must parse to `None` without failing GPU collection (pinned in Tasks 2 & 3).

---

## File Structure

- `pyproject.toml`, `requirements.txt`, `config.example.json`, `.gitignore`: Project metadata, sole `psutil` dep, default config template.
- `backend/config.py`: Loads `~/.config/station-hud/config.json`, deep-merges defaults, tolerates missing/corrupt files.
- `backend/state.py`: Persists `window-state.json` and implements pure dual-monitor geometry validation/clamping/fallback (`resolve_window_geometry`).
- `backend/collectors/host.py`: Hostname, `/etc/os-release` pretty name, kernel, uptime, read-only SSH status.
- `backend/collectors/cpu.py`: CPU model, core/thread counts, percent, 60s ring buffer (`avg_1m`, `peak_1m`, `history_60s`), process count, `coretemp`/`hwmon` package temperature.
- `backend/collectors/gpu.py`: `nvidia-smi` collector (with `[N/A]` tolerance) + Linux DRM sysfs fallback.
- `backend/collectors/memory.py`: RAM & Swap stats via `psutil`.
- `backend/collectors/storage.py`: Partition filtering (including `efivarfs`, `/boot/efi`, `/snap/*`, device dedup).
- `backend/collectors/network.py`: Physical NIC filtering (excluding `Meta`, `tun*`, etc.), LAN IP, monotonic `rx_bps`/`tx_bps`, direct public IP + proxy exit IP via stdlib `urllib.request`.
- `backend/collectors/quota/base.py`: `QuotaProvider` ABC and normalized provider/group/bucket helpers.
- `backend/collectors/quota/antigravity.py`: `agy usage --json` provider with `~/.local/bin` PATH resolution and `5h` + `weekly` bucket mapping.
- `backend/collectors/quota/generic.py`: Built-in `FileQuotaProvider` and `CommandQuotaProvider` extension hooks.
- `backend/collectors/quota/registry.py`: Config-driven provider loader and custom provider registration.
- `backend/service.py`: Multi-rate daemon scheduler, `RLock` snapshot store, dynamic `data_age_s`, 3s debounced `trigger_refresh()`.
- `backend/server.py`: In-process `127.0.0.1:0` `ThreadingHTTPServer` serving `ui/`, `GET /api/snapshot`, `POST /api/refresh`.
- `ui/index.html`, `ui/style.css`, `ui/app.js`: Dark industrial 3-row HUD, 36-segment SVG ring gauges, LED segmented bars, 60s sparkline, dynamic multi-provider quota panel with live client countdowns.
- `backend/window.py`: `Gtk.Application` single-instance window, dark titlebar, `WebKit2.WebView`, `Gdk.Display` geometry save/restore.
- `main.py`: CLI entrypoint (`--disable-compositing`, `--reset-window`, `--devtools`, `--config`) wiring service + HTTP server + GTK window.
- `scripts/install_autostart.py`: Installs/uninstalls `~/.config/autostart/station-hud.desktop` with `X-GNOME-Autostart-Delay=3`.
- `tests/`: `unittest` suites covering config/state/geometry, hardware collectors, network/IP, quota plugins, service/HTTP server, and autostart script.

---

### Task 1: Environment Setup, Config Loader, and Dual-Monitor Window State

**Files:**
- Create: `.gitignore`
- Create: `pyproject.toml`
- Create: `requirements.txt`
- Create: `config.example.json`
- Create: `backend/__init__.py`
- Create: `backend/config.py`
- Create: `backend/state.py`
- Create: `tests/__init__.py`
- Create: `tests/test_config_state.py`

**Interfaces:**
- Consumes: Python 3.12 stdlib (`json`, `pathlib`, `copy`, `dataclasses`).
- Produces:
  - `backend.config.DEFAULT_CONFIG: dict`
  - `backend.config.DEFAULT_CONFIG_PATH: Path` (`~/.config/station-hud/config.json`)
  - `backend.config.load_config(path: Path | None = None) -> dict`
  - `backend.state.DEFAULT_STATE_PATH: Path` (`~/.config/station-hud/window-state.json`)
  - `backend.state.MonitorRect(x: int, y: int, width: int, height: int, is_primary: bool = False)`
  - `backend.state.WindowGeometry(x: int, y: int, width: int, height: int)`
  - `backend.state.load_window_state(path: Path | None = None) -> WindowGeometry | None`
  - `backend.state.save_window_state(geom: WindowGeometry, path: Path | None = None) -> None`
  - `backend.state.resolve_window_geometry(saved: WindowGeometry | None, monitors: list[MonitorRect], default_width: int = 1120, default_height: int = 700, min_width: int = 900, min_height: int = 580) -> WindowGeometry`

- [ ] **Step 1: Initialize git repo, `.venv`, and project scaffolding**

Run:
```bash
git init -b main
python3 -m venv --without-pip --system-site-packages .venv
pip3 install --python .venv/bin/python psutil
.venv/bin/python -c "import gi, psutil; gi.require_version('Gtk', '3.0'); gi.require_version('WebKit2', '4.1'); from gi.repository import Gtk, WebKit2, Gdk; print('ENV OK', psutil.__version__)"
```
Expected: `ENV OK <version>` with exit code 0.

Create `.gitignore` (ignoring `.venv/`, `__pycache__/`, `*.pyc`, `.pytest_cache/`), `requirements.txt` (`psutil>=5.9`), `pyproject.toml` (project `station-hud`, `requires-python = ">=3.10"`, dependency `psutil`), `config.example.json` (matching `DEFAULT_CONFIG`), `backend/__init__.py`, and `tests/__init__.py`.

- [ ] **Step 2: Write the failing tests in `tests/test_config_state.py`**

```python
import json
import tempfile
import unittest
from pathlib import Path

from backend.config import DEFAULT_CONFIG, load_config
from backend.state import (
    MonitorRect,
    WindowGeometry,
    load_window_state,
    resolve_window_geometry,
    save_window_state,
)


class TestConfigAndState(unittest.TestCase):
    def test_load_config_defaults_and_override(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = Path(tmp) / "config.json"
            cfg_path.write_text(json.dumps({"intervals": {"fast_s": 2.0}}), encoding="utf-8")
            cfg = load_config(cfg_path)
            self.assertEqual(cfg["intervals"]["fast_s"], 2.0)
            self.assertEqual(cfg["intervals"]["quota_s"], DEFAULT_CONFIG["intervals"]["quota_s"])
            self.assertEqual(cfg["window"]["default_width"], 1120)

    def test_load_config_handles_corrupt_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = Path(tmp) / "config.json"
            cfg_path.write_text("{broken json", encoding="utf-8")
            cfg = load_config(cfg_path)
            self.assertEqual(cfg["intervals"]["fast_s"], DEFAULT_CONFIG["intervals"]["fast_s"])

    def test_window_state_roundtrip_and_corrupt_fallback(self):
        with tempfile.TemporaryDirectory() as tmp:
            state_path = Path(tmp) / "window-state.json"
            geom = WindowGeometry(x=2700, y=120, width=1160, height=720)
            save_window_state(geom, state_path)
            self.assertEqual(load_window_state(state_path), geom)
            state_path.write_text("not-json", encoding="utf-8")
            self.assertIsNone(load_window_state(state_path))

    def test_resolve_window_geometry_restores_external_monitor(self):
        monitors = [
            MonitorRect(0, 0, 2560, 1600, is_primary=True),
            MonitorRect(2560, 0, 2560, 1440, is_primary=False),
        ]
        saved = WindowGeometry(x=2700, y=100, width=1120, height=700)
        resolved = resolve_window_geometry(saved, monitors)
        self.assertEqual(resolved, saved)

    def test_resolve_window_geometry_falls_back_when_monitor_unplugged(self):
        monitors = [MonitorRect(0, 0, 2560, 1600, is_primary=True)]
        saved = WindowGeometry(x=2700, y=100, width=1120, height=700)
        resolved = resolve_window_geometry(saved, monitors)
        self.assertEqual(resolved, WindowGeometry(x=720, y=450, width=1120, height=700))

    def test_resolve_window_geometry_clamps_oversized_window(self):
        monitors = [MonitorRect(0, 0, 1280, 720, is_primary=True)]
        saved = WindowGeometry(x=10, y=10, width=2000, height=1200)
        resolved = resolve_window_geometry(saved, monitors)
        self.assertLessEqual(resolved.width, 1280)
        self.assertLessEqual(resolved.height, 720)
        self.assertGreaterEqual(resolved.x, 0)
        self.assertGreaterEqual(resolved.y, 0)
```

- [ ] **Step 3: Run tests to verify they fail**

Run: `.venv/bin/python -m unittest tests/test_config_state.py -v`
Expected: FAIL with `ModuleNotFoundError: No module named 'backend.config'`.

- [ ] **Step 4: Implement `backend/config.py` and `backend/state.py`**

- In `backend/config.py`: define `DEFAULT_CONFIG` with keys `intervals` (`fast_s: 1.0`, `medium_s: 10.0`, `quota_s: 60.0`, `net_ip_s: 300.0`), `window` (`default_width: 1120`, `default_height: 700`, `min_width: 900`, `min_height: 580`), `network` (`exclude_interfaces`: `["lo", "Meta", "tun*", "tap*", "utun*", "docker*", "br-*", "veth*", "virbr*", "wg*", "tailscale*", "zt*"]`, `direct_ip_urls`: `["https://ip.3322.net", "https://myip.ipip.net/s"]`, `proxy_ip_urls`: `["https://api.ipify.org", "https://api.ip.sb/ip"]`, `ip_timeout_s: 3.0`, `proxy_url: None`), `storage` (`extra_exclude_mounts: []`, `extra_exclude_fstypes: []`), `gpu` (`power_ref_limit_w: None`), `quota` (`providers: [{"type": "antigravity", "id": "antigravity", "name": "ANTIGRAVITY", "binary": "agy", "timeout_s": 10.0}]`). Implement recursive dict deep-merge in `load_config(path: Path | None = None) -> dict` with safe fallback to a deep copy of `DEFAULT_CONFIG` on missing/invalid JSON or non-dict root.
- In `backend/state.py`: define `MonitorRect` and `WindowGeometry` dataclasses, `load_window_state`, atomic `save_window_state` (create parent dirs, write temp then replace), and `resolve_window_geometry`:
  - Pick primary monitor (or `monitors[0]`, or fallback `MonitorRect(0, 0, default_width, default_height, True)` if `monitors` empty).
  - If `saved` is valid and its center `(saved.x + saved.width // 2, saved.y + saved.height // 2)` falls inside a connected monitor `m`, clamp `width` to `[min(min_width, m.width), m.width]` and `height` to `[min(min_height, m.height), m.height]`, then clamp `x` to `[m.x, m.x + m.width - width]` and `y` to `[m.y, m.y + m.height - height]`.
  - Otherwise center default size (clamped to primary monitor bounds) on the primary monitor.

- [ ] **Step 5: Run tests to verify they pass**

Run: `.venv/bin/python -m unittest tests/test_config_state.py -v`
Expected: All 6 tests PASS.

- [ ] **Step 6: Commit**

```bash
git add .gitignore pyproject.toml requirements.txt config.example.json backend/__init__.py backend/config.py backend/state.py tests/__init__.py tests/test_config_state.py docs/
git commit -m "feat: scaffold project, config loader, and dual-monitor window state"
```

---

### Task 2: Local Hardware Collectors (`host`, `cpu`, `gpu`, `memory`, `storage`)

**Files:**
- Create: `backend/collectors/__init__.py`
- Create: `backend/collectors/host.py`
- Create: `backend/collectors/cpu.py`
- Create: `backend/collectors/gpu.py`
- Create: `backend/collectors/memory.py`
- Create: `backend/collectors/storage.py`
- Create: `tests/test_collectors.py`

**Interfaces:**
- Consumes: `psutil`, stdlib (`platform`, `socket`, `subprocess`, `collections.deque`, `glob`, `os`, `pathlib`, `time`).
- Produces:
  - `backend.collectors.host.collect_host_static() -> dict` returning `{"name": str, "os": str, "kernel": str, "ssh_active": bool}`
  - `backend.collectors.host.collect_uptime_s() -> int`
  - `backend.collectors.cpu.CpuCollector`: `.collect() -> dict` returning `{"model": str, "cores": int, "threads": int, "percent": float, "temp_c": float | None, "avg_1m": float, "peak_1m": float, "processes": int, "history_60s": list[float]}`
  - `backend.collectors.gpu.collect_gpu() -> dict` returning `{"available": bool, "model": str | None, "percent": float | None, "vram_used_mb": float | None, "vram_total_mb": float | None, "power_w": float | None, "power_limit_w": float | None, "temp_c": float | None}`
  - `backend.collectors.memory.collect_memory() -> dict` returning `{"percent": float, "used_gib": float, "total_gib": float, "swap_percent": float, "swap_used_gib": float, "swap_total_gib": float}`
  - `backend.collectors.storage.collect_storage(extra_exclude_fstypes: list[str] | None = None, extra_exclude_mounts: list[str] | None = None) -> list[dict]` where each item is `{"mount": str, "label": str, "percent": float, "free_gib": float, "total_gib": float}`

- [ ] **Step 1: Write the failing tests in `tests/test_collectors.py`**

```python
import subprocess
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from backend.collectors.cpu import CpuCollector, read_cpu_temp_c
from backend.collectors.gpu import collect_gpu, parse_nvidia_smi_line
from backend.collectors.host import collect_host_static, collect_uptime_s
from backend.collectors.memory import collect_memory
from backend.collectors.storage import collect_storage


class TestHardwareCollectors(unittest.TestCase):
    def test_gpu_handles_na_power_limit(self):
        parsed = parse_nvidia_smi_line(
            "NVIDIA GeForce RTX 4050 Laptop GPU, 12, 466, 6141, 3.03, [N/A], 41"
        )
        self.assertTrue(parsed["available"])
        self.assertEqual(parsed["model"], "RTX 4050 Laptop GPU")
        self.assertEqual(parsed["percent"], 12.0)
        self.assertEqual(parsed["vram_used_mb"], 466.0)
        self.assertEqual(parsed["vram_total_mb"], 6141.0)
        self.assertEqual(parsed["power_w"], 3.03)
        self.assertIsNone(parsed["power_limit_w"])
        self.assertEqual(parsed["temp_c"], 41.0)

    def test_gpu_degrades_cleanly_when_nvidia_smi_missing_and_no_drm(self):
        with patch("backend.collectors.gpu.shutil.which", return_value=None), \
             patch("backend.collectors.gpu._collect_drm_gpu", return_value=None):
            res = collect_gpu()
            self.assertFalse(res["available"])
            self.assertIsNone(res["model"])

    def test_cpu_temp_prefers_coretemp_package_and_handles_missing(self):
        fake_temps = {
            "nvme": [SimpleNamespace(label="Composite", current=39.0)],
            "coretemp": [
                SimpleNamespace(label="Core 0", current=48.0),
                SimpleNamespace(label="Package id 0", current=56.0),
            ],
        }
        with patch("backend.collectors.cpu.psutil.sensors_temperatures", return_value=fake_temps):
            self.assertEqual(read_cpu_temp_c(), 56.0)
        with patch("backend.collectors.cpu.psutil.sensors_temperatures", return_value={}), \
             patch("backend.collectors.cpu._read_sysfs_cpu_temp_c", return_value=None):
            self.assertIsNone(read_cpu_temp_c())

    def test_cpu_collector_ring_buffer_avg_and_peak(self):
        collector = CpuCollector(window_size=3)
        samples = iter([10.0, 20.0, 30.0, 40.0])
        with patch("backend.collectors.cpu.psutil.cpu_percent", side_effect=lambda interval=None: next(samples)), \
             patch("backend.collectors.cpu.read_cpu_temp_c", return_value=55.0), \
             patch("backend.collectors.cpu.psutil.pids", return_value=[1, 2, 3]):
            for _ in range(4):
                snap = collector.collect()
        self.assertEqual(snap["history_60s"], [20.0, 30.0, 40.0])
        self.assertEqual(snap["avg_1m"], 30.0)
        self.assertEqual(snap["peak_1m"], 40.0)
        self.assertEqual(snap["temp_c"], 55.0)
        self.assertEqual(snap["processes"], 3)

    def test_storage_filters_efivarfs_boot_efi_and_dedups_devices(self):
        parts = [
            SimpleNamespace(device="/dev/nvme1n1p3", mountpoint="/", fstype="ext4"),
            SimpleNamespace(device="/dev/nvme1n1p3", mountpoint="/var/snap/dup", fstype="ext4"),
            SimpleNamespace(device="efivarfs", mountpoint="/sys/firmware/efi/efivars", fstype="efivarfs"),
            SimpleNamespace(device="/dev/nvme1n1p4", mountpoint="/boot/efi", fstype="vfat"),
            SimpleNamespace(device="/dev/nvme1n1p2", mountpoint="/media/django/新加卷", fstype="ntfs3"),
        ]
        usage = SimpleNamespace(percent=31.0, free=130 * (1024**3), total=195 * (1024**3))
        with patch("backend.collectors.storage.psutil.disk_partitions", return_value=parts), \
             patch("backend.collectors.storage.psutil.disk_usage", return_value=usage):
            disks = collect_storage()
        self.assertEqual([d["mount"] for d in disks], ["/", "/media/django/新加卷"])
        self.assertEqual([d["label"] for d in disks], ["ROOT", "新加卷"])

    def test_live_host_memory_storage_smoke(self):
        host = collect_host_static()
        self.assertTrue(host["name"])
        self.assertGreaterEqual(collect_uptime_s(), 0)
        mem = collect_memory()
        self.assertGreater(mem["total_gib"], 0)
        mounts = [d["mount"] for d in collect_storage()]
        self.assertIn("/", mounts)
        self.assertNotIn("/sys/firmware/efi/efivars", mounts)
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `.venv/bin/python -m unittest tests/test_collectors.py -v`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement `backend/collectors/{__init__,host,cpu,gpu,memory,storage}.py`**

- `host.py`: `collect_host_static()` reads `socket.gethostname()`, parses `PRETTY_NAME` from `/etc/os-release` (fallback `platform.platform()`), kernel `platform.release().split("-")[0]`, and `ssh_active` via read-only `systemctl is-active ssh` / `sshd` (1s timeout, fallback checking `sshd` in `psutil.process_iter(["name"])`, never raising). `collect_uptime_s()` uses `max(0, int(time.time() - psutil.boot_time()))`.
- `cpu.py`: `CpuCollector(window_size: int = 60)` primes `psutil.cpu_percent(interval=None)` once in `__init__`, parses `/proc/cpuinfo` `model name` (stripping verbose `13th Gen Intel(R) Core(TM) ` / `(R)` / `(TM)` noise cleanly for HUD display while keeping model readable), reads physical `cores` and logical `threads`, keeps `deque(maxlen=window_size)` of rounded 1-decimal samples, computes `avg_1m` and `peak_1m`. `read_cpu_temp_c()` checks `psutil.sensors_temperatures()` for `coretemp` (`Package id 0` first, then max entry), then `k10temp` (`Tctl`/`Tdie`), then `/sys/class/hwmon` sysfs fallback (`_read_sysfs_cpu_temp_c`).
- `gpu.py`: `parse_nvidia_smi_line(line: str) -> dict` strips `NVIDIA GeForce ` prefix for concise HUD display and converts `[N/A]` / `[Not Supported]` / empty tokens to `None`. `collect_gpu()` runs `nvidia-smi --query-gpu=name,utilization.gpu,memory.used,memory.total,power.draw,power.limit,temperature.gpu --format=csv,noheader,nounits` (2s timeout), falling back to `_collect_drm_gpu()` (`/sys/class/drm/card*/device/gpu_busy_percent` + hwmon temp) and finally `{"available": False, ...}`.
- `memory.py`: `collect_memory()` reads `psutil.virtual_memory()` and `psutil.swap_memory()`, converting bytes to GiB rounded to 1 decimal.
- `storage.py`: `EXCLUDED_FSTYPES` includes all 20 virtual/system types from Spec §5.5 (including `efivarfs`), `EXCLUDED_MOUNT_PREFIXES = ("/snap/", "/run/", "/sys/", "/proc/", "/dev/")`, `EXCLUDED_EXACT_MOUNTS = {"/boot/efi"}`; deduplicates by `device` keeping shortest `mountpoint`; labels `/` as `"ROOT"`, others as `Path(mount).name or mount`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `.venv/bin/python -m unittest tests/test_collectors.py -v`
Expected: All 6 tests PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/collectors/__init__.py backend/collectors/host.py backend/collectors/cpu.py backend/collectors/gpu.py backend/collectors/memory.py backend/collectors/storage.py tests/test_collectors.py
git commit -m "feat: add Linux hardware collectors with efivarfs and N/A GPU handling"
```

---

### Task 3: Physical Network Speed & Triple-IP Collector (`network.py`)

**Files:**
- Create: `backend/collectors/network.py`
- Create: `tests/test_network.py`

**Interfaces:**
- Consumes: `psutil`, stdlib (`fnmatch`, `ipaddress`, `logging`, `socket`, `time`, `urllib.request`, `urllib.parse`, `re`).
- Produces:
  - `backend.collectors.network.is_excluded_interface(name: str, patterns: list[str]) -> bool`
  - `backend.collectors.network.extract_ip_from_text(text: str) -> str | None`
  - `backend.collectors.network.NetworkSpeedCollector(exclude_patterns: list[str])`:
    - `.collect_speed() -> dict` returning `{"interface": str | None, "rx_bps": float, "tx_bps": float}`
    - `.collect_lan_ip() -> tuple[str | None, str | None]` returning `(interface_name, lan_ip)`
  - `backend.collectors.network.collect_public_ips(direct_urls: list[str], proxy_urls: list[str], timeout_s: float = 3.0, proxy_url: str | None = None) -> dict` returning `{"direct_ip": str | None, "proxy_ip": str | None, "ip_updated_at": float}`

- [ ] **Step 1: Write the failing tests in `tests/test_network.py`**

```python
import socket
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from backend.config import DEFAULT_CONFIG
from backend.collectors.network import (
    NetworkSpeedCollector,
    collect_public_ips,
    extract_ip_from_text,
    is_excluded_interface,
)


class TestNetworkCollector(unittest.TestCase):
    def test_excludes_clash_meta_and_virtual_nics(self):
        patterns = DEFAULT_CONFIG["network"]["exclude_interfaces"]
        self.assertTrue(is_excluded_interface("Meta", patterns))
        self.assertTrue(is_excluded_interface("lo", patterns))
        self.assertTrue(is_excluded_interface("tun0", patterns))
        self.assertTrue(is_excluded_interface("docker0", patterns))
        self.assertFalse(is_excluded_interface("wlp0s20f3", patterns))
        self.assertFalse(is_excluded_interface("enp8s0", patterns))

    def test_lan_ip_picks_physical_nic_over_clash_meta(self):
        stats = {
            "lo": SimpleNamespace(isup=True),
            "Meta": SimpleNamespace(isup=True),
            "wlp0s20f3": SimpleNamespace(isup=True),
        }
        addrs = {
            "Meta": [SimpleNamespace(family=socket.AF_INET, address="198.18.0.1")],
            "wlp0s20f3": [SimpleNamespace(family=socket.AF_INET, address="192.168.1.19")],
        }
        collector = NetworkSpeedCollector(DEFAULT_CONFIG["network"]["exclude_interfaces"])
        with patch("backend.collectors.network.psutil.net_if_stats", return_value=stats), \
             patch("backend.collectors.network.psutil.net_if_addrs", return_value=addrs):
            iface, ip = collector.collect_lan_ip()
        self.assertEqual(iface, "wlp0s20f3")
        self.assertEqual(ip, "192.168.1.19")

    def test_network_speed_clamps_counter_reset_to_zero(self):
        stats = {
            "Meta": SimpleNamespace(isup=True),
            "wlp0s20f3": SimpleNamespace(isup=True),
        }
        counters_seq = iter([
            {
                "Meta": SimpleNamespace(bytes_recv=9000, bytes_sent=9000),
                "wlp0s20f3": SimpleNamespace(bytes_recv=1000, bytes_sent=500),
            },
            {
                "Meta": SimpleNamespace(bytes_recv=19000, bytes_sent=19000),
                "wlp0s20f3": SimpleNamespace(bytes_recv=3000, bytes_sent=1500),
            },
            {
                "Meta": SimpleNamespace(bytes_recv=20000, bytes_sent=20000),
                "wlp0s20f3": SimpleNamespace(bytes_recv=100, bytes_sent=50),
            },
        ])
        times = iter([100.0, 102.0, 104.0])
        collector = NetworkSpeedCollector(DEFAULT_CONFIG["network"]["exclude_interfaces"])
        with patch("backend.collectors.network.psutil.net_if_stats", return_value=stats), \
             patch("backend.collectors.network.psutil.net_io_counters", side_effect=lambda pernic=True: next(counters_seq)), \
             patch("backend.collectors.network.time.monotonic", side_effect=lambda: next(times)):
            first = collector.collect_speed()
            second = collector.collect_speed()
            third = collector.collect_speed()
        self.assertEqual((first["rx_bps"], first["tx_bps"]), (0.0, 0.0))
        self.assertEqual((second["rx_bps"], second["tx_bps"]), (1000.0, 500.0))
        self.assertEqual((third["rx_bps"], third["tx_bps"]), (0.0, 0.0))

    def test_extract_ip_from_text_handles_plain_and_annotated_body(self):
        self.assertEqual(extract_ip_from_text(" 203.0.113.10 \n"), "203.0.113.10")
        self.assertEqual(extract_ip_from_text("当前 IP：198.51.100.25 来自于：..."), "198.51.100.25")
        self.assertIsNone(extract_ip_from_text("error page"))

    def test_collect_public_ips_fallback_and_unsupported_socks_degrades(self):
        def fake_fetch(url, timeout_s, opener):
            if "fail" in url:
                raise OSError("timeout")
            if "direct" in url:
                return "203.0.113.10"
            return "198.51.100.25"

        with patch("backend.collectors.network._fetch_url_text", side_effect=fake_fetch):
            res = collect_public_ips(
                direct_urls=["https://fail.example", "https://direct.example"],
                proxy_urls=["https://proxy.example"],
                timeout_s=2.0,
                proxy_url="socks5://127.0.0.1:7897",
            )
        self.assertEqual(res["direct_ip"], "203.0.113.10")
        self.assertEqual(res["proxy_ip"], "198.51.100.25")
        self.assertIsInstance(res["ip_updated_at"], float)
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `.venv/bin/python -m unittest tests/test_network.py -v`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement `backend/collectors/network.py`**

- `is_excluded_interface(name, patterns)`: matches using `fnmatch.fnmatchcase`.
- `NetworkSpeedCollector`: sums `bytes_recv`/`bytes_sent` across `isup` physical interfaces not matching `exclude_patterns`, computes delta over `time.monotonic()`, returns `0.0` on first call or if `dt <= 0` or delta `< 0`. `collect_lan_ip()` selects first `isup` non-excluded interface with an `AF_INET` address not starting with `169.254.`.
- `extract_ip_from_text(text)`: validates stripped string with `ipaddress.ip_address` first; otherwise regex-searches IPv4 token and validates via `ipaddress.ip_address`.
- `collect_public_ips(...)`: if `proxy_url` is set and starts with `http://` or `https://`, builds `direct_opener = build_opener(ProxyHandler({}))` and `proxy_opener = build_opener(ProxyHandler({"http": proxy_url, "https": proxy_url}))`; if `proxy_url` has an unsupported scheme (e.g. `socks5://`), logs a warning and uses default opener (`build_opener()`) for both; iterates each URL list until `extract_ip_from_text(_fetch_url_text(...))` succeeds, returning `None` if all fail.

- [ ] **Step 4: Run tests to verify they pass**

Run: `.venv/bin/python -m unittest tests/test_network.py -v`
Expected: All 5 tests PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/collectors/network.py tests/test_network.py
git commit -m "feat: add physical NIC speed and triple-IP collector"
```

---

### Task 4: Pluggable API Quota Framework & Antigravity Provider

**Files:**
- Create: `backend/collectors/quota/__init__.py`
- Create: `backend/collectors/quota/base.py`
- Create: `backend/collectors/quota/antigravity.py`
- Create: `backend/collectors/quota/generic.py`
- Create: `backend/collectors/quota/registry.py`
- Create: `tests/test_quota.py`

**Interfaces:**
- Consumes: stdlib (`abc`, `json`, `os`, `pathlib`, `shutil`, `subprocess`, `time`).
- Produces:
  - `backend.collectors.quota.base.QuotaProvider` (ABC with `provider_id: str`, `display_name: str`, abstract `collect() -> dict`)
  - `backend.collectors.quota.antigravity.AntigravityProvider(provider_id="antigravity", display_name="ANTIGRAVITY", binary="agy", timeout_s=10.0)`
  - `backend.collectors.quota.antigravity.resolve_binary(binary: str, env_path: str | None = None, home: Path | None = None) -> str | None`
  - `backend.collectors.quota.generic.FileQuotaProvider(provider_id: str, display_name: str, file_path: str)`
  - `backend.collectors.quota.generic.CommandQuotaProvider(provider_id: str, display_name: str, command: list[str], timeout_s: float = 10.0)`
  - `backend.collectors.quota.registry.QuotaRegistry`:
    - `QuotaRegistry.from_config(provider_configs: list[dict]) -> QuotaRegistry`
    - `.register(provider: QuotaProvider) -> None`
    - `.collect_all() -> list[dict]`

- [ ] **Step 1: Write the failing tests in `tests/test_quota.py`**

```python
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from backend.collectors.quota.antigravity import AntigravityProvider, resolve_binary
from backend.collectors.quota.base import QuotaProvider
from backend.collectors.quota.generic import FileQuotaProvider
from backend.collectors.quota.registry import QuotaRegistry


SAMPLE_AGY_JSON = {
    "status": "SUCCESS",
    "command": {
        "name": "usage",
        "data": {
            "groups": [
                {
                    "name": "Gemini Models",
                    "buckets": [
                        {
                            "id": "gemini-weekly",
                            "window": "weekly",
                            "remaining_fraction": 0.9954,
                            "reset_time": "2026-12-28T13:22:30Z",
                        },
                        {
                            "id": "gemini-5h",
                            "window": "5h",
                            "remaining_fraction": 0.9817,
                            "reset_time": "2026-12-28T17:33:56Z",
                        },
                    ],
                },
                {
                    "name": "Claude and GPT models",
                    "buckets": [
                        {"id": "3p-weekly", "window": "weekly", "remaining_fraction": 1},
                        {"id": "3p-5h", "window": "5h", "remaining_fraction": 1},
                    ],
                },
            ]
        },
    },
}


class DummyProvider(QuotaProvider):
    provider_id = "custom_api"
    display_name = "CUSTOM API"

    def collect(self) -> dict:
        return {
            "id": self.provider_id,
            "name": self.display_name,
            "source": "custom",
            "status": "ok",
            "error": None,
            "updated_at": 1000.0,
            "groups": [{"name": "DEFAULT", "buckets": [{"window": "monthly", "label": "30D", "percent": 75.0, "reset_at": None}]}],
        }


class TestQuotaFramework(unittest.TestCase):
    def test_antigravity_parses_5h_and_weekly_buckets(self):
        proc = SimpleNamespace(returncode=0, stdout=json.dumps(SAMPLE_AGY_JSON), stderr="")
        provider = AntigravityProvider()
        with patch("backend.collectors.quota.antigravity.resolve_binary", return_value="/home/django/.local/bin/agy"), \
             patch("backend.collectors.quota.antigravity.subprocess.run", return_value=proc):
            snap = provider.collect()
        self.assertEqual(snap["status"], "ok")
        self.assertEqual([g["name"] for g in snap["groups"]], ["GEMINI", "CLAUDE / GPT"])
        gemini_buckets = snap["groups"][0]["buckets"]
        self.assertEqual([b["label"] for b in gemini_buckets], ["5H", "7D"])
        self.assertAlmostEqual(gemini_buckets[0]["percent"], 98.2, places=1)
        self.assertEqual(gemini_buckets[0]["reset_at"], "2026-12-28T17:33:56Z")
        self.assertIsNone(snap["groups"][1]["buckets"][0]["reset_at"])

    def test_antigravity_finds_agy_under_minimal_autostart_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            local_bin = home / ".local" / "bin"
            local_bin.mkdir(parents=True)
            fake_agy = local_bin / "agy"
            fake_agy.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
            fake_agy.chmod(0o755)
            found = resolve_binary("agy", env_path="/usr/bin:/bin", home=home)
            self.assertEqual(found, str(fake_agy))

    def test_antigravity_degrades_when_missing_or_error(self):
        provider = AntigravityProvider()
        with patch("backend.collectors.quota.antigravity.resolve_binary", return_value=None):
            snap = provider.collect()
        self.assertEqual(snap["status"], "offline")
        self.assertEqual(snap["groups"], [])

    def test_registry_supports_file_provider_and_custom_plugin(self):
        with tempfile.TemporaryDirectory() as tmp:
            json_path = Path(tmp) / "quota.json"
            json_path.write_text(json.dumps({"groups": [{"name": "API", "buckets": [{"window": "5h", "label": "5H", "percent": 50.0, "reset_at": None}]}]}), encoding="utf-8")
            reg = QuotaRegistry.from_config([{"type": "file", "id": "local", "name": "LOCAL", "path": str(json_path)}])
            reg.register(DummyProvider())
            results = reg.collect_all()
        self.assertEqual([r["id"] for r in results], ["local", "custom_api"])
        self.assertEqual(results[0]["status"], "ok")
        self.assertEqual(results[1]["groups"][0]["buckets"][0]["percent"], 75.0)
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `.venv/bin/python -m unittest tests/test_quota.py -v`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement `backend/collectors/quota/{__init__,base,antigravity,generic,registry}.py`**

- `base.py`: `QuotaProvider` ABC and helper `make_provider_snapshot(provider_id, display_name, source, status, groups, error=None, updated_at=None) -> dict`.
- `antigravity.py`: `resolve_binary(binary, env_path=None, home=None)` expands `~`, checks direct path if `/` in `binary`, otherwise augments `env_path` with `home / ".local/bin"` and `"/usr/local/bin"` before calling `shutil.which`. `AntigravityProvider.collect()` runs `[exe, "usage", "--json"]` with `timeout=self.timeout_s`; normalizes group names (`"Gemini Models"` → `"GEMINI"`, `"Claude and GPT models"` → `"CLAUDE / GPT"`, otherwise uppercased); sorts buckets with `"5h"` before `"weekly"` (labels `"5H"` and `"7D"`), rounds `remaining_fraction * 100` to 1 decimal clamped `[0.0, 100.0]`. Catches `TimeoutExpired`, `OSError`, `JSONDecodeError`, non-zero exit cleanly.
- `generic.py`: `FileQuotaProvider` reads normalized JSON file (degrading to `status="offline"` if missing, `status="error"` on bad JSON); `CommandQuotaProvider` runs configured command outputting normalized JSON.
- `registry.py`: `QuotaRegistry.from_config` instantiates `"antigravity"`, `"file"`, `"command"` entries; `collect_all()` wraps each `provider.collect()` in `try/except` so one broken plugin never affects others.

- [ ] **Step 4: Run tests to verify they pass**

Run: `.venv/bin/python -m unittest tests/test_quota.py -v`
Expected: All 4 tests PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/collectors/quota/ tests/test_quota.py
git commit -m "feat: add pluggable quota provider framework and agy usage collector"
```

---

### Task 5: Multi-Rate Telemetry Service & Local HTTP Server (`service.py`, `server.py`)

**Files:**
- Create: `backend/service.py`
- Create: `backend/server.py`
- Create: `tests/test_service_server.py`

**Interfaces:**
- Consumes:
  - `backend.collectors.host.collect_host_static`, `collect_uptime_s`
  - `backend.collectors.cpu.CpuCollector`
  - `backend.collectors.gpu.collect_gpu`
  - `backend.collectors.memory.collect_memory`
  - `backend.collectors.storage.collect_storage`
  - `backend.collectors.network.NetworkSpeedCollector`, `collect_public_ips`
  - `backend.collectors.quota.registry.QuotaRegistry`
- Produces:
  - `backend.service.TelemetryService(config: dict, quota_registry: QuotaRegistry | None = None, refresh_debounce_s: float = 3.0)`:
    - `.start() -> None`
    - `.stop() -> None`
    - `.get_snapshot() -> dict` (matches Spec §5.7 schema verbatim, with live `data_age_s`)
    - `.trigger_refresh() -> bool` (returns `True` if refresh scheduled, `False` if coalesced by debounce)
  - `backend.server.LocalHudServer(service: TelemetryService, ui_dir: Path)`:
    - `.start() -> str` (returns `f"http://127.0.0.1:{port}"`)
    - `.stop() -> None`
    - `.url: str`

- [ ] **Step 1: Write the failing tests in `tests/test_service_server.py`**

```python
import json
import tempfile
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest.mock import patch

from backend.config import DEFAULT_CONFIG
from backend.server import LocalHudServer
from backend.service import TelemetryService


class TestServiceAndServer(unittest.TestCase):
    def test_slow_quota_never_blocks_fast_snapshot(self):
        cfg = json.loads(json.dumps(DEFAULT_CONFIG))
        cfg["intervals"] = {"fast_s": 0.05, "medium_s": 60.0, "quota_s": 60.0, "net_ip_s": 60.0}

        class SlowRegistry:
            def __init__(self):
                self.calls = 0

            def collect_all(self):
                self.calls += 1
                time.sleep(0.4)
                return [{"id": "antigravity", "name": "ANTIGRAVITY", "status": "ok", "groups": []}]

        reg = SlowRegistry()
        with patch("backend.service.collect_gpu", return_value={"available": False, "model": None, "percent": None, "vram_used_mb": None, "vram_total_mb": None, "power_w": None, "power_limit_w": None, "temp_c": None}), \
             patch("backend.service.collect_public_ips", return_value={"direct_ip": "203.0.113.10", "proxy_ip": "198.51.100.25", "ip_updated_at": 1.0}):
            svc = TelemetryService(cfg, quota_registry=reg, refresh_debounce_s=3.0)
            t0 = time.monotonic()
            svc.start()
            try:
                self.assertLess(time.monotonic() - t0, 0.2)
                time.sleep(0.12)
                snap = svc.get_snapshot()
                self.assertIn("cpu", snap)
                self.assertIn("network", snap)
                self.assertIn("quotas", snap)
                self.assertLess(snap["data_age_s"], 1.5)
            finally:
                svc.stop()

    def test_trigger_refresh_debounces_burst_calls(self):
        cfg = json.loads(json.dumps(DEFAULT_CONFIG))
        cfg["intervals"] = {"fast_s": 5.0, "medium_s": 60.0, "quota_s": 60.0, "net_ip_s": 60.0}

        class CountingRegistry:
            def __init__(self):
                self.calls = 0

            def collect_all(self):
                self.calls += 1
                return []

        reg = CountingRegistry()
        with patch("backend.service.collect_gpu", return_value={"available": False}), \
             patch("backend.service.collect_public_ips", return_value={"direct_ip": None, "proxy_ip": None, "ip_updated_at": 1.0}):
            svc = TelemetryService(cfg, quota_registry=reg, refresh_debounce_s=3.0)
            svc.start()
            try:
                time.sleep(0.1)
                first = svc.trigger_refresh()
                second = svc.trigger_refresh()
                self.assertTrue(first)
                self.assertFalse(second)
            finally:
                svc.stop()

    def test_http_server_serves_snapshot_refresh_and_blocks_traversal(self):
        with tempfile.TemporaryDirectory() as tmp:
            ui_dir = Path(tmp)
            (ui_dir / "index.html").write_text("<h1>HUD</h1>", encoding="utf-8")

            class StubService:
                def __init__(self):
                    self.refreshed = 0

                def get_snapshot(self):
                    return {"timestamp": 1.0, "data_age_s": 0.1, "quotas": []}

                def trigger_refresh(self):
                    self.refreshed += 1
                    return True

            stub = StubService()
            srv = LocalHudServer(stub, ui_dir)
            base_url = srv.start()
            try:
                with urllib.request.urlopen(f"{base_url}/") as r:
                    self.assertEqual(r.status, 200)
                    self.assertIn("HUD", r.read().decode("utf-8"))
                with urllib.request.urlopen(f"{base_url}/api/snapshot") as r:
                    data = json.loads(r.read().decode("utf-8"))
                    self.assertEqual(data["data_age_s"], 0.1)
                req = urllib.request.Request(f"{base_url}/api/refresh", method="POST", data=b"")
                with urllib.request.urlopen(req) as r:
                    self.assertEqual(r.status, 202)
                self.assertEqual(stub.refreshed, 1)
                with self.assertRaises(urllib.error.HTTPError) as ctx:
                    urllib.request.urlopen(f"{base_url}/../etc/passwd")
                self.assertIn(ctx.exception.code, (400, 403, 404))
            finally:
                srv.stop()
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `.venv/bin/python -m unittest tests/test_service_server.py -v`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement `backend/service.py` and `backend/server.py`**

- `backend/service.py`: `TelemetryService` initializes snapshot with safe defaults (so `get_snapshot()` is valid even on millisecond 0), spawns four daemon threads (`fast`, `medium`, `quota`, `net_ip`) controlled by `stop_event` and a `refresh_event` for `quota`/`net_ip` wakeups. `fast` runs one synchronous fast sample or immediate thread start and tracks `_last_fast_monotonic` so `get_snapshot()` computes `data_age_s = round(max(0.0, time.monotonic() - _last_fast_monotonic), 1)`. `trigger_refresh()` checks `refresh_debounce_s` under lock and sets `quota_wake` + `ip_wake` events.
- `backend/server.py`: `LocalHudServer` binds `ThreadingHTTPServer(("127.0.0.1", 0), handler)` on a daemon thread, suppresses noisy per-second stderr request logs (`log_message`), serves `GET /` → `index.html`, static files strictly resolved inside `ui_dir.resolve()` (rejecting `..` traversal with 403/404), `GET /api/snapshot` with `application/json` + `Cache-Control: no-store`, and `POST /api/refresh` returning `202` with `{"scheduled": bool}`.

- [ ] **Step 4: Run tests to verify they pass**

Run: `.venv/bin/python -m unittest tests/test_service_server.py -v`
Expected: All 3 tests PASS.

- [ ] **Step 5: Commit**

```bash
git add backend/service.py backend/server.py tests/test_service_server.py
git commit -m "feat: add tiered telemetry polling service and local HTTP server"
```

---

### Task 6: Dark Industrial HUD Frontend (`ui/index.html`, `ui/style.css`, `ui/app.js`)

**Files:**
- Create: `ui/index.html`
- Create: `ui/style.css`
- Create: `ui/app.js`
- Create: `tests/test_ui_contract.py`

**Interfaces:**
- Consumes:
  - `GET /api/snapshot` JSON schema defined in Spec §5.7
  - `POST /api/refresh` returning `202 {"scheduled": bool}`
- Produces:
  - Zero-build static HUD served at `/` by `LocalHudServer`.

- [ ] **Step 1: Write the failing contract test in `tests/test_ui_contract.py`**

```python
import unittest
from pathlib import Path


class TestUiContract(unittest.TestCase):
    def test_ui_files_exist_and_reference_expected_endpoints_and_sections(self):
        ui = Path("ui")
        html = (ui / "index.html").read_text(encoding="utf-8")
        css = (ui / "style.css").read_text(encoding="utf-8")
        js = (ui / "app.js").read_text(encoding="utf-8")

        for marker in ("card-host", "card-cpu", "card-gpu", "card-memory", "card-storage", "card-quota", "btn-refresh"):
            self.assertIn(marker, html)
        for color in ("#0B0D10", "#12151B", "#E6B86A", "#E05A4F"):
            self.assertIn(color.lower(), css.lower())
        self.assertIn("tabular-nums", css)
        self.assertIn("/api/snapshot", js)
        self.assertIn("/api/refresh", js)
        self.assertIn("reset_at", js)
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m unittest tests/test_ui_contract.py -v`
Expected: FAIL with `FileNotFoundError`.

- [ ] **Step 3: Implement `ui/index.html`, `ui/style.css`, and `ui/app.js`**

- `ui/index.html`: Three-row industrial HUD grid:
  - Row 1 (`grid-template-columns: 1.15fr 1.5fr 1.35fr`):
    - `card-host`: Hostname, OS/kernel, `UPTIME`, `DATA AGE`, conditional `SSH` badge, compact network block (`LAN`, `PUB`, `EXIT` with `SAME` pill when `direct_ip && direct_ip === proxy_ip`, and `NET ↑ / ↓` speed).
    - `card-cpu`: Model + `xC / yT`, 36-segment SVG ring gauge, Package Temp (`°C` with amber `≥75` / red `≥85` classes), `1M AVG` & `1M PEAK` LED segmented bars, `PROCS`, 60s SVG `<polyline>` sparkline.
    - `card-gpu`: Model, 36-segment SVG ring gauge, core temp (`≥75` / `≥85`), `VRAM` LED segmented bar + used/total GiB, `POWER` (`W`, rendering live watts cleanly without percentage bar or `NaN%` when `power_limit_w === null`), graceful `NO GPU TELEMETRY` empty state when `available === false`.
  - Row 2: `card-memory` (compact single-row RAM LED bar + Swap stats) + `card-storage` (dynamic per-mount LED bars, `%`, free/total GiB, amber `≥80%`, red `≥90%`).
  - Row 3: `card-quota`: header with `API QUOTA` title, active source/updated timestamp, and `btn-refresh` button; dynamically renders every item in `snapshot.quotas[]` with group rows and side-by-side `5H` / `7D` (or arbitrary bucket label) LED bars, `%`, and live countdown computed from `reset_at` (`≤20%` amber, `≤10%` red), plus graceful offline/error banner when `status !== "ok"`.
- `ui/style.css`: Exact palette from Spec §5.9 (`#0B0D10`, `#12151B`, `#2A303C`, `#E6B86A`, `#E6EAF2`, `#8A94A6`, `#202530`, `#E05A4F`), monospace font stack (`'JetBrains Mono', 'Fira Code', 'DejaVu Sans Mono', monospace`), `font-variant-numeric: tabular-nums`, `height: 100vh; overflow: hidden;` sized cleanly so `1120×700` down to `900×580` shows all three rows with zero scrollbars and zero clipped labels.
- `ui/app.js`:
  - Polls `fetch('/api/snapshot')` every `1000ms` (preventing overlapping fetches); on fetch failure retains last rendered telemetry and flags `DATA AGE` in alert red.
  - Builds 36-segment SVG ring arcs mathematically (270° or full 360° segmented ring), fixed-segment LED bars (`20` or `24` cells with `2px` gap), 60-point `<polyline>` scaled to `[0, 100]`, auto-scaled byte/s formatter (`B/s`, `KB/s`, `MB/s`, `GB/s`), and live `formatCountdown(isoStr)` updated on each tick.
  - Wires `btn-refresh` to `POST /api/refresh` with brief visual feedback.

- [ ] **Step 4: Run tests and JS syntax verification**

Run:
```bash
.venv/bin/python -m unittest tests/test_ui_contract.py -v
node --check ui/app.js 2>/dev/null || echo "node not installed, skipping syntax check"
```
Expected: `test_ui_contract.py` PASS (and `node --check` exit 0 if `node` is present).

- [ ] **Step 5: Commit**

```bash
git add ui/index.html ui/style.css ui/app.js tests/test_ui_contract.py
git commit -m "feat: implement dark industrial HUD frontend"
```

---

### Task 7: Native GTK3/WebKit2 Window, Entrypoint, Autostart Installer, and E2E Verification

**Files:**
- Create: `backend/window.py`
- Create: `main.py`
- Create: `scripts/__init__.py`
- Create: `scripts/install_autostart.py`
- Create: `tests/test_autostart.py`

**Interfaces:**
- Consumes:
  - `backend.config.load_config`
  - `backend.state.MonitorRect`, `WindowGeometry`, `load_window_state`, `save_window_state`, `resolve_window_geometry`
  - `backend.service.TelemetryService`
  - `backend.server.LocalHudServer`
- Produces:
  - `backend.window.StationHudApp` (`Gtk.Application` subclass with `application_id="local.station.hud"`)
  - `main.py`: CLI entrypoint (`--disable-compositing`, `--reset-window`, `--devtools`, `--config <path>`)
  - `scripts/install_autostart.py`: `install_autostart(autostart_dir: Path, python_exe: Path, main_script: Path, delay_s: int = 3) -> Path` and `uninstall_autostart(autostart_dir: Path) -> bool`, plus CLI `--uninstall` and `--autostart-dir`.

- [ ] **Step 1: Write the failing test in `tests/test_autostart.py`**

```python
import tempfile
import unittest
from pathlib import Path

from scripts.install_autostart import install_autostart, uninstall_autostart


class TestAutostartInstaller(unittest.TestCase):
    def test_install_and_uninstall_desktop_entry(self):
        with tempfile.TemporaryDirectory() as tmp:
            autostart_dir = Path(tmp) / "autostart"
            py_exe = Path("/home/django/dashboard/.venv/bin/python")
            main_py = Path("/home/django/dashboard/main.py")

            desktop_path = install_autostart(autostart_dir, py_exe, main_py, delay_s=3)
            self.assertTrue(desktop_path.exists())
            content = desktop_path.read_text(encoding="utf-8")
            self.assertIn("[Desktop Entry]", content)
            self.assertIn(f"Exec={py_exe} {main_py}", content)
            self.assertIn("X-GNOME-Autostart-Delay=3", content)
            self.assertIn("X-GNOME-Autostart-enabled=true", content)

            self.assertTrue(uninstall_autostart(autostart_dir))
            self.assertFalse(desktop_path.exists())
            self.assertFalse(uninstall_autostart(autostart_dir))
```

- [ ] **Step 2: Run test to verify it fails**

Run: `.venv/bin/python -m unittest tests/test_autostart.py -v`
Expected: FAIL with `ModuleNotFoundError`.

- [ ] **Step 3: Implement `scripts/install_autostart.py`, `backend/window.py`, and `main.py`**

- `scripts/install_autostart.py`: writes `station-hud.desktop` (`Type=Application`, `Name=Station HUD`, `Comment=Local hardware and API quota monitor`, `Exec=<python_exe> <main_script>`, `Terminal=false`, `X-GNOME-Autostart-enabled=true`, `X-GNOME-Autostart-Delay=3`, `StartupNotify=false`), defaulting `autostart_dir` to `~/.config/autostart`, `python_exe` to project `.venv/bin/python`, `main_script` to project `main.py`.
- `backend/window.py`:
  - `StationHudApp(Gtk.Application)` with `application_id="local.station.hud"`.
  - In `do_startup`: starts `TelemetryService` and `LocalHudServer` (only for the primary instance! Secondary invocations forward `activate` to the primary instance and exit without spawning duplicate pollers).
  - In `do_activate`: if window already exists, call `self._window.present()` and return; otherwise enable `Gtk.Settings.get_default().set_property("gtk-application-prefer-dark-theme", True)`, query live `Gdk.Display.get_default()` monitors into `list[MonitorRect]`, call `resolve_window_geometry(...)`, create `Gtk.ApplicationWindow`, set minimum size (`set_size_request(min_w, min_h)`), `set_default_size`, `move(x, y)`, attach `WebKit2.WebView` loading `self._server.url` (disabling context-menu unless `devtools=True`, enabling `enable-developer-extras` when `devtools=True`), wire 500ms GLib-debounced `configure-event` and `delete-event` to `save_window_state(...)`.
  - In `do_shutdown`: cleanly stops `LocalHudServer` and `TelemetryService`.
- `main.py`: parses `--disable-compositing`, `--reset-window`, `--devtools`, `--config` **before** importing `backend.window` so `--disable-compositing` sets `os.environ["WEBKIT_DISABLE_COMPOSITING_MODE"] = "1"` prior to WebKit2 initialization. Also installs `signal.SIGINT` clean quit handler via `GLib.unix_add_source` so `Ctrl+C` exits cleanly.

- [ ] **Step 4: Run full unit test suite**

Run: `.venv/bin/python -m unittest discover -s tests -v`
Expected: Every test in `tests/` PASSES with 0 failures/errors.

- [ ] **Step 5: Run live end-to-end verification on Ubuntu 24.04 X11**

Run:
1. Verify live backend snapshot & minimal-`PATH` `agy` discovery:
   ```bash
   PATH="/usr/bin:/bin" .venv/bin/python -c "
   import time, json
   from backend.config import load_config
   from backend.service import TelemetryService
   svc = TelemetryService(load_config())
   svc.start()
   time.sleep(3.5)
   snap = svc.get_snapshot()
   svc.stop()
   print(json.dumps(snap, ensure_ascii=False, indent=2))
   "
   ```
   Expected: Valid JSON showing `i9-13900HX` (`24`/`32` + numeric `temp_c`), `RTX 4050` (`available: true`, `power_limit_w: null`), `/` and `/media/django/新加卷` (NO `efivarfs`), `lan_ip: "192.168.1.19"` (NO `198.18.0.1`), `direct_ip`/`proxy_ip` populated, `quotas[0].status == "ok"` with `GEMINI` and `CLAUDE / GPT` `5H` + `7D` buckets, `data_age_s < 1.5`.
2. Smoke-launch the real GTK3/WebKit2 window on `DISPLAY=:1` for 5 seconds and check clean exit & zero GTK/WebKit Python tracebacks:
   ```bash
   timeout -s INT 5 .venv/bin/python main.py; echo "exit=$?"
   ```
   Expected: Window opens cleanly on X11, exits cleanly on `SIGINT` (exit code 0 or 124 without Python traceback), and writes `~/.config/station-hud/window-state.json`.
3. Install autostart entry (confirming file content):
   ```bash
   .venv/bin/python scripts/install_autostart.py
   cat ~/.config/autostart/station-hud.desktop
   ```
   Expected: Valid `.desktop` file pointing to `/home/django/dashboard/.venv/bin/python /home/django/dashboard/main.py` with `X-GNOME-Autostart-Delay=3`.

- [ ] **Step 6: Commit**

```bash
git add backend/window.py main.py scripts/__init__.py scripts/install_autostart.py tests/test_autostart.py
git commit -m "feat: add native GTK3/WebKit2 window, entrypoint, and autostart installer"
```
