"""Read-only, loopback-only dashboard server."""

from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Dict, Type
from urllib.parse import urlparse, urlsplit

from .storage import Workspace


class SecurityError(ValueError):
    """Raised for an unsafe dashboard binding."""


def validate_bind_host(host: str) -> str:
    if host not in {"127.0.0.1", "localhost", "::1"}:
        raise SecurityError("dashboard must bind to a loopback host")
    return host


def validate_host_header(value: str) -> str:
    if not value or any(character in value for character in "\r\n\\"):
        raise SecurityError("dashboard requires a valid loopback Host header")
    try:
        parsed = urlsplit("//" + value)
        hostname = parsed.hostname
        parsed.port
    except ValueError as exc:
        raise SecurityError("dashboard requires a valid loopback Host header") from exc
    if parsed.username is not None or parsed.password is not None:
        raise SecurityError("dashboard Host header cannot contain credentials")
    if hostname not in {"127.0.0.1", "localhost", "::1"}:
        raise SecurityError("dashboard Host header must identify loopback")
    return hostname


def build_handler(workspace_root: Path) -> Type[BaseHTTPRequestHandler]:
    workspace = Workspace(workspace_root)
    assets = Path(__file__).with_name("web_assets")

    class DashboardHandler(BaseHTTPRequestHandler):
        security_headers: Dict[str, str] = {
            "Content-Security-Policy": "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'",
            "X-Content-Type-Options": "nosniff",
            "Referrer-Policy": "no-referrer",
            "X-Frame-Options": "DENY",
            "Cache-Control": "no-store",
            "Cross-Origin-Resource-Policy": "same-origin",
        }

        def do_GET(self) -> None:
            try:
                validate_host_header(self.headers.get("Host", ""))
            except SecurityError:
                self.send_error(421, "loopback Host required")
                return
            route = urlparse(self.path).path
            if route == "/api/state":
                self._json(workspace.load_state() or {})
                return
            if route == "/api/task":
                self._json(workspace.load_task() or {})
                return
            if route == "/api/ledger":
                self._json({"events": workspace.read_events(limit=100, newest_first=True)})
                return
            mapping = {
                "/": ("index.html", "text/html; charset=utf-8"),
                "/app.css": ("app.css", "text/css; charset=utf-8"),
                "/app.js": ("app.js", "text/javascript; charset=utf-8"),
            }
            asset = mapping.get(route)
            if asset is None:
                self.send_error(404)
                return
            payload = (assets / asset[0]).read_bytes()
            self._send(200, asset[1], payload)

        def _json(self, payload: object) -> None:
            body = json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")
            self._send(200, "application/json; charset=utf-8", body)

        def _send(self, status: int, content_type: str, body: bytes) -> None:
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def end_headers(self) -> None:
            for key, value in self.security_headers.items():
                self.send_header(key, value)
            super().end_headers()

        def log_message(self, fmt: str, *args: object) -> None:
            return

    return DashboardHandler


def serve(workspace_root: Path, host: str = "127.0.0.1", port: int = 8765) -> None:
    validate_bind_host(host)
    if port < 1 or port > 65535:
        raise SecurityError("port must be between 1 and 65535")
    server = ThreadingHTTPServer((host, port), build_handler(workspace_root))
    print("Longtask Studio: http://%s:%d" % (host, port), flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
