from pathlib import Path

import psutil

_GIB = 1024**3

EXCLUDED_FSTYPES = {
    "tmpfs", "devtmpfs", "squashfs", "overlay", "proc", "sysfs",
    "cgroup", "cgroup2", "autofs", "fuse.portal", "efivarfs",
    "tracefs", "debugfs", "pstore", "securityfs", "ramfs",
    "mqueue", "hugetlbfs", "rpc_pipefs", "nsfs",
}
EXCLUDED_MOUNT_PREFIXES = ("/snap/", "/run/", "/sys/", "/proc/", "/dev/")
EXCLUDED_EXACT_MOUNTS = {"/boot/efi"}


def collect_storage(
    extra_exclude_fstypes: list[str] | None = None,
    extra_exclude_mounts: list[str] | None = None,
) -> list[dict]:
    excl_fs = EXCLUDED_FSTYPES | set(extra_exclude_fstypes or [])
    excl_mounts = EXCLUDED_EXACT_MOUNTS | set(extra_exclude_mounts or [])
    by_device: dict[str, str] = {}

    try:
        partitions = psutil.disk_partitions(all=False)
    except Exception:
        return []

    for part in partitions:
        mp = part.mountpoint
        if part.fstype in excl_fs or mp in excl_mounts:
            continue
        if any(mp.startswith(prefix) for prefix in EXCLUDED_MOUNT_PREFIXES):
            continue
        prev = by_device.get(part.device)
        if prev is None or len(mp) < len(prev):
            by_device[part.device] = mp

    results: list[dict] = []
    for mp in sorted(by_device.values(), key=lambda m: (m != "/", m)):
        try:
            usage = psutil.disk_usage(mp)
        except OSError:
            continue
        if usage.total <= 0:
            continue
        label = "ROOT" if mp == "/" else (Path(mp).name or mp)
        results.append({
            "mount": mp,
            "label": label,
            "percent": round(float(usage.percent), 1),
            "free_gib": round(usage.free / _GIB, 1),
            "total_gib": round(usage.total / _GIB, 1),
        })
    return results
