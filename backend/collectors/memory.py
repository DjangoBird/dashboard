import psutil

_GIB = 1024**3


def collect_memory() -> dict:
    try:
        vm = psutil.virtual_memory()
        sw = psutil.swap_memory()
        return {
            "percent": round(float(vm.percent), 1),
            "used_gib": round((vm.total - vm.available) / _GIB, 1),
            "total_gib": round(vm.total / _GIB, 1),
            "swap_percent": round(float(sw.percent), 1),
            "swap_used_gib": round(sw.used / _GIB, 1),
            "swap_total_gib": round(sw.total / _GIB, 1),
        }
    except Exception:
        return {
            "percent": 0.0,
            "used_gib": 0.0,
            "total_gib": 0.0,
            "swap_percent": 0.0,
            "swap_used_gib": 0.0,
            "swap_total_gib": 0.0,
        }
