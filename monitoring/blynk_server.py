"""Local proxy & static server for FireGuard LoRa Monitoring (Blynk Cloud mode).

Shares Blynk Cloud client and mapping logic with the Vercel serverless functions
in api/_shared/blynk_core.py, while serving monitoring/ static files locally.
"""

from __future__ import annotations

import argparse
import functools
import http.server
import json
import posixpath
import socketserver
import sys
import urllib.parse
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent
REPO_ROOT = BASE_DIR.parent
API_DIR = REPO_ROOT / "api"
if str(API_DIR) not in sys.path:
    sys.path.insert(0, str(API_DIR))

from _shared.blynk_core import (  # noqa: E402
    build_config_response,
    build_telemetry_response,
    is_token_configured,
    load_config,
    mask_token,
    normalize_pin,
    sanitize_server,
    save_local_config,
    send_json_response,
    map_telemetry,
)

CONFIG_LOCAL_PATH = BASE_DIR / "blynk-config.local.json"

BLOCKED_STATIC_PATHS = {
    "/blynk-config.json",
    "/blynk-config.local.json",
    "/blynk_server.py",
    "/.gitignore",
}


class BlynkDashboardHandler(http.server.SimpleHTTPRequestHandler):
    """HTTP handler serving static monitoring files and Blynk proxy endpoints."""

    def log_message(self, format: str, *args: Any) -> None:
        if args and str(args[0]).startswith("GET /api/blynk/telemetry"):
            return
        super().log_message(format, *args)

    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        path = posixpath.normpath(urllib.parse.unquote(parsed.path))

        if path == "/":
            self.send_response(302)
            self.send_header("Location", "/web/index.html")
            self.end_headers()
            return

        if path.lower() in BLOCKED_STATIC_PATHS:
            self.send_error(403, "Forbidden")
            return

        if path == "/api/blynk/config":
            cfg = load_config(BASE_DIR)
            send_json_response(self, 200, build_config_response(cfg, read_only=False))
            return

        if path == "/api/blynk/telemetry":
            cfg = load_config(BASE_DIR)
            query_params = urllib.parse.parse_qs(parsed.query)
            send_json_response(self, 200, build_telemetry_response(cfg, query_params=query_params))
            return

        super().do_GET()

    def do_POST(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path != "/api/blynk/config":
            self.send_error(404, "Not Found")
            return

        try:
            content_length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            send_json_response(self, 400, {"ok": False, "error": "Invalid Content-Length"})
            return

        if content_length <= 0 or content_length > 16384:
            send_json_response(self, 400, {"ok": False, "error": "Payload kosong atau terlalu besar"})
            return

        raw_body = self.rfile.read(content_length)
        try:
            payload = json.loads(raw_body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            send_json_response(self, 400, {"ok": False, "error": "Body harus berupa JSON valid"})
            return

        if not isinstance(payload, dict):
            send_json_response(self, 400, {"ok": False, "error": "Format config harus JSON object"})
            return

        updated = save_local_config(payload, CONFIG_LOCAL_PATH)
        resp_body = build_config_response(updated, read_only=False)
        resp_body["ok"] = True
        send_json_response(self, 200, resp_body)


class ThreadingHTTPServer(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True


def main() -> None:
    parser = argparse.ArgumentParser(description="FireGuard Blynk Cloud Proxy & Web Server")
    parser.add_argument("--host", default="127.0.0.1", help="Bind host (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8080, help="Listen port (default: 8080)")
    args = parser.parse_args()

    handler = functools.partial(BlynkDashboardHandler, directory=str(BASE_DIR))
    with ThreadingHTTPServer((args.host, args.port), handler) as httpd:
        cfg = load_config(BASE_DIR)
        status_token = "SUDAH DIATUR" if is_token_configured(str(cfg.get("token", ""))) else "BELUM DIATUR (placeholder)"
        print(f"FireGuard Blynk Web Server berjalan di http://{args.host}:{args.port}/web/index.html")
        print(f"Status Blynk Token: {status_token} | Server: {cfg['server']}")
        print("Tekan Ctrl+C untuk menghentikan server.")
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            print("\nServer dihentikan.")


if __name__ == "__main__":
    main()
