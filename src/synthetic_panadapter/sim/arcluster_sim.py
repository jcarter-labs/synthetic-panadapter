"""Local AR-Cluster v6 simulator for offline tests and the bare window.

Speaks the NC7J login dialogue recorded in sim/data/nc7j_session_*.txt, records every
command a client sends, and replays DX lines: by default the made-up demo spots below,
then the recorded session. Options:
  drop_after   close the connection after N DX lines (reconnect tests)
  delay_first  answer the first login with NC7J's "retry in N seconds" message
Run standalone:  python -m synthetic_panadapter.sim.arcluster_sim [--port 7373] [--rate 2]
"""
from __future__ import annotations

import argparse
import socket
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

FIXTURE = Path(__file__).resolve().parent / "data" / "nc7j_session_20261207T1938Z.txt"
BANNER = "Welcome to NC7J, running AR-Cluster 6.6.247.28.\r\nEnter your callsign\r\n\r\nlogin: "


def recorded_dx_lines(path: Path = FIXTURE) -> list[str]:
    out = []
    for ln in path.read_text(encoding="utf-8").splitlines():
        if "] DX de " in ln:
            out.append(ln.split("] ", 1)[1])
    return out


# Made-up spots, not recorded: Local and Regional receivers inside the app's opening
# window (14.025-14.075 MHz), so --sim shows RBN spots at startup. The recorded session
# has none there. N6CHU is heard by two receivers 100 Hz apart, to exercise the merge.
DEMO_SPOTS = [
    ("W6YX-#", 14030.5, "N6CHU", 24, 24),
    ("N6TV-#", 14030.6, "N6CHU", 18, 24),
    ("AK6RI-1-#", 14041.0, "WA0I", 21, 26),
    ("K6FOD-#", 14052.3, "HA8WY", 12, 22),
    ("ND7K-#", 14058.9, "KM3T", 15, 28),
    ("W6YX-#", 14066.2, "LU4AA", 9, 20),
]


def demo_dx_lines() -> list[str]:
    """DEMO_SPOTS as AR-Cluster DX lines (time 0000Z; the simulator restamps on send)."""
    return [f"DX de {sp + ':':<10} {khz:7.1f}  {call:<12} CW {db} dB {wpm} WPM CQ             0000Z"
            for sp, khz, call, db, wpm in DEMO_SPOTS]


def restamp(line: str, now: datetime | None = None) -> str:
    """Replace the trailing HHMMZ with the current UTC time."""
    now = now or datetime.now(timezone.utc)
    return line[:-5] + now.strftime("%H%MZ") if line.endswith("Z") else line


class ArClusterSim:
    def __init__(self, lines: list[str] | None = None, port: int = 0, rate: float = 50.0,
                 drop_after: int | None = None, delay_first: int | None = None, loop: bool = False,
                 banner: str = BANNER):
        self.lines = lines if lines is not None else demo_dx_lines() + recorded_dx_lines()
        self.rate, self.drop_after, self.delay_first, self.loop = rate, drop_after, delay_first, loop
        self.banner = banner
        self.commands: list[list[str]] = []   # per connection
        self.logins: list[str] = []
        self.connections = 0
        self._srv = socket.create_server(("127.0.0.1", port))
        self.port = self._srv.getsockname()[1]
        self._stop = threading.Event()
        self._t = threading.Thread(target=self._serve, daemon=True)

    def start(self) -> "ArClusterSim":
        self._t.start()
        return self

    def close(self) -> None:
        self._stop.set()
        self._srv.close()

    def _serve(self) -> None:
        while not self._stop.is_set():
            try:
                conn, _ = self._srv.accept()
            except OSError:
                return
            threading.Thread(target=self._handle, args=(conn,), daemon=True).start()

    def _handle(self, conn: socket.socket) -> None:
        self.connections += 1
        n = self.connections
        cmds: list[str] = []
        self.commands.append(cmds)
        conn.settimeout(5)
        try:
            conn.sendall(self.banner.encode())
            login = self._readline(conn)
            self.logins.append(login)
            if self.delay_first is not None and n == 1:
                conn.sendall(f"Login temporarily delayed; retry in {self.delay_first} seconds\r\n".encode())
                return
            conn.sendall(f"Hello  {login}\r\n{login} de NC7J 07-Dec 1938Z arc6>".encode())
            conn.settimeout(0.05)
            sent, i = 0, 0
            while not self._stop.is_set():
                try:
                    data = conn.recv(4096)
                    if not data:
                        return
                    for c in data.decode().splitlines():
                        if c.strip():
                            cmds.append(c.strip())
                except socket.timeout:
                    pass
                if len(cmds) < 4:   # wait for the client's settings before spotting
                    continue
                if i >= len(self.lines):
                    if not self.loop:
                        continue
                    i = 0
                conn.sendall((restamp(self.lines[i]) + "\r\n").encode())
                i += 1
                sent += 1
                if self.drop_after is not None and sent >= self.drop_after:
                    return
                time.sleep(1.0 / self.rate)
        except OSError:
            pass
        finally:
            conn.close()

    @staticmethod
    def _readline(conn: socket.socket) -> str:
        buf = b""
        while not buf.endswith(b"\n"):
            ch = conn.recv(1)
            if not ch:
                break
            buf += ch
        return buf.decode().strip()


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--port", type=int, default=7373)
    p.add_argument("--rate", type=float, default=2.0)
    a = p.parse_args()
    sim = ArClusterSim(port=a.port, rate=a.rate, loop=True).start()
    print(f"AR-Cluster simulator on 127.0.0.1:{sim.port}; Ctrl+C to stop")
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        sim.close()


if __name__ == "__main__":
    main()
