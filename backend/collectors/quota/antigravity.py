import json
import math
import os
from pathlib import Path
import shutil
import subprocess

from backend.collectors.quota.base import QuotaProvider, make_provider_snapshot

_GROUP_LABELS = {
    "gemini models": "GEMINI",
    "claude and gpt models": "CLAUDE / GPT",
}
_BUCKET_ORDER = {"5h": 0, "weekly": 1}
_BUCKET_LABELS = {"5h": "5H", "weekly": "7D"}


def resolve_binary(
    binary: str,
    env_path: str | None = None,
    home: Path | None = None,
) -> str | None:
    expanded = os.path.expanduser(binary)
    if os.sep in expanded:
        return expanded if os.path.isfile(expanded) and os.access(expanded, os.X_OK) else None
    base_home = home or Path.home()
    parts = [p for p in (env_path if env_path is not None else os.environ.get("PATH", "")).split(os.pathsep) if p]
    for extra in (str(base_home / ".local" / "bin"), "/usr/local/bin"):
        if extra not in parts:
            parts.append(extra)
    return shutil.which(expanded, path=os.pathsep.join(parts))


class AntigravityProvider(QuotaProvider):
    def __init__(
        self,
        provider_id: str = "antigravity",
        display_name: str = "ANTIGRAVITY",
        binary: str = "agy",
        timeout_s: float = 10.0,
    ) -> None:
        self.provider_id = provider_id
        self.display_name = display_name
        self._binary = binary
        self._timeout_s = timeout_s

    def collect(self) -> dict:
        source = f"{self._binary} usage --json"
        exe = resolve_binary(self._binary)
        if not exe:
            return make_provider_snapshot(
                self.provider_id, self.display_name, source, "offline", [], error="agy binary not found"
            )
        try:
            proc = subprocess.run(
                [exe, "usage", "--json"],
                capture_output=True,
                text=True,
                timeout=self._timeout_s,
                check=False,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            return make_provider_snapshot(
                self.provider_id, self.display_name, source, "error", [], error=str(exc)
            )
        if proc.returncode != 0:
            msg = (proc.stderr or proc.stdout or f"exit {proc.returncode}").strip()[:160]
            return make_provider_snapshot(
                self.provider_id, self.display_name, source, "error", [], error=msg
            )
        try:
            payload = json.loads(proc.stdout)
            raw_groups = payload["command"]["data"]["groups"]
            if not isinstance(raw_groups, list):
                raise TypeError("groups must be a list")
        except (json.JSONDecodeError, KeyError, TypeError) as exc:
            return make_provider_snapshot(
                self.provider_id, self.display_name, source, "error", [], error=f"parse error: {exc}"
            )

        groups: list[dict] = []
        for grp in raw_groups:
            if not isinstance(grp, dict):
                return make_provider_snapshot(
                    self.provider_id, self.display_name, source, "error", [], error="parse error: invalid group entry"
                )
            raw_name = str(grp.get("name", "")).strip()
            name = _GROUP_LABELS.get(raw_name.lower(), raw_name.upper() or "POOL")
            raw_bucket_list = grp.get("buckets") or []
            if not isinstance(raw_bucket_list, list):
                return make_provider_snapshot(
                    self.provider_id, self.display_name, source, "error", [], error="parse error: invalid buckets"
                )
            raw_buckets = sorted(
                (b for b in raw_bucket_list if isinstance(b, dict)),
                key=lambda b: _BUCKET_ORDER.get(str(b.get("window", "")).lower(), 99),
            )
            buckets = []
            for b in raw_buckets:
                window = str(b.get("window", "")).lower()
                frac = b.get("remaining_fraction")
                try:
                    num = float(frac) if frac is not None else 0.0
                    pct = round(max(0.0, min(100.0, num * 100.0)), 1) if math.isfinite(num) else 0.0
                except (TypeError, ValueError):
                    pct = 0.0
                buckets.append({
                    "window": window or "custom",
                    "label": _BUCKET_LABELS.get(window, window.upper() or "QUOTA"),
                    "percent": pct,
                    "reset_at": b.get("reset_time") if isinstance(b.get("reset_time"), str) else None,
                })
            groups.append({"name": name, "buckets": buckets})
        return make_provider_snapshot(self.provider_id, self.display_name, source, "ok", groups)
