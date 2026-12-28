import copy
import json
import logging
import math
from pathlib import Path

_LOG = logging.getLogger(__name__)
DEFAULT_CONFIG_PATH = Path.home() / ".config" / "station-hud" / "config.json"

DEFAULT_CONFIG: dict = {
    "intervals": {
        "fast_s": 1.0,
        "medium_s": 10.0,
        "quota_s": 60.0,
        "net_ip_s": 300.0,
    },
    "window": {
        "default_width": 1120,
        "default_height": 700,
        "min_width": 900,
        "min_height": 580,
    },
    "network": {
        "exclude_interfaces": [
            "lo", "Meta", "tun*", "tap*", "utun*",
            "docker*", "br-*", "veth*", "virbr*",
            "wg*", "tailscale*", "zt*",
        ],
        "direct_ip_urls": [
            "https://ip.3322.net",
            "https://myip.ipip.net/s",
        ],
        "proxy_ip_urls": [
            "https://api.ipify.org",
            "https://api.ip.sb/ip",
        ],
        "ip_timeout_s": 3.0,
        "proxy_url": None,
    },
    "storage": {
        "extra_exclude_mounts": [],
        "extra_exclude_fstypes": [],
    },
    "gpu": {
        "power_ref_limit_w": None,
    },
    "quota": {
        "providers": [
            {
                "type": "antigravity",
                "id": "antigravity",
                "name": "ANTIGRAVITY",
                "binary": "agy",
                "timeout_s": 10.0,
            }
        ]
    },
}


def _coerce_value(key: str, default, val):
    if default is None:
        if val is None:
            return None
        if key == "power_ref_limit_w":
            if isinstance(val, bool):
                return None
            try:
                num = float(val)
                return num if math.isfinite(num) and num > 0 else None
            except (TypeError, ValueError):
                return None
        return val if isinstance(val, str) else None
    if isinstance(default, bool):
        return val if isinstance(val, bool) else default
    if isinstance(default, int):
        if isinstance(val, bool):
            return default
        try:
            num = int(val)
            return num if num > 0 else default
        except (TypeError, ValueError):
            return default
    if isinstance(default, float):
        if isinstance(val, bool):
            return default
        try:
            num = float(val)
            return num if math.isfinite(num) and num > 0 else default
        except (TypeError, ValueError):
            return default
    if isinstance(default, list):
        return copy.deepcopy(val) if isinstance(val, list) else copy.deepcopy(default)
    return copy.deepcopy(val) if isinstance(val, type(default)) else copy.deepcopy(default)


def _deep_merge(base: dict, override: dict) -> dict:
    for key, val in override.items():
        if key not in base:
            base[key] = copy.deepcopy(val)
            continue
        default = base[key]
        if isinstance(default, dict):
            if isinstance(val, dict):
                _deep_merge(default, val)
            else:
                _LOG.warning("Ignoring invalid config section %r (expected object)", key)
        else:
            coerced = _coerce_value(key, default, val)
            if coerced != val and not (isinstance(default, float) and isinstance(val, int) and float(val) == coerced):
                _LOG.warning("Invalid config value for %r; falling back to default", key)
            base[key] = coerced
    return base


def load_config(path: Path | None = None) -> dict:
    cfg = copy.deepcopy(DEFAULT_CONFIG)
    target = path or DEFAULT_CONFIG_PATH
    try:
        raw = json.loads(target.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return cfg
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        _LOG.warning("Failed to load config %s (%s); using defaults", target, exc)
        return cfg
    if isinstance(raw, dict):
        _deep_merge(cfg, raw)
    else:
        _LOG.warning("Config root in %s must be a JSON object; using defaults", target)
    return cfg
