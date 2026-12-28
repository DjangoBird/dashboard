import json
import tempfile
import unittest
from pathlib import Path

from backend.config import DEFAULT_CONFIG, load_config
from backend.state import (
    MonitorRect,
    WindowGeometry,
    load_window_state,
    resolve_window_geometry,
    save_window_state,
)


class TestConfigAndState(unittest.TestCase):
    def test_load_config_defaults_and_override(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = Path(tmp) / "config.json"
            cfg_path.write_text(json.dumps({"intervals": {"fast_s": 2.0}}), encoding="utf-8")
            cfg = load_config(cfg_path)
            self.assertEqual(cfg["intervals"]["fast_s"], 2.0)
            self.assertEqual(cfg["intervals"]["quota_s"], DEFAULT_CONFIG["intervals"]["quota_s"])
            self.assertEqual(cfg["window"]["default_width"], 1120)

    def test_load_config_handles_corrupt_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = Path(tmp) / "config.json"
            cfg_path.write_text("{broken json", encoding="utf-8")
            cfg = load_config(cfg_path)
            self.assertEqual(cfg["intervals"]["fast_s"], DEFAULT_CONFIG["intervals"]["fast_s"])

    def test_load_config_sanitizes_null_sections_and_wrong_types(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = Path(tmp) / "config.json"
            cfg_path.write_text(json.dumps({
                "intervals": {"fast_s": "abc", "quota_s": None},
                "window": None,
                "network": {"exclude_interfaces": "not-a-list", "ip_timeout_s": "bad"},
                "gpu": {"power_ref_limit_w": "bad"},
                "quota": {"providers": None},
            }), encoding="utf-8")
            cfg = load_config(cfg_path)
            self.assertEqual(cfg["intervals"]["fast_s"], DEFAULT_CONFIG["intervals"]["fast_s"])
            self.assertEqual(cfg["intervals"]["quota_s"], DEFAULT_CONFIG["intervals"]["quota_s"])
            self.assertEqual(cfg["window"]["default_width"], 1120)
            self.assertIsInstance(cfg["network"]["exclude_interfaces"], list)
            self.assertEqual(cfg["network"]["ip_timeout_s"], DEFAULT_CONFIG["network"]["ip_timeout_s"])
            self.assertIsNone(cfg["gpu"]["power_ref_limit_w"])
            self.assertIsInstance(cfg["quota"]["providers"], list)

    def test_window_state_roundtrip_and_corrupt_fallback(self):
        with tempfile.TemporaryDirectory() as tmp:
            state_path = Path(tmp) / "window-state.json"
            geom = WindowGeometry(x=2700, y=120, width=1160, height=720)
            save_window_state(geom, state_path)
            self.assertEqual(load_window_state(state_path), geom)
            state_path.write_text("not-json", encoding="utf-8")
            self.assertIsNone(load_window_state(state_path))

    def test_resolve_window_geometry_restores_external_monitor(self):
        monitors = [
            MonitorRect(0, 0, 2560, 1600, is_primary=True),
            MonitorRect(2560, 0, 2560, 1440, is_primary=False),
        ]
        saved = WindowGeometry(x=2700, y=100, width=1120, height=700)
        resolved = resolve_window_geometry(saved, monitors)
        self.assertEqual(resolved, saved)

    def test_resolve_window_geometry_falls_back_when_monitor_unplugged(self):
        monitors = [MonitorRect(0, 0, 2560, 1600, is_primary=True)]
        saved = WindowGeometry(x=2700, y=100, width=1120, height=700)
        resolved = resolve_window_geometry(saved, monitors)
        self.assertEqual(resolved, WindowGeometry(x=720, y=450, width=1120, height=700))

    def test_resolve_window_geometry_clamps_oversized_window(self):
        monitors = [MonitorRect(0, 0, 1280, 720, is_primary=True)]
        saved = WindowGeometry(x=10, y=10, width=2000, height=1200)
        resolved = resolve_window_geometry(saved, monitors)
        self.assertLessEqual(resolved.width, 1280)
        self.assertLessEqual(resolved.height, 720)
        self.assertGreaterEqual(resolved.x, 0)
        self.assertGreaterEqual(resolved.y, 0)
