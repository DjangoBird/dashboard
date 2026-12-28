import json
import tempfile
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest.mock import patch

from backend.config import DEFAULT_CONFIG
from backend.server import LocalHudServer
from backend.service import TelemetryService


class TestServiceAndServer(unittest.TestCase):
    def test_slow_quota_never_blocks_fast_snapshot(self):
        cfg = json.loads(json.dumps(DEFAULT_CONFIG))
        cfg["intervals"] = {"fast_s": 0.05, "medium_s": 60.0, "quota_s": 60.0, "net_ip_s": 60.0}

        class SlowRegistry:
            def __init__(self):
                self.calls = 0

            def collect_all(self):
                self.calls += 1
                time.sleep(0.4)
                return [{"id": "antigravity", "name": "ANTIGRAVITY", "status": "ok", "groups": []}]

        reg = SlowRegistry()
        with patch("backend.service.collect_gpu", side_effect=lambda: (time.sleep(0.35), {"available": False, "model": None, "percent": None, "vram_used_mb": None, "vram_total_mb": None, "power_w": None, "power_limit_w": None, "temp_c": None})[1]), \
             patch("backend.service.collect_public_ips", return_value={"direct_ip": "203.0.113.10", "proxy_ip": "198.51.100.25", "ip_updated_at": 1.0}):
            svc = TelemetryService(cfg, quota_registry=reg, refresh_debounce_s=3.0)
            self.assertEqual(svc.get_snapshot()["cpu"]["history_60s"], [])
            t0 = time.monotonic()
            svc.start()
            try:
                self.assertLess(time.monotonic() - t0, 0.2)
                time.sleep(0.28)
                snap = svc.get_snapshot()
                self.assertIn("cpu", snap)
                self.assertIn("network", snap)
                self.assertIn("quotas", snap)
                self.assertGreaterEqual(len(snap["cpu"]["history_60s"]), 2)
                self.assertLess(snap["data_age_s"], 0.25)
                self.assertEqual(reg.calls, 1)
            finally:
                svc.stop()

    def test_trigger_refresh_debounces_burst_calls(self):
        cfg = json.loads(json.dumps(DEFAULT_CONFIG))
        cfg["intervals"] = {"fast_s": 5.0, "medium_s": 60.0, "quota_s": 60.0, "net_ip_s": 60.0}

        class CountingRegistry:
            def __init__(self):
                self.calls = 0

            def collect_all(self):
                self.calls += 1
                return []

        reg = CountingRegistry()
        with patch("backend.service.collect_gpu", return_value={"available": False}), \
             patch("backend.service.collect_public_ips", return_value={"direct_ip": None, "proxy_ip": None, "ip_updated_at": 1.0}):
            svc = TelemetryService(cfg, quota_registry=reg, refresh_debounce_s=0.15)
            svc.start()
            try:
                time.sleep(0.08)
                before = reg.calls
                self.assertTrue(svc.trigger_refresh())
                self.assertFalse(svc.trigger_refresh())
                time.sleep(0.06)
                self.assertEqual(reg.calls, before + 1)
                time.sleep(0.15)
                self.assertTrue(svc.trigger_refresh())
            finally:
                svc.stop()

    def test_http_server_serves_snapshot_refresh_and_blocks_traversal(self):
        with tempfile.TemporaryDirectory() as tmp:
            ui_dir = Path(tmp)
            (ui_dir / "index.html").write_text("<h1>HUD</h1>", encoding="utf-8")

            class StubService:
                def __init__(self):
                    self.refreshed = 0

                def get_snapshot(self):
                    return {"timestamp": 1.0, "data_age_s": 0.1, "quotas": []}

                def trigger_refresh(self):
                    self.refreshed += 1
                    return True

            stub = StubService()
            srv = LocalHudServer(stub, ui_dir)
            base_url = srv.start()
            try:
                with urllib.request.urlopen(f"{base_url}/") as r:
                    self.assertEqual(r.status, 200)
                    self.assertIn("HUD", r.read().decode("utf-8"))
                with urllib.request.urlopen(f"{base_url}/api/snapshot") as r:
                    data = json.loads(r.read().decode("utf-8"))
                    self.assertEqual(data["data_age_s"], 0.1)
                req = urllib.request.Request(f"{base_url}/api/refresh", method="POST", data=b"")
                with urllib.request.urlopen(req) as r:
                    self.assertEqual(r.status, 202)
                self.assertEqual(stub.refreshed, 1)
                for bad_path in ("/../etc/passwd", "/%2e%2e/etc/passwd"):
                    with self.assertRaises(urllib.error.HTTPError) as ctx:
                        urllib.request.urlopen(f"{base_url}{bad_path}")
                    self.assertIn(ctx.exception.code, (400, 403, 404))
            finally:
                srv.stop()
