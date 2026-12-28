import unittest
from pathlib import Path


class TestUiContract(unittest.TestCase):
    def test_ui_files_exist_and_reference_expected_endpoints_and_sections(self):
        ui = Path("ui")
        html = (ui / "index.html").read_text(encoding="utf-8")
        css = (ui / "style.css").read_text(encoding="utf-8")
        js = (ui / "app.js").read_text(encoding="utf-8")

        for marker in ("card-host", "card-cpu", "card-gpu", "card-memory", "card-storage", "card-quota", "btn-refresh"):
            self.assertIn(marker, html)
        for color in ("#0B0D10", "#12151B", "#E6B86A", "#E05A4F"):
            self.assertIn(color.lower(), css.lower())
        self.assertIn("tabular-nums", css)
        self.assertIn("/api/snapshot", js)
        self.assertIn("/api/refresh", js)
        self.assertIn("reset_at", js)
        self.assertIn("overflow-y: auto", css)
        self.assertIn("@media (max-width: 980px)", css)
        self.assertNotIn("${d.label} (${d.mount})", js)
