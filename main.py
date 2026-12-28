import argparse
import os
from pathlib import Path

from backend.config import load_config

PROJECT_ROOT = Path(__file__).resolve().parent


def main() -> int:
    parser = argparse.ArgumentParser(description="Station HUD — local hardware & API quota monitor")
    parser.add_argument("--disable-compositing", action="store_true", help="Disable WebKitGTK compositing mode")
    parser.add_argument("--reset-window", action="store_true", help="Ignore saved window position and center on primary monitor")
    parser.add_argument("--devtools", action="store_true", help="Enable WebKit Inspector and context menu")
    parser.add_argument("--config", type=Path, default=None, help="Path to config.json")
    args = parser.parse_args()

    if args.disable_compositing:
        os.environ["WEBKIT_DISABLE_COMPOSITING_MODE"] = "1"

    from backend.window import StationHudApp

    cfg = load_config(args.config)
    app = StationHudApp(
        config=cfg,
        ui_dir=PROJECT_ROOT / "ui",
        reset_window=args.reset_window,
        devtools=args.devtools,
    )
    return int(app.run([]))


if __name__ == "__main__":
    raise SystemExit(main())
