import glob
from pathlib import Path
import shutil
import subprocess


def _empty_gpu() -> dict:
    return {
        "available": False,
        "model": None,
        "percent": None,
        "vram_used_mb": None,
        "vram_total_mb": None,
        "power_w": None,
        "power_limit_w": None,
        "temp_c": None,
    }


def _parse_float(token: str) -> float | None:
    text = token.strip()
    if not text or text.startswith("[") or text.upper() in ("N/A", "NAN"):
        return None
    try:
        return round(float(text), 2)
    except ValueError:
        return None


def parse_nvidia_smi_line(line: str) -> dict:
    parts = [p.strip() for p in line.strip().split(",")]
    if len(parts) < 7:
        return _empty_gpu()
    model = parts[0].removeprefix("NVIDIA GeForce ").strip() or parts[0]
    return {
        "available": True,
        "model": model,
        "percent": _parse_float(parts[1]),
        "vram_used_mb": _parse_float(parts[2]),
        "vram_total_mb": _parse_float(parts[3]),
        "power_w": _parse_float(parts[4]),
        "power_limit_w": _parse_float(parts[5]),
        "temp_c": _parse_float(parts[6]),
    }


def _collect_drm_gpu() -> dict | None:
    for busy_path in sorted(glob.glob("/sys/class/drm/card*/device/gpu_busy_percent")):
        try:
            dev_dir = Path(busy_path).parent
            pct = float(Path(busy_path).read_text(encoding="utf-8").strip())
            temp_c = None
            for t in sorted(dev_dir.glob("hwmon/hwmon*/temp1_input")):
                try:
                    temp_c = round(int(t.read_text(encoding="utf-8").strip()) / 1000.0, 1)
                    break
                except (OSError, ValueError):
                    pass
            return {
                "available": True,
                "model": dev_dir.parent.name.upper(),
                "percent": round(pct, 1),
                "vram_used_mb": None,
                "vram_total_mb": None,
                "power_w": None,
                "power_limit_w": None,
                "temp_c": temp_c,
            }
        except (OSError, ValueError):
            continue
    return None


def collect_gpu() -> dict:
    smi = shutil.which("nvidia-smi")
    if smi:
        try:
            proc = subprocess.run(
                [
                    smi,
                    "--query-gpu=name,utilization.gpu,memory.used,memory.total,power.draw,power.limit,temperature.gpu",
                    "--format=csv,noheader,nounits",
                ],
                capture_output=True,
                text=True,
                timeout=2.0,
                check=False,
            )
            if proc.returncode == 0:
                first_line = next((ln for ln in proc.stdout.splitlines() if ln.strip()), "")
                if first_line:
                    return parse_nvidia_smi_line(first_line)
        except (OSError, subprocess.SubprocessError):
            pass
    return _collect_drm_gpu() or _empty_gpu()
