"""POTA.app activator spots: parse the JSON and poll it off the UI thread."""
from __future__ import annotations

import json
import queue
import threading
import urllib.request
from datetime import datetime, timezone

from .spots import Spot

POTA_URL = "https://api.pota.app/spot/activator"


def parse_pota(body: bytes | str) -> list[Spot]:
    """POTA JSON → Spots. Skips entries flagged invalid or with an unparseable frequency.
    `frequency` is a kHz string; `spotTime` is UTC with no zone suffix."""
    out = []
    for s in json.loads(body):
        if s.get("invalid"):
            continue
        try:
            khz = float(s["frequency"])
            t = datetime.fromisoformat(s["spotTime"]).replace(tzinfo=timezone.utc)
        except (KeyError, TypeError, ValueError):
            continue
        out.append(Spot(
            call=str(s.get("activator", "")).upper(),
            khz=khz,
            spotter=str(s.get("spotter", "")).upper(),
            time=t,
            source="pota",
            mode=s.get("mode") or "",
            comment=s.get("comments") or "",
            extra={"reference": s.get("reference", ""), "name": s.get("name", "")},
        ))
    return out


class PotaPoller(threading.Thread):
    """Polls `url` every `period` s; puts ("pota", status, CW spots|None) on `q`.
    status: "trying" before each fetch, "live" on success, "down" on failure."""

    def __init__(self, q: queue.Queue, url: str = POTA_URL, period: float = 60.0, timeout: float = 15.0):
        super().__init__(daemon=True, name="pota")
        self.q, self.url, self.period, self.timeout = q, url, period, timeout
        self._stop = threading.Event()

    def stop(self) -> None:
        self._stop.set()

    def poll_once(self) -> None:
        self.q.put(("pota", "trying", None))
        try:
            with urllib.request.urlopen(self.url, timeout=self.timeout) as r:
                spots = parse_pota(r.read())
        except (OSError, ValueError):
            self.q.put(("pota", "down", None))
            return
        self.q.put(("pota", "live", [s for s in spots if s.is_cw]))

    def run(self) -> None:
        while not self._stop.is_set():
            self.poll_once()
            self._stop.wait(self.period)
