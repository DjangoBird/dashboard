import copy
import json
from pathlib import Path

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


def _deep_merge(base: dict, override: dict) -> dict:
    for key, val in override.items():
        if isinstance(val, dict) and isinstance(base.get(key), dict):
            _deep_merge(base[key], val)
        else:
            base[key] = copy.deepcopy(val)
    return base


def load_config(path: Path | None = None) -> dict:
    cfg = copy.deepcopy(DEFAULT_CONFIG)
    target = path or DEFAULT_CONFIG_PATH
    try:
        raw = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, ValueError):
        return cfg
    if isinstance(raw, dict):
        _deep_merge(cfg, raw)
    return cfg
