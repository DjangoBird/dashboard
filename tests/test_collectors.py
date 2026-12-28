import unittest
from types import SimpleNamespace
from unittest.mock import patch

from backend.collectors.cpu import CpuCollector, read_cpu_temp_c
from backend.collectors.gpu import collect_gpu, parse_nvidia_smi_line
from backend.collectors.host import collect_host_static, collect_uptime_s
from backend.collectors.memory import collect_memory
from backend.collectors.storage import collect_storage


class TestHardwareCollectors(unittest.TestCase):
    def test_gpu_handles_na_power_limit(self):
        parsed = parse_nvidia_smi_line(
            "NVIDIA GeForce RTX 4050 Laptop GPU, 12, 466, 6141, 3.03, [N/A], 41"
        )
        self.assertTrue(parsed["available"])
        self.assertEqual(parsed["model"], "RTX 4050 Laptop GPU")
        self.assertEqual(parsed["percent"], 12.0)
        self.assertEqual(parsed["vram_used_mb"], 466.0)
        self.assertEqual(parsed["vram_total_mb"], 6141.0)
        self.assertEqual(parsed["power_w"], 3.03)
        self.assertIsNone(parsed["power_limit_w"])
        self.assertEqual(parsed["temp_c"], 41.0)

    def test_gpu_degrades_cleanly_when_nvidia_smi_missing_and_no_drm(self):
        with patch("backend.collectors.gpu.shutil.which", return_value=None), \
             patch("backend.collectors.gpu._collect_drm_gpu", return_value=None):
            res = collect_gpu()
            self.assertFalse(res["available"])
            self.assertIsNone(res["model"])

    def test_cpu_temp_prefers_coretemp_package_and_handles_missing(self):
        fake_temps = {
            "nvme": [SimpleNamespace(label="Composite", current=39.0)],
            "coretemp": [
                SimpleNamespace(label="Core 0", current=48.0),
                SimpleNamespace(label="Package id 0", current=56.0),
            ],
        }
        with patch("backend.collectors.cpu.psutil.sensors_temperatures", return_value=fake_temps):
            self.assertEqual(read_cpu_temp_c(), 56.0)
        with patch("backend.collectors.cpu.psutil.sensors_temperatures", return_value={}), \
             patch("backend.collectors.cpu._read_sysfs_cpu_temp_c", return_value=None):
            self.assertIsNone(read_cpu_temp_c())

    def test_cpu_collector_ring_buffer_avg_and_peak(self):
        collector = CpuCollector(window_size=3)
        samples = iter([10.0, 20.0, 30.0, 40.0])
        with patch("backend.collectors.cpu.psutil.cpu_percent", side_effect=lambda interval=None: next(samples)), \
             patch("backend.collectors.cpu.read_cpu_temp_c", return_value=55.0), \
             patch("backend.collectors.cpu.psutil.pids", return_value=[1, 2, 3]):
            for _ in range(4):
                snap = collector.collect()
        self.assertEqual(snap["history_60s"], [20.0, 30.0, 40.0])
        self.assertEqual(snap["avg_1m"], 30.0)
        self.assertEqual(snap["peak_1m"], 40.0)
        self.assertEqual(snap["temp_c"], 55.0)
        self.assertEqual(snap["processes"], 3)

    def test_storage_filters_efivarfs_boot_efi_and_dedups_devices(self):
        parts = [
            SimpleNamespace(device="/dev/nvme1n1p3", mountpoint="/", fstype="ext4"),
            SimpleNamespace(device="/dev/nvme1n1p3", mountpoint="/var/snap/dup", fstype="ext4"),
            SimpleNamespace(device="efivarfs", mountpoint="/sys/firmware/efi/efivars", fstype="efivarfs"),
            SimpleNamespace(device="/dev/nvme1n1p4", mountpoint="/boot/efi", fstype="vfat"),
            SimpleNamespace(device="/dev/nvme1n1p2", mountpoint="/media/django/新加卷", fstype="ntfs3"),
        ]
        usage = SimpleNamespace(percent=31.0, free=130 * (1024**3), total=195 * (1024**3))
        with patch("backend.collectors.storage.psutil.disk_partitions", return_value=parts), \
             patch("backend.collectors.storage.psutil.disk_usage", return_value=usage):
            disks = collect_storage()
        self.assertEqual([d["mount"] for d in disks], ["/", "/media/django/新加卷"])
        self.assertEqual([d["label"] for d in disks], ["ROOT", "新加卷"])

    def test_host_detects_ubuntu_ssh_socket_activation(self):
        def fake_run(cmd, **_kwargs):
            if cmd == ["systemctl", "is-active", "ssh.socket"]:
                return SimpleNamespace(returncode=0, stdout="active\n")
            return SimpleNamespace(returncode=3, stdout="inactive\n")

        with patch("backend.collectors.host.subprocess.run", side_effect=fake_run), \
             patch("backend.collectors.host.psutil.process_iter", return_value=[]):
            self.assertTrue(collect_host_static()["ssh_active"])

    def test_live_host_memory_storage_smoke(self):
        host = collect_host_static()
        self.assertTrue(host["name"])
        self.assertGreaterEqual(collect_uptime_s(), 0)
        mem = collect_memory()
        self.assertGreater(mem["total_gib"], 0)
        mounts = [d["mount"] for d in collect_storage()]
        self.assertIn("/", mounts)
        self.assertNotIn("/sys/firmware/efi/efivars", mounts)
