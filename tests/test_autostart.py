import tempfile
import unittest
from pathlib import Path

from scripts.install_autostart import install_autostart, uninstall_autostart


class TestAutostartInstaller(unittest.TestCase):
    def test_install_and_uninstall_desktop_entry(self):
        with tempfile.TemporaryDirectory() as tmp:
            autostart_dir = Path(tmp) / "autostart"
            py_exe = Path("/home/django/dashboard/.venv/bin/python")
            main_py = Path("/home/django/dashboard/main.py")

            desktop_path = install_autostart(autostart_dir, py_exe, main_py, delay_s=3)
            self.assertTrue(desktop_path.exists())
            content = desktop_path.read_text(encoding="utf-8")
            self.assertIn("[Desktop Entry]", content)
            self.assertIn(f"Exec={py_exe} {main_py}", content)
            self.assertIn("X-GNOME-Autostart-Delay=3", content)
            self.assertIn("X-GNOME-Autostart-enabled=true", content)

            self.assertTrue(uninstall_autostart(autostart_dir))
            self.assertFalse(desktop_path.exists())
            self.assertFalse(uninstall_autostart(autostart_dir))
