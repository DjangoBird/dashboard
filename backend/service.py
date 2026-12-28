import copy
import threading
import time

from backend.collectors.cpu import CpuCollector
from backend.collectors.gpu import collect_gpu
from backend.collectors.host import collect_host_static, collect_uptime_s
from backend.collectors.memory import collect_memory
from backend.collectors.network import NetworkSpeedCollector, collect_public_ips
from backend.collectors.quota.registry import QuotaRegistry
from backend.collectors.storage import collect_storage


class TelemetryService:
    def __init__(
        self,
        config: dict,
        quota_registry: QuotaRegistry | None = None,
        refresh_debounce_s: float = 3.0,
    ) -> None:
        self._cfg = config
        self._lock = threading.RLock()
        self._stop = threading.Event()
        self._quota_wake = threading.Event()
        self._ip_wake = threading.Event()
        self._refresh_debounce_s = refresh_debounce_s
        self._last_refresh_mono = -refresh_debounce_s
        self._last_fast_mono = time.monotonic()

        self._cpu = CpuCollector()
        net_cfg = config.get("network", {})
        self._net = NetworkSpeedCollector(net_cfg.get("exclude_interfaces", []))
        self._quota_reg = quota_registry or QuotaRegistry.from_config(
            config.get("quota", {}).get("providers", [])
        )

        self._snapshot: dict = {
            "timestamp": time.time(),
            "data_age_s": 0.0,
            "host": {"name": "", "os": "", "kernel": "", "ssh_active": False, "uptime_s": 0},
            "network": {
                "interface": None,
                "lan_ip": None,
                "direct_ip": None,
                "proxy_ip": None,
                "ip_updated_at": None,
                "rx_bps": 0.0,
                "tx_bps": 0.0,
            },
            "cpu": {
                "model": self._cpu._model,
                "cores": self._cpu._cores,
                "threads": self._cpu._threads,
                "percent": 0.0,
                "temp_c": None,
                "avg_1m": 0.0,
                "peak_1m": 0.0,
                "processes": 0,
                "history_60s": [],
            },
            "gpu": {
                "available": False,
                "model": None,
                "percent": None,
                "vram_used_mb": None,
                "vram_total_mb": None,
                "power_w": None,
                "power_limit_w": None,
                "temp_c": None,
            },
            "memory": collect_memory(),
            "storage": [],
            "quotas": [],
        }
        self._threads: list[threading.Thread] = []

    def start(self) -> None:
        self._stop.clear()
        intervals = self._cfg.get("intervals", {})
        specs = [
            ("hud-fast", self._poll_fast, float(intervals.get("fast_s", 1.0)), None, True),
            ("hud-gpu", self._poll_gpu, float(intervals.get("fast_s", 1.0)), None, False),
            ("hud-medium", self._poll_medium, float(intervals.get("medium_s", 10.0)), None, False),
            ("hud-quota", self._poll_quota, float(intervals.get("quota_s", 60.0)), self._quota_wake, False),
            ("hud-netip", self._poll_net_ip, float(intervals.get("net_ip_s", 300.0)), self._ip_wake, False),
        ]
        self._threads = [
            threading.Thread(
                target=self._loop, args=(fn, interval, wake, initial_delay), name=name, daemon=True
            )
            for name, fn, interval, wake, initial_delay in specs
        ]
        for t in self._threads:
            t.start()

    def stop(self) -> None:
        self._stop.set()
        self._quota_wake.set()
        self._ip_wake.set()
        for t in self._threads:
            t.join(timeout=1.0)
        self._threads.clear()

    def trigger_refresh(self) -> bool:
        now = time.monotonic()
        with self._lock:
            if now - self._last_refresh_mono < self._refresh_debounce_s:
                return False
            self._last_refresh_mono = now
        self._quota_wake.set()
        self._ip_wake.set()
        return True

    def get_snapshot(self) -> dict:
        with self._lock:
            snap = copy.deepcopy(self._snapshot)
            snap["data_age_s"] = round(max(0.0, time.monotonic() - self._last_fast_mono), 1)
            return snap

    def _loop(self, fn, interval_s: float, wake: threading.Event | None, initial_delay: bool = False) -> None:
        if initial_delay:
            # Wait a brief slice so psutil.cpu_percent has a real interval instead of 0ms noise.
            if self._stop.wait(timeout=min(0.1, max(0.02, interval_s))):
                return
        while not self._stop.is_set():
            try:
                fn()
            except Exception:
                pass
            if wake is not None:
                wake.wait(timeout=max(0.05, interval_s))
                wake.clear()
            else:
                self._stop.wait(timeout=max(0.05, interval_s))

    def _poll_fast(self) -> None:
        cpu = self._cpu.collect()
        mem = collect_memory()
        speed = self._net.collect_speed()
        uptime_s = collect_uptime_s()
        now_wall = time.time()
        now_mono = time.monotonic()
        with self._lock:
            self._snapshot["timestamp"] = now_wall
            self._snapshot["cpu"] = cpu
            self._snapshot["memory"] = mem
            self._snapshot["host"]["uptime_s"] = uptime_s
            self._snapshot["network"]["rx_bps"] = speed["rx_bps"]
            self._snapshot["network"]["tx_bps"] = speed["tx_bps"]
            if speed["interface"]:
                self._snapshot["network"]["interface"] = speed["interface"]
            self._last_fast_mono = now_mono

    def _poll_gpu(self) -> None:
        gpu = collect_gpu()
        ref_limit = self._cfg.get("gpu", {}).get("power_ref_limit_w")
        if gpu.get("available") and gpu.get("power_limit_w") is None and ref_limit is not None:
            try:
                gpu["power_limit_w"] = float(ref_limit)
            except (TypeError, ValueError):
                pass
        with self._lock:
            self._snapshot["gpu"] = gpu

    def _poll_medium(self) -> None:
        host_static = collect_host_static()
        st_cfg = self._cfg.get("storage", {})
        disks = collect_storage(
            extra_exclude_fstypes=st_cfg.get("extra_exclude_fstypes"),
            extra_exclude_mounts=st_cfg.get("extra_exclude_mounts"),
        )
        iface, lan_ip = self._net.collect_lan_ip()
        with self._lock:
            self._snapshot["host"].update(host_static)
            self._snapshot["storage"] = disks
            if iface:
                self._snapshot["network"]["interface"] = iface
            self._snapshot["network"]["lan_ip"] = lan_ip

    def _poll_quota(self) -> None:
        quotas = self._quota_reg.collect_all()
        with self._lock:
            self._snapshot["quotas"] = quotas

    def _poll_net_ip(self) -> None:
        net_cfg = self._cfg.get("network", {})
        ips = collect_public_ips(
            direct_urls=net_cfg.get("direct_ip_urls", []),
            proxy_urls=net_cfg.get("proxy_ip_urls", []),
            timeout_s=float(net_cfg.get("ip_timeout_s", 3.0)),
            proxy_url=net_cfg.get("proxy_url"),
        )
        with self._lock:
            self._snapshot["network"].update(ips)
