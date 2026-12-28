from pathlib import Path
import signal

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("WebKit2", "4.1")
from gi.repository import Gdk, Gio, GLib, Gtk, WebKit2  # noqa: E402

from backend.server import LocalHudServer  # noqa: E402
from backend.service import TelemetryService  # noqa: E402
from backend.state import (  # noqa: E402
    MonitorRect,
    WindowGeometry,
    load_window_state,
    resolve_window_geometry,
    save_window_state,
)


def _get_live_monitors() -> list[MonitorRect]:
    display = Gdk.Display.get_default()
    if display is None:
        return []
    monitors: list[MonitorRect] = []
    for idx in range(display.get_n_monitors()):
        mon = display.get_monitor(idx)
        geo = mon.get_workarea()
        monitors.append(MonitorRect(
            x=int(geo.x),
            y=int(geo.y),
            width=int(geo.width),
            height=int(geo.height),
            is_primary=bool(mon.is_primary()),
        ))
    return monitors


class StationHudApp(Gtk.Application):
    def __init__(
        self,
        config: dict,
        ui_dir: Path,
        reset_window: bool = False,
        devtools: bool = False,
    ) -> None:
        super().__init__(
            application_id="local.station.hud",
            flags=Gio.ApplicationFlags.FLAGS_NONE,
        )
        self._cfg = config
        self._ui_dir = ui_dir
        self._reset_window = reset_window
        self._devtools = devtools
        self._service: TelemetryService | None = None
        self._server: LocalHudServer | None = None
        self._window: Gtk.ApplicationWindow | None = None
        self._save_timer_id: int | None = None

    def do_startup(self) -> None:
        Gtk.Application.do_startup(self)
        settings = Gtk.Settings.get_default()
        if settings is not None:
            settings.set_property("gtk-application-prefer-dark-theme", True)
        self._service = TelemetryService(self._cfg)
        self._service.start()
        self._server = LocalHudServer(self._service, self._ui_dir)
        self._server.start()
        GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGINT, self._on_sigint)

    def _on_sigint(self) -> bool:
        self.quit()
        return GLib.SOURCE_REMOVE

    def do_activate(self) -> None:
        if self._window is not None:
            self._window.present()
            return

        win_cfg = self._cfg.get("window", {})
        default_w = int(win_cfg.get("default_width", 1120))
        default_h = int(win_cfg.get("default_height", 700))
        min_w = int(win_cfg.get("min_width", 900))
        min_h = int(win_cfg.get("min_height", 580))

        saved = None if self._reset_window else load_window_state()
        geom = resolve_window_geometry(
            saved=saved,
            monitors=_get_live_monitors(),
            default_width=default_w,
            default_height=default_h,
            min_width=min_w,
            min_height=min_h,
        )

        win = Gtk.ApplicationWindow(application=self, title="STATION HUD")
        win.set_size_request(min(min_w, geom.width), min(min_h, geom.height))
        win.set_default_size(geom.width, geom.height)
        win.move(geom.x, geom.y)

        webview = WebKit2.WebView()
        bg = Gdk.RGBA(11 / 255.0, 13 / 255.0, 16 / 255.0, 1.0)
        webview.set_background_color(bg)
        wk_settings = webview.get_settings()
        wk_settings.set_property("enable-developer-extras", self._devtools)
        if not self._devtools:
            webview.connect("context-menu", lambda *_args: True)

        if self._server is not None:
            webview.load_uri(self._server.url)

        win.add(webview)
        win.connect("configure-event", self._on_configure)
        win.connect("delete-event", self._on_delete)
        win.connect("destroy", self._on_destroy)
        win.show_all()
        self._window = win

    def _cancel_save_timer(self) -> None:
        if self._save_timer_id is not None:
            GLib.source_remove(self._save_timer_id)
            self._save_timer_id = None

    def _on_configure(self, _win, _event) -> bool:
        self._cancel_save_timer()
        self._save_timer_id = GLib.timeout_add(500, self._flush_window_state)
        return False

    def _on_delete(self, _win, _event) -> bool:
        self._cancel_save_timer()
        self._flush_window_state()
        return False

    def _on_destroy(self, _win) -> None:
        self._cancel_save_timer()
        self._window = None

    def _flush_window_state(self) -> bool:
        self._save_timer_id = None
        if self._window is None or not self._window.get_realized():
            return GLib.SOURCE_REMOVE
        try:
            x, y = self._window.get_position()
            w, h = self._window.get_size()
            if w > 0 and h > 0:
                save_window_state(WindowGeometry(x=int(x), y=int(y), width=int(w), height=int(h)))
        except Exception:
            pass
        return GLib.SOURCE_REMOVE

    def do_shutdown(self) -> None:
        self._cancel_save_timer()
        self._flush_window_state()
        if self._server is not None:
            self._server.stop()
            self._server = None
        if self._service is not None:
            self._service.stop()
            self._service = None
        Gtk.Application.do_shutdown(self)
