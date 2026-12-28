from dataclasses import asdict, dataclass
import json
from pathlib import Path

DEFAULT_STATE_PATH = Path.home() / ".config" / "station-hud" / "window-state.json"


@dataclass(frozen=True)
class MonitorRect:
    x: int
    y: int
    width: int
    height: int
    is_primary: bool = False


@dataclass(frozen=True)
class WindowGeometry:
    x: int
    y: int
    width: int
    height: int


def load_window_state(path: Path | None = None) -> WindowGeometry | None:
    target = path or DEFAULT_STATE_PATH
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return None
        geom = WindowGeometry(
            x=int(data["x"]),
            y=int(data["y"]),
            width=int(data["width"]),
            height=int(data["height"]),
        )
        return geom if geom.width > 0 and geom.height > 0 else None
    except (OSError, KeyError, TypeError, ValueError, json.JSONDecodeError):
        return None


def save_window_state(geom: WindowGeometry, path: Path | None = None) -> None:
    target = path or DEFAULT_STATE_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    tmp = target.with_suffix(".tmp")
    tmp.write_text(json.dumps(asdict(geom), indent=2), encoding="utf-8")
    tmp.replace(target)


def resolve_window_geometry(
    saved: WindowGeometry | None,
    monitors: list[MonitorRect],
    default_width: int = 1120,
    default_height: int = 700,
    min_width: int = 900,
    min_height: int = 580,
) -> WindowGeometry:
    primary = next((m for m in monitors if m.is_primary), None)
    if primary is None:
        primary = monitors[0] if monitors else MonitorRect(0, 0, default_width, default_height, True)

    if saved is not None and saved.width > 0 and saved.height > 0:
        cx = saved.x + saved.width // 2
        cy = saved.y + saved.height // 2
        host_mon = next(
            (m for m in monitors if m.x <= cx < m.x + m.width and m.y <= cy < m.y + m.height),
            None,
        )
        if host_mon is not None:
            w = max(min(min_width, host_mon.width), min(saved.width, host_mon.width))
            h = max(min(min_height, host_mon.height), min(saved.height, host_mon.height))
            x = max(host_mon.x, min(saved.x, host_mon.x + host_mon.width - w))
            y = max(host_mon.y, min(saved.y, host_mon.y + host_mon.height - h))
            return WindowGeometry(x=x, y=y, width=w, height=h)

    w = min(default_width, primary.width)
    h = min(default_height, primary.height)
    x = primary.x + max(0, (primary.width - w) // 2)
    y = primary.y + max(0, (primary.height - h) // 2)
    return WindowGeometry(x=x, y=y, width=w, height=h)
