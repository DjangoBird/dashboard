import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from backend.collectors.quota.antigravity import AntigravityProvider, resolve_binary
from backend.collectors.quota.base import QuotaProvider
from backend.collectors.quota.generic import FileQuotaProvider
from backend.collectors.quota.registry import QuotaRegistry


SAMPLE_AGY_JSON = {
    "status": "SUCCESS",
    "command": {
        "name": "usage",
        "data": {
            "groups": [
                {
                    "name": "Gemini Models",
                    "buckets": [
                        {
                            "id": "gemini-weekly",
                            "window": "weekly",
                            "remaining_fraction": 0.9954,
                            "reset_time": "2026-12-28T13:22:30Z",
                        },
                        {
                            "id": "gemini-5h",
                            "window": "5h",
                            "remaining_fraction": 0.9817,
                            "reset_time": "2026-12-28T17:33:56Z",
                        },
                    ],
                },
                {
                    "name": "Claude and GPT models",
                    "buckets": [
                        {"id": "3p-weekly", "window": "weekly", "remaining_fraction": 1},
                        {"id": "3p-5h", "window": "5h", "remaining_fraction": 1},
                    ],
                },
            ]
        },
    },
}


class DummyProvider(QuotaProvider):
    provider_id = "custom_api"
    display_name = "CUSTOM API"

    def collect(self) -> dict:
        return {
            "id": self.provider_id,
            "name": self.display_name,
            "source": "custom",
            "status": "ok",
            "error": None,
            "updated_at": 1000.0,
            "groups": [
                {
                    "name": "DEFAULT",
                    "buckets": [
                        {"window": "monthly", "label": "30D", "percent": 75.0, "reset_at": None}
                    ],
                }
            ],
        }


class TestQuotaFramework(unittest.TestCase):
    def test_antigravity_parses_5h_and_weekly_buckets(self):
        proc = SimpleNamespace(returncode=0, stdout=json.dumps(SAMPLE_AGY_JSON), stderr="")
        provider = AntigravityProvider()
        with patch("backend.collectors.quota.antigravity.resolve_binary", return_value="/home/django/.local/bin/agy"), \
             patch("backend.collectors.quota.antigravity.subprocess.run", return_value=proc):
            snap = provider.collect()
        self.assertEqual(snap["status"], "ok")
        self.assertEqual([g["name"] for g in snap["groups"]], ["GEMINI", "CLAUDE / GPT"])
        gemini_buckets = snap["groups"][0]["buckets"]
        self.assertEqual([b["label"] for b in gemini_buckets], ["5H", "7D"])
        self.assertAlmostEqual(gemini_buckets[0]["percent"], 98.2, places=1)
        self.assertEqual(gemini_buckets[0]["reset_at"], "2026-12-28T17:33:56Z")
        self.assertIsNone(snap["groups"][1]["buckets"][0]["reset_at"])

    def test_antigravity_finds_agy_under_minimal_autostart_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            local_bin = home / ".local" / "bin"
            local_bin.mkdir(parents=True)
            fake_agy = local_bin / "agy"
            fake_agy.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
            fake_agy.chmod(0o755)
            found = resolve_binary("agy", env_path="/usr/bin:/bin", home=home)
            self.assertEqual(found, str(fake_agy))

    def test_antigravity_degrades_when_missing_or_error(self):
        provider = AntigravityProvider()
        with patch("backend.collectors.quota.antigravity.resolve_binary", return_value=None):
            snap = provider.collect()
        self.assertEqual(snap["status"], "offline")
        self.assertEqual(snap["groups"], [])

    def test_registry_supports_file_provider_and_custom_plugin(self):
        with tempfile.TemporaryDirectory() as tmp:
            json_path = Path(tmp) / "quota.json"
            json_path.write_text(
                json.dumps({
                    "groups": [
                        {
                            "name": "API",
                            "buckets": [
                                {"window": "5h", "label": "5H", "percent": 50.0, "reset_at": None}
                            ],
                        }
                    ]
                }),
                encoding="utf-8",
            )
            reg = QuotaRegistry.from_config([
                {"type": "file", "id": "local", "name": "LOCAL", "path": str(json_path)}
            ])
            reg.register(DummyProvider())
            results = reg.collect_all()
        self.assertEqual([r["id"] for r in results], ["local", "custom_api"])
        self.assertEqual(results[0]["status"], "ok")
        self.assertEqual(results[1]["groups"][0]["buckets"][0]["percent"], 75.0)
