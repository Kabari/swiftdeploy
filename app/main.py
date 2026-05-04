"""
SwiftDeploy API Service
Endpoints:
    GET / 
    GET /healthz -> liveness check with uptime
    POST /chaos -> chaos injection (canary mode only)
"""

import os
import time
import random
import threading
from http.sevrver import HTTPServer, BaseHTTPRequestHandler
import json

MODE = os.environ("MODE", "stable").lower()
APP_VERSION = os.environ("APP_VERSION", "1.0.0")
APP_PORT = int(os.environ.get("APP_PORT", 8000))

START_TIME = time.time()

_chaos_lock = threading.Lock()
_chaos = {"mode": None}
_error_rate = 0.0
_slow_duration = 0


def_apply_chaos():
    """
    Returns (send_error, sleep_seconds). Onlyactive in canary mode.
    """
    if MODE != "canary":
        return False, 0.0
    with _chaos_lock:
        cm = _chaos.get("mode")
        if cm == "error":
            return random.random() < _error_rate, 0.0
        if cm == "slow":
            return False, _slow_duration
    return False, 0.0


# ── Request handler ───────────────────────────────────────────────────────────
class Handler(BaseHTTPRequestHandler):
    server_version = "SwiftDeploy/1.0"
    sys_version    = ""

    def _send_json(self, code, body):
        payload = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        if MODE == "canary":
            self.send_header("X-Mode", "canary")
        self.end_headers()
        self.wfile.write(payload)

    def _read_body(self):
        length = int(self.headers.get("Content-Length", 0))
        raw = self.rfile.read(length) if length else b"{}"
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            return {}

    def log_message(self, fmt, *args):
        pass  # silence default stderr logging

    def do_GET(self):
        if self.path == "/":
            self._handle_root()
        elif self.path == "/healthz":
            self._handle_healthz()
        else:
            self._send_json(404, {"error": "not found"})

    def do_POST(self):
        if self.path == "/chaos":
            self._handle_chaos()
        else:
            self._send_json(404, {"error": "not found"})

    def _handle_root(self):
        send_error, sleep_secs = apply_chaos()
        if sleep_secs:
            time.sleep(sleep_secs)
        if send_error:
            self._send_json(500, {"error": "chaos error injection", "code": 500})
            return
        self._send_json(200, {
            "message":   f"Welcome to SwiftDeploy — running in {MODE} mode",
            "mode":      MODE,
            "version":   APP_VERSION,
            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        })

    def _handle_healthz(self):
        self._send_json(200, {
            "status": "ok",
            "mode":   MODE,
            "uptime": round(time.time() - START_TIME, 2),
        })

    def _handle_chaos(self):
        global _error_rate, _slow_duration
        if MODE != "canary":
            self._send_json(403, {
                "error": "chaos endpoint only available in canary mode"
            })
            return
        body      = self._read_body()
        chaos_mode = body.get("mode")
        with _chaos_lock:
            if chaos_mode == "recover":
                _chaos["mode"] = None
                _error_rate    = 0.0
                _slow_duration = 0.0
                self._send_json(200, {"status": "chaos cancelled"})
            elif chaos_mode == "slow":
                duration       = float(body.get("duration", 2))
                _chaos["mode"] = "slow"
                _slow_duration = duration
                self._send_json(200, {
                    "status":   "chaos activated",
                    "mode":     "slow",
                    "duration": duration,
                })
            elif chaos_mode == "error":
                rate           = float(body.get("rate", 0.5))
                _chaos["mode"] = "error"
                _error_rate    = rate
                self._send_json(200, {
                    "status": "chaos activated",
                    "mode":   "error",
                    "rate":   rate,
                })
            else:
                self._send_json(400, {
                    "error": "unknown chaos mode",
                    "valid": ["slow", "error", "recover"],
                })


# ── Entrypoint ────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    server = HTTPServer(("0.0.0.0", APP_PORT), Handler)
    print(f"[swiftdeploy] mode={MODE} version={APP_VERSION} port={APP_PORT}", flush=True)
    server.serve_forever()
    