from collections import deque
import glob
from pathlib import Path
import platform
import re

import psutil


def _read_cpu_model() -> str:
    try:
        for line in Path("/proc/cpuinfo").read_text(encoding="utf-8").splitlines():
            if line.lower().startswith("model name"):
                raw = line.split(":", 1)[1].strip()
                cleaned = re.sub(r"\b\d+th Gen\s+", "", raw)
                cleaned = re.sub(r"\(R\)|\(TM\)|\bCPU\b", "", cleaned)
                cleaned = re.sub(r"\bIntel\s+Core\s+", "", cleaned)
                return " ".join(cleaned.split()) or raw
    except OSError:
        pass
    return platform.processor() or "Unknown CPU"


def _read_sysfs_cpu_temp_c() -> float | None:
    for hwmon in sorted(glob.glob("/sys/class/hwmon/hwmon*")):
        try:
            name = (Path(hwmon) / "name").read_text(encoding="utf-8").strip()
        except OSError:
            continue
        if name not in ("coretemp", "k10temp", "zenpower"):
            continue
        vals = []
        for temp_path in sorted(glob.glob(f"{hwmon}/temp*_input")):
            try:
                temp_c = int(Path(temp_path).read_text(encoding="utf-8").strip()) / 1000.0
                label_path = Path(temp_path.replace("_input", "_label"))
                label = label_path.read_text(encoding="utf-8").strip() if label_path.exists() else ""
                if label in ("Package id 0", "Tctl", "Tdie"):
                    return round(temp_c, 1)
                vals.append(temp_c)
            except (OSError, ValueError):
                continue
        if vals:
            return round(max(vals), 1)
    return None


def read_cpu_temp_c() -> float | None:
    try:
        temps = psutil.sensors_temperatures() or {}
    except Exception:
        temps = {}
    for driver, preferred in (("coretemp", ("Package id 0",)), ("k10temp", ("Tctl", "Tdie"))):
        entries = temps.get(driver) or []
        for entry in entries:
            if entry.label in preferred and entry.current is not None:
                return round(float(entry.current), 1)
        valid = [float(e.current) for e in entries if e.current is not None]
        if valid:
            return round(max(valid), 1)
    return _read_sysfs_cpu_temp_c()


class CpuCollector:
    def __init__(self, window_size: int = 60) -> None:
        self._model = _read_cpu_model()
        self._cores = psutil.cpu_count(logical=False) or psutil.cpu_count(logical=True) or 1
        self._threads = psutil.cpu_count(logical=True) or self._cores
        self._history: deque[float] = deque(maxlen=window_size)
        try:
            psutil.cpu_percent(interval=None)
        except Exception:
            pass

    def collect(self) -> dict:
        try:
            pct = round(float(psutil.cpu_percent(interval=None)), 1)
        except Exception:
            pct = 0.0
        self._history.append(pct)
        hist = list(self._history)
        try:
            procs = len(psutil.pids())
        except Exception:
            procs = 0
        return {
            "model": self._model,
            "cores": self._cores,
            "threads": self._threads,
            "percent": pct,
            "temp_c": read_cpu_temp_c(),
            "avg_1m": round(sum(hist) / len(hist), 1) if hist else 0.0,
            "peak_1m": round(max(hist), 1) if hist else 0.0,
            "processes": procs,
            "history_60s": hist,
        }
