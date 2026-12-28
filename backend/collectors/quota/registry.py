from backend.collectors.quota.antigravity import AntigravityProvider
from backend.collectors.quota.base import QuotaProvider, make_provider_snapshot
from backend.collectors.quota.generic import CommandQuotaProvider, FileQuotaProvider


class QuotaRegistry:
    def __init__(self, providers: list[QuotaProvider] | None = None) -> None:
        self._providers: list[QuotaProvider] = list(providers or [])

    def register(self, provider: QuotaProvider) -> None:
        self._providers.append(provider)

    @classmethod
    def from_config(cls, provider_configs: list[dict]) -> "QuotaRegistry":
        reg = cls()
        for entry in provider_configs:
            if not isinstance(entry, dict):
                continue
            ptype = entry.get("type")
            pid = str(entry.get("id") or ptype or "quota")
            name = str(entry.get("name") or pid.upper())
            try:
                timeout_s = max(1.0, float(entry.get("timeout_s", 10.0)))
            except (TypeError, ValueError):
                timeout_s = 10.0
            if ptype == "antigravity":
                reg.register(AntigravityProvider(
                    provider_id=pid,
                    display_name=name,
                    binary=str(entry.get("binary", "agy")),
                    timeout_s=timeout_s,
                ))
            elif ptype == "file" and entry.get("path"):
                reg.register(FileQuotaProvider(pid, name, str(entry["path"])))
            elif ptype == "command" and isinstance(entry.get("command"), list) and entry["command"]:
                reg.register(CommandQuotaProvider(
                    pid, name, [str(c) for c in entry["command"]], timeout_s
                ))
        return reg

    def collect_all(self) -> list[dict]:
        results: list[dict] = []
        for provider in self._providers:
            try:
                results.append(provider.collect())
            except Exception as exc:
                results.append(make_provider_snapshot(
                    provider.provider_id, provider.display_name, "plugin", "error", [], error=str(exc)
                ))
        return results
