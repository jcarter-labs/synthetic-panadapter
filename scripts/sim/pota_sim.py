"""Local POTA API simulator: serves the recorded activator JSON, or fails on demand.

Run standalone:  python -m scripts.sim.pota_sim [--port 8088]   → http://127.0.0.1:8088/spot/activator
"""
from __future__ import annotations

import argparse
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from datetime import datetime, timezone
from pathlib import Path

FIXTURE = Path(__file__).resolve().parents[2] / "tests" / "fixtures" / "pota_activator.json"


def restamped(body: bytes, now: datetime | None = None) -> bytes:
    """Shift every spotTime by the same amount so the newest equals `now` (UTC)."""
    spots = json.loads(body)
    times = [datetime.fromisoformat(s["spotTime"]) for s in spots if s.get("spotTime")]
    if not times:
        return body
    now = (now or datetime.now(timezone.utc)).replace(tzinfo=None)
    shift = now - max(times)
    for s in spots:
        if s.get("spotTime"):
            s["spotTime"] = (datetime.fromisoformat(s["spotTime"]) + shift).isoformat(timespec="seconds")
    return json.dumps(spots).encode()


class PotaSim:
    def __init__(self, body: bytes | None = None, port: int = 0, restamp: bool = False):
        self.body = body if body is not None else FIXTURE.read_bytes()
        self.restamp = restamp      # shift spot times so the newest is 'now' (for live-looking demos)
        self.fail = False          # True → HTTP 503
        self.requests = 0
        sim = self

        class H(BaseHTTPRequestHandler):
            def do_GET(self):  # noqa: N802
                sim.requests += 1
                if sim.fail or self.path != "/spot/activator":
                    self.send_response(503 if sim.fail else 404)
                    self.end_headers()
                    return
                body = restamped(sim.body) if sim.restamp else sim.body
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *a):
                pass

        self._srv = ThreadingHTTPServer(("127.0.0.1", port), H)
        self.port = self._srv.server_address[1]
        self.url = f"http://127.0.0.1:{self.port}/spot/activator"
        self._t = threading.Thread(target=self._srv.serve_forever, daemon=True)

    def start(self) -> "PotaSim":
        self._t.start()
        return self

    def close(self) -> None:
        self._srv.shutdown()
        self._srv.server_close()


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--port", type=int, default=8088)
    a = p.parse_args()
    sim = PotaSim(port=a.port, restamp=True).start()
    print(f"POTA simulator at {sim.url}; Ctrl+C to stop")
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        sim.close()


if __name__ == "__main__":
    main()
