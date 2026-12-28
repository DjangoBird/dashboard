import json
from pathlib import Path
import subprocess

from backend.collectors.quota.base import QuotaProvider, make_provider_snapshot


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
            data = json.loads(self._path.read_text(encoding="utf-8"))
            groups = data.get("groups") if isinstance(data, dict) else None
            if not isinstance(groups, list):
                raise ValueError("missing groups list")
        except (OSError, ValueError, json.JSONDecodeError) as exc:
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
            data = json.loads(proc.stdout)
            groups = data.get("groups") if isinstance(data, dict) else None
            if not isinstance(groups, list):
                raise ValueError("missing groups list")
        except (OSError, subprocess.SubprocessError, ValueError, json.JSONDecodeError) as exc:
            return make_provider_snapshot(
                self.provider_id, self.display_name, source, "error", [], error=str(exc)
            )
        return make_provider_snapshot(self.provider_id, self.display_name, source, "ok", groups)
