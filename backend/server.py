from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
from pathlib import Path
import threading
import urllib.parse


class LocalHudServer:
    def __init__(self, service, ui_dir: Path) -> None:
        self._service = service
        self._ui_dir = ui_dir.resolve()
        self._httpd: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None
        self.url: str = ""

    def start(self) -> str:
        service = self._service
        ui_dir = self._ui_dir

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format, *args) -> None:  # noqa: A002
                return

            def _send_bytes(self, code: int, body: bytes, ctype: str, no_store: bool = False) -> None:
                self.send_response(code)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                if no_store:
                    self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self) -> None:
                path = urllib.parse.urlsplit(self.path).path
                if path == "/api/snapshot":
                    payload = json.dumps(service.get_snapshot(), ensure_ascii=False).encode("utf-8")
                    self._send_bytes(200, payload, "application/json; charset=utf-8", no_store=True)
                    return

                rel = urllib.parse.unquote(path.lstrip("/")) or "index.html"
                candidate = (ui_dir / rel).resolve()
                try:
                    candidate.relative_to(ui_dir)
                except ValueError:
                    self._send_bytes(403, b"Forbidden", "text/plain; charset=utf-8")
                    return
                if not candidate.is_file():
                    self._send_bytes(404, b"Not Found", "text/plain; charset=utf-8")
                    return
                ctype, _ = mimetypes.guess_type(str(candidate))
                self._send_bytes(200, candidate.read_bytes(), f"{ctype or 'application/octet-stream'}; charset=utf-8")

            def do_POST(self) -> None:
                path = urllib.parse.urlsplit(self.path).path
                if path == "/api/refresh":
                    scheduled = bool(service.trigger_refresh())
                    body = json.dumps({"scheduled": scheduled}).encode("utf-8")
                    self._send_bytes(202, body, "application/json; charset=utf-8", no_store=True)
                    return
                self._send_bytes(404, b"Not Found", "text/plain; charset=utf-8")

        self._httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        port = self._httpd.server_address[1]
        self.url = f"http://127.0.0.1:{port}"
        self._thread = threading.Thread(target=self._httpd.serve_forever, name="hud-http", daemon=True)
        self._thread.start()
        return self.url

    def stop(self) -> None:
        if self._httpd is not None:
            self._httpd.shutdown()
            self._httpd.server_close()
            self._httpd = None
        if self._thread is not None:
            self._thread.join(timeout=1.0)
            self._thread = None
