import platform
import socket
import subprocess
import time
from pathlib import Path

import psutil


def _read_os_pretty_name() -> str:
    try:
        for line in Path("/etc/os-release").read_text(encoding="utf-8").splitlines():
            if line.startswith("PRETTY_NAME="):
                return line.split("=", 1)[1].strip().strip('"')
    except OSError:
        pass
    return platform.platform()


def _check_ssh_active() -> bool:
    for unit in ("ssh", "sshd", "ssh.socket"):
        try:
            proc = subprocess.run(
                ["systemctl", "is-active", unit],
                capture_output=True,
                text=True,
                timeout=1.0,
                check=False,
            )
            if proc.returncode == 0 and proc.stdout.strip() == "active":
                return True
        except (OSError, subprocess.SubprocessError):
            break
    try:
        return any(p.info.get("name") == "sshd" for p in psutil.process_iter(["name"]))
    except Exception:
        return False


def collect_host_static() -> dict:
    return {
        "name": socket.gethostname(),
        "os": _read_os_pretty_name(),
        "kernel": platform.release().split("-")[0],
        "ssh_active": _check_ssh_active(),
    }


def collect_uptime_s() -> int:
    try:
        return max(0, int(time.time() - psutil.boot_time()))
    except Exception:
        return 0
