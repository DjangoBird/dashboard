import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from backend.config import DEFAULT_CONFIG
from backend.state import MonitorRect, WindowGeometry
from backend.window import StationHudApp, _get_live_monitors


class TestWindowLifecycle(unittest.TestCase):
    def test_get_live_monitors_uses_workarea(self):
        workarea = SimpleNamespace(x=0, y=32, width=2560, height=1568)
        mon = MagicMock()
        mon.get_workarea.return_value = workarea
        mon.is_primary.return_value = True
        display = MagicMock()
        display.get_n_monitors.return_value = 1
        display.get_monitor.return_value = mon
        with patch("backend.window.Gdk.Display.get_default", return_value=display):
            rects = _get_live_monitors()
        mon.get_workarea.assert_called_once()
        self.assertEqual(rects, [MonitorRect(0, 32, 2560, 1568, is_primary=True)])

    def test_close_and_shutdown_do_not_overwrite_with_destroyed_window(self):
        app = StationHudApp(DEFAULT_CONFIG, ui_dir=MagicMock())
        fake_win = MagicMock()
        fake_win.get_realized.return_value = True
        fake_win.get_position.return_value = (2700, 100)
        fake_win.get_size.return_value = (1120, 700)
        app._window = fake_win
        app._save_timer_id = 42

        saved = []
        with patch("backend.window.GLib.source_remove") as mock_rm, \
             patch("backend.window.save_window_state", side_effect=saved.append):
            app._on_delete(fake_win, None)
            mock_rm.assert_called_once_with(42)
            self.assertEqual(saved, [WindowGeometry(2700, 100, 1120, 700)])

            # Simulate GTK destroying the window (unrealized, bogus 0,0) before do_shutdown
            fake_win.get_realized.return_value = False
            fake_win.get_position.return_value = (0, 0)
            app._on_destroy(fake_win)
            app._flush_window_state()
            self.assertEqual(len(saved), 1)
