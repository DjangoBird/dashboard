import argparse
from pathlib import Path

DESKTOP_FILENAME = "station-hud.desktop"
DEFAULT_AUTOSTART_DIR = Path.home() / ".config" / "autostart"
PROJECT_ROOT = Path(__file__).resolve().parent.parent


def install_autostart(
    autostart_dir: Path,
    python_exe: Path,
    main_script: Path,
    delay_s: int = 3,
) -> Path:
    autostart_dir.mkdir(parents=True, exist_ok=True)
    desktop_path = autostart_dir / DESKTOP_FILENAME
    content = (
        "[Desktop Entry]\n"
        "Type=Application\n"
        "Name=Station HUD\n"
        "Comment=Local hardware and API quota monitor\n"
        f"Exec={python_exe} {main_script}\n"
        "Terminal=false\n"
        "X-GNOME-Autostart-enabled=true\n"
        f"X-GNOME-Autostart-Delay={int(delay_s)}\n"
        "StartupNotify=false\n"
    )
    desktop_path.write_text(content, encoding="utf-8")
    return desktop_path


def uninstall_autostart(autostart_dir: Path) -> bool:
    desktop_path = autostart_dir / DESKTOP_FILENAME
    if desktop_path.exists():
        desktop_path.unlink()
        return True
    return False


def main() -> int:
    parser = argparse.ArgumentParser(description="Install or remove Station HUD XDG autostart entry.")
    parser.add_argument("--uninstall", action="store_true", help="Remove autostart entry")
    parser.add_argument("--autostart-dir", type=Path, default=DEFAULT_AUTOSTART_DIR)
    parser.add_argument("--delay", type=int, default=3)
    args = parser.parse_args()

    if args.uninstall:
        removed = uninstall_autostart(args.autostart_dir)
        print("Removed autostart entry." if removed else "No autostart entry found.")
        return 0

    python_exe = PROJECT_ROOT / ".venv" / "bin" / "python"
    main_script = PROJECT_ROOT / "main.py"
    path = install_autostart(args.autostart_dir, python_exe, main_script, delay_s=args.delay)
    print(f"Installed autostart entry: {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
