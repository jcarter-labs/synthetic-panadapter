"""NC7J telnet client thread: login, settings on every connect, reconnect after 30 s (or the delay NC7J states).

Puts ("rbn", status, payload) on a queue; never blocks the UI thread.
  status "trying" (payload None), "live" (None), "down" (reason str), "spot" (Spot)
"""
from __future__ import annotations

import queue
import re
import socket
import threading
import time
from typing import Callable

from .cluster_parser import connect_commands, is_prompt, parse_line, spotter_filter_command

HOST, PORT = "dxc.ng7m.com", 7373
_DELAY = re.compile(r"retry in (\d+) seconds", re.I)


class ClusterClient(threading.Thread):
    def __init__(self, q: queue.Queue, login: str, spotters: list[str],
                 host: str = HOST, port: int = PORT,
                 backoff: tuple[float, float] = (30.0, 30.0), io_timeout: float = 10.0,
                 sleep: Callable[[float], bool] | None = None):
        super().__init__(daemon=True, name="cluster")
        self.q, self.login, self.spotters = q, login, list(spotters)
        self.host, self.port = host, port
        self.backoff_min, self.backoff_max = backoff
        self.io_timeout = io_timeout
        self._stop = threading.Event()
        self._sleep = sleep or (lambda s: self._stop.wait(s))
        self._sock: socket.socket | None = None
        self.connects = 0
        self.raw = False          # True: also put ("rbn", "text", line) for non-spot lines
        self._live = False
        self._resend = threading.Event()     # the spotter list changed while connected

    def set_spotters(self, spotters: list[str]) -> None:
        """Use a new spotter list. Safe from any thread: the connection's own thread sends the
        new filter within about 0.5 s, without logging in again, or at the next login."""
        self.spotters = list(spotters)
        self._resend.set()

    def stop(self) -> None:
        """Log off cleanly (BYE) if logged in, then close the socket."""
        self._stop.set()
        s = self._sock
        if s:
            try:
                if self._live:
                    s.sendall(b"bye\r\n")
                s.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

    # --- one session -------------------------------------------------------
    def _lines(self, sock: socket.socket):
        buf = b""
        while not self._stop.is_set():
            # Checked here, not per line, so a quiet cluster does not delay a new filter.
            if self._live and self._resend.is_set():
                self._resend.clear()
                sock.sendall(spotter_filter_command(self.spotters).encode("ascii") + b"\r\n")
            try:
                chunk = sock.recv(4096)
            except socket.timeout:
                # prompts ("login:", "arc6>") have no newline
                if buf:
                    yield buf.decode("ascii", "replace")
                    buf = b""
                continue
            if not chunk:
                return
            buf += chunk
            *lines, buf = buf.split(b"\n")
            for ln in lines:
                yield ln.decode("ascii", "replace").rstrip("\r")
            low = buf.lower()
            if low.rstrip().endswith((b"login:", b"arc6>")):
                yield buf.decode("ascii", "replace")
                buf = b""

    def session(self) -> float | None:
        """Run one connection until it drops. Returns a node-requested delay (s) or None."""
        self.q.put(("rbn", "trying", None))
        with socket.create_connection((self.host, self.port), timeout=self.io_timeout) as sock:
            self._sock = sock
            sock.settimeout(0.5)
            self.connects += 1
            state = "login"
            for line in self._lines(sock):
                m = _DELAY.search(line)
                if m:
                    return float(m.group(1))
                if state == "login" and line.strip().lower().endswith("login:"):
                    sock.sendall(self.login.encode("ascii") + b"\r\n")
                    state = "await_prompt"
                elif state == "await_prompt" and is_prompt(line):
                    self._resend.clear()     # before reading the list, so no change is lost
                    for cmd in connect_commands(self.spotters):
                        sock.sendall(cmd.encode("ascii") + b"\r\n")
                    state = "live"
                    self._live = True
                    self.q.put(("rbn", "live", None))
                elif state == "live":
                    spot = parse_line(line)
                    if spot:
                        if spot.is_cw:
                            self.q.put(("rbn", "spot", spot))
                    elif self.raw:
                        self.q.put(("rbn", "text", line))
        self._live = False
        return None

    def run(self) -> None:
        delay = self.backoff_min
        while not self._stop.is_set():
            t0 = time.monotonic()
            try:
                node_delay = self.session()
                reason = "node delayed login" if node_delay else "connection closed"
            except OSError as e:
                node_delay, reason = None, repr(e)
            self._sock = None
            self._live = False
            if self._stop.is_set():
                break
            self.q.put(("rbn", "down", reason))
            if time.monotonic() - t0 > 60:   # a session that lasted resets the backoff
                delay = self.backoff_min
            wait = node_delay if node_delay else delay
            delay = min(delay * 2, self.backoff_max)
            if self._sleep(wait):
                break
