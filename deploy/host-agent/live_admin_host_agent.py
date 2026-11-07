#!/usr/bin/env python3
"""Loopback-only host agent: POST /stop {streamer_name}."""
from __future__ import annotations

import json
import os
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

# Allow running from deploy/host-agent/
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "lib"))

from stop_actions import stop_streamer_recording

HOST = os.environ.get("HOST_AGENT_BIND", "127.0.0.1")
PORT = int(os.environ.get("HOST_AGENT_PORT", "18765"))
TOKEN = os.environ.get("HOST_AGENT_TOKEN", "")
RECORDINGS = os.environ.get("RECORDINGS_DIR", "/root/live-admin/DouyinLiveRecorder/downloads")


class Handler(BaseHTTPRequestHandler):
    server_version = "LiveAdminHostAgent/1.0"

    def log_message(self, fmt: str, *args) -> None:
        sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))

    def _auth_ok(self) -> bool:
        if not TOKEN:
            return False
        auth = self.headers.get("Authorization", "")
        return auth == f"Bearer {TOKEN}"

    def _json(self, code: int, payload: dict) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self) -> None:
        if self.path != "/stop":
            self._json(404, {"ok": False, "error": "not found"})
            return
        if not self._auth_ok():
            self._json(401, {"ok": False, "error": "unauthorized"})
            return
        length = int(self.headers.get("Content-Length", 0))
        try:
            data = json.loads(self.rfile.read(length) or b"{}")
        except json.JSONDecodeError:
            self._json(400, {"ok": False, "error": "invalid json"})
            return
        name = data.get("streamer_name")
        if not isinstance(name, str):
            self._json(400, {"ok": False, "error": "streamer_name required"})
            return
        result = stop_streamer_recording(RECORDINGS, name.strip())
        code = 200 if result.get("ok") else 400
        self._json(code, result)

    def do_GET(self) -> None:
        if self.path == "/health":
            self._json(200, {"ok": True})
            return
        self._json(404, {"ok": False})


def main() -> None:
    if not TOKEN:
        sys.stderr.write("HOST_AGENT_TOKEN must be set\n")
        sys.exit(1)
    httpd = ThreadingHTTPServer((HOST, PORT), Handler)
    sys.stderr.write(f"host agent listening on {HOST}:{PORT}\n")
    httpd.serve_forever()


if __name__ == "__main__":
    main()
