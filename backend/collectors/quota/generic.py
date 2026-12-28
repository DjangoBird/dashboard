import json
import math
from pathlib import Path
import subprocess

from backend.collectors.quota.base import QuotaProvider, make_provider_snapshot


def _validate_groups(data: object) -> list[dict]:
    if not isinstance(data, dict) or not isinstance(data.get("groups"), list):
        raise ValueError("missing groups list")
    normalized: list[dict] = []
    for grp in data["groups"]:
        if not isinstance(grp, dict) or not isinstance(grp.get("buckets"), list):
            raise ValueError("invalid group entry")
        buckets = []
        for b in grp["buckets"]:
            if not isinstance(b, dict):
                raise ValueError("invalid bucket entry")
            raw_pct = b.get("percent", 0.0)
            num = float(raw_pct)
            pct = round(max(0.0, min(100.0, num)), 1) if math.isfinite(num) else 0.0
            buckets.append({
                "window": str(b.get("window") or "custom"),
                "label": str(b.get("label") or b.get("window") or "QUOTA"),
                "percent": pct,
                "reset_at": b.get("reset_at") if isinstance(b.get("reset_at"), str) else None,
            })
        normalized.append({"name": str(grp.get("name") or "POOL"), "buckets": buckets})
    return normalized


class FileQuotaProvider(QuotaProvider):
    def __init__(self, provider_id: str, display_name: str, file_path: str) -> None:
        self.provider_id = provider_id
        self.display_name = display_name
        self._path = Path(file_path).expanduser()

    def collect(self) -> dict:
        source = str(self._path)
        if not self._path.exists():
            return make_provider_snapshot(
                self.provider_id, self.display_name, source, "offline", [], error="file not found"
            )
        try:
            groups = _validate_groups(json.loads(self._path.read_text(encoding="utf-8")))
        except (OSError, TypeError, ValueError, json.JSONDecodeError) as exc:
            return make_provider_snapshot(
                self.provider_id, self.display_name, source, "error", [], error=str(exc)
            )
        return make_provider_snapshot(self.provider_id, self.display_name, source, "ok", groups)


class CommandQuotaProvider(QuotaProvider):
    def __init__(
        self,
        provider_id: str,
        display_name: str,
        command: list[str],
        timeout_s: float = 10.0,
    ) -> None:
        self.provider_id = provider_id
        self.display_name = display_name
        self._command = list(command)
        self._timeout_s = timeout_s

    def collect(self) -> dict:
        source = " ".join(self._command)
        try:
            proc = subprocess.run(
                self._command, capture_output=True, text=True, timeout=self._timeout_s, check=False
            )
            if proc.returncode != 0:
                return make_provider_snapshot(
                    self.provider_id, self.display_name, source, "error", [], error=f"exit {proc.returncode}"
                )
            groups = _validate_groups(json.loads(proc.stdout))
        except (OSError, subprocess.SubprocessError, TypeError, ValueError, json.JSONDecodeError) as exc:
            return make_provider_snapshot(
                self.provider_id, self.display_name, source, "error", [], error=str(exc)
            )
        return make_provider_snapshot(self.provider_id, self.display_name, source, "ok", groups)
