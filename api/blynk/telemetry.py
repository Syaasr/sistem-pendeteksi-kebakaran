"""Vercel Serverless Function for GET /api/blynk/telemetry."""

from __future__ import annotations

import sys
import urllib.parse
from http.server import BaseHTTPRequestHandler
from pathlib import Path

_API_DIR = str(Path(__file__).resolve().parents[1])
if _API_DIR not in sys.path:
    sys.path.insert(0, _API_DIR)

from _shared.blynk_core import (  # noqa: E402
    build_telemetry_response,
    load_config,
    send_json_response,
)


class handler(BaseHTTPRequestHandler):
    """Proxy Blynk Cloud telemetry safely for the browser dashboard on Vercel."""

    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        query_params = urllib.parse.parse_qs(parsed.query)
        cfg = load_config()
        payload = build_telemetry_response(cfg, query_params=query_params)
        send_json_response(self, 200, payload)
