"""Vercel Serverless Function for GET /api/blynk/config."""

from __future__ import annotations

import sys
from http.server import BaseHTTPRequestHandler
from pathlib import Path

_API_DIR = str(Path(__file__).resolve().parents[1])
if _API_DIR not in sys.path:
    sys.path.insert(0, _API_DIR)

from _shared.blynk_core import (  # noqa: E402
    build_config_response,
    load_config,
    send_json_response,
)


class handler(BaseHTTPRequestHandler):
    """Handle Blynk configuration inspection and read-only guard on Vercel."""

    def do_GET(self) -> None:
        cfg = load_config()
        send_json_response(self, 200, build_config_response(cfg, read_only=True))

    def do_POST(self) -> None:
        send_json_response(
            self,
            200,
            {
                "ok": False,
                "readOnly": True,
                "error": (
                    "Di Vercel token diatur melalui Settings -> Environment Variables "
                    "(BLYNK_AUTH_TOKEN). Perubahan pin dari UI tetap disimpan di browser."
                ),
            },
        )
