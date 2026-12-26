"""One recorded live session on the NC7J AR-Cluster (≤55 s, foreground).

Logs in, records every line from the node while running three filter phases on the
band most open for CM87 now, restores an empty filter, sends BYE, and saves the raw
transcript to tests/fixtures/ for building the parser and simulator.

Phases (10-12 s each):
  A  set dx filter band=<B>                       → all spots on the band
  B  set dx filter band=<B> AND SkimDupe          → only spots the node flags as dupes
  C  set dx filter band=<B> AND (Spotter=... )    → spotter-match syntax with -# suffix

Wait 30 s between NC7J logins; if NC7J answers "retry in N seconds", wait N s.
Usage: python scripts/live_cluster_session.py --login YOURCALL [--out PATH]
"""
from __future__ import annotations

import argparse
import socket
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from synthetic_panadapter.band_advisor import most_open_band  # noqa: E402

HOST, PORT = "dxc.ng7m.com", 7373
BUDGET_S = 55.0
LOCAL_SKIMMERS = ["W6YX", "AK6RI-1", "N6TV"]


def spotter_filter(calls: list[str]) -> str:
    """AR-Cluster filter term matching skimmer spotters (call-#) or plain spotters."""
    terms = []
    for c in calls:
        terms += [f"Spotter={c}-#", f"Spotter={c}"]
    return "(" + " OR ".join(terms) + ")"


def phases(band: int) -> list[tuple[str, str, float]]:
    """(label, command, seconds to record after sending)."""
    return [
        ("options", "show/dx/options", 3.0),
        ("A", f"set dx filter band={band}", 12.0),
        ("B", f"set dx filter band={band} AND SkimDupe", 12.0),
        ("C", f"set dx filter band={band} AND {spotter_filter(LOCAL_SKIMMERS)}", 10.0),
        ("restore", "set dx filter", 2.0),
    ]


class Session:
    def __init__(self, sock: socket.socket, t0: float, log: list[str]):
        self.s, self.t0, self.log, self.buf = sock, t0, log, b""

    def elapsed(self) -> float:
        return time.monotonic() - self.t0

    def record(self, seconds: float, until: bytes | None = None) -> bool:
        end = min(time.monotonic() + seconds, self.t0 + BUDGET_S)
        while time.monotonic() < end:
            try:
                chunk = self.s.recv(4096)
            except socket.timeout:
                continue
            if not chunk:
                self.log.append(f"[{self.elapsed():5.1f}] <<connection closed by node>>")
                return False
            self.buf += chunk
            *lines, self.buf = self.buf.split(b"\n")
            for ln in lines:
                self.log.append(f"[{self.elapsed():5.1f}] {ln.decode('ascii', 'replace').rstrip()}")
            if until and until in self.buf.lower():
                self.log.append(f"[{self.elapsed():5.1f}] {self.buf.decode('ascii', 'replace').rstrip()}")
                self.buf = b""
                return True
        return until is None

    def send(self, cmd: str) -> None:
        self.log.append(f"[{self.elapsed():5.1f}] >>> {cmd}")
        self.s.sendall(cmd.encode("ascii") + b"\r\n")


def main(argv=None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--login", required=True, help="your callsign, e.g. YOURCALL")
    p.add_argument("--out")
    a = p.parse_args(argv)
    band, _ = most_open_band()
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%MZ")
    out = Path(a.out) if a.out else ROOT / "tests" / "fixtures" / f"nc7j_session_{stamp}.txt"
    log = [f"# NC7J {HOST}:{PORT} login {a.login} band {band} m start {stamp}"]
    t0 = time.monotonic()
    ok = False
    try:
        with socket.create_connection((HOST, PORT), timeout=10) as s:
            s.settimeout(0.5)
            ses = Session(s, t0, log)
            if not ses.record(10.0, until=b"login:"):
                log.append("# no login prompt")
            else:
                ses.send(a.login)
                ses.record(6.0)
                for label, cmd, secs in phases(band):
                    if ses.elapsed() + secs > BUDGET_S - 2:
                        log.append(f"# phase {label} skipped: time budget")
                        continue
                    log.append(f"# phase {label}")
                    ses.send(cmd)
                    if not ses.record(secs):
                        break
                ses.send("bye")
                ses.record(1.5)
                ok = True
    except OSError as e:
        log.append(f"# error {e!r}")
    log.append(f"# end after {time.monotonic() - t0:.1f} s")
    out.write_text("\n".join(log) + "\n", encoding="utf-8")
    print(f"saved {out} ({len(log)} lines, {time.monotonic() - t0:.1f} s)")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
