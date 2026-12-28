from abc import ABC, abstractmethod
import time


def make_provider_snapshot(
    provider_id: str,
    display_name: str,
    source: str,
    status: str,
    groups: list[dict],
    error: str | None = None,
    updated_at: float | None = None,
) -> dict:
    return {
        "id": provider_id,
        "name": display_name,
        "source": source,
        "status": status,
        "error": error,
        "updated_at": updated_at if updated_at is not None else time.time(),
        "groups": groups,
    }


class QuotaProvider(ABC):
    provider_id: str
    display_name: str

    @abstractmethod
    def collect(self) -> dict:
        """Return a normalized provider snapshot dict; never raise."""
