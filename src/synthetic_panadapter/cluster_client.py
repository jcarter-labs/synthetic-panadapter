"""AR-Cluster 6 telnet client thread: login, settings on every connect, reconnect after 30 s (or the delay NC7J states).

Puts ("rbn", status, payload) on a queue; never blocks the UI thread.
  status "trying" (payload None), "live" (None), "down" (reason, one or two sentences for the user), "spot" (Spot),
         "switched" (None): spots from here on come from the new login or cluster
"""
from __future__ import annotations

import queue
import re
import socket
import threading
import time
from typing import Callable

from .clusters import CLUSTERS, DEFAULT_CLUSTER
from .cluster_parser import connect_commands, is_prompt, parse_line, spotter_filter_command

HOST, PORT = CLUSTERS[DEFAULT_CLUSTER].host, CLUSTERS[DEFAULT_CLUSTER].port
# NC7J, W4MYA, EA1DX and DL2ND-8 ask "login:"; K3LR and G3FCA-8 "Please enter your call:".
_LOGIN = re.compile(r"(?:login|enter your call(?:sign)?):\s*$", re.I)
QUICK_S = 15.0            # closed this soon after the login: probably refused
MAX_QUOTE = 90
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
        self._wake = threading.Event()       # ends a wait early: stop, or a new station
        self._sleep = sleep or (lambda s: self._wake.wait(s) and self._stop.is_set())
        self._sock: socket.socket | None = None
        self.connects = 0
        self._said = ""           # last line of text in this session, other than spots and prompts
        self._login_at: float | None = None    # when this session sent the callsign
        self.raw = False          # True: also put ("rbn", "text", line) for non-spot lines
        self._live = False
        self._resend = threading.Event()     # the spotter list changed while connected
        self._switch = threading.Event()     # a new login or cluster is waiting in _next
        self._next = (login, host, port)
        self._lock = threading.Lock()        # keeps _next, _switch and _wake in step
        self._login_ok: dict[str, float] = {}   # host -> earliest time to log in again

    def set_station(self, login: str, host: str, port: int) -> None:
        """Log off and log in with a new callsign or at another cluster. Safe from any thread.
        The same cluster is given 30 s between logins; another one is tried at once."""
        with self._lock:
            self._next = (login, host, port)
            self._switch.set()
            self._wake.set()

    def set_spotters(self, spotters: list[str]) -> None:
        """Use a new spotter list. Safe from any thread: the connection's own thread sends the
        new filter within about 0.5 s, without logging in again, or at the next login."""
        self.spotters = list(spotters)
        self._resend.set()

    def stop(self) -> None:
        """Log off cleanly (BYE) if logged in, then close the socket."""
        self._stop.set()
        self._wake.set()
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
            # Checked here, not per line, so a quiet cluster does not delay a change.
            if self._switch.is_set():
                if self._live:
                    sock.sendall(b"bye\r\n")
                return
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
            except OSError:
                if buf:             # the last words before a reset can explain it
                    yield buf.decode("ascii", "replace")
                raise
            if not chunk:
                if buf:
                    yield buf.decode("ascii", "replace")
                return
            buf += chunk
            *lines, buf = buf.split(b"\n")
            for ln in lines:
                yield ln.decode("ascii", "replace").rstrip("\r")
            low = buf.lower()
            if _LOGIN.search(low.decode("ascii", "replace")) or low.rstrip().endswith(b"arc6>"):
                yield buf.decode("ascii", "replace")
                buf = b""

    def session(self) -> float | None:
        """Run one connection until it drops. Returns a node-requested delay (s) or None."""
        self._said, self._login_at = "", None
        self.q.put(("rbn", "trying", None))
        with socket.create_connection((self.host, self.port), timeout=self.io_timeout) as sock:
            self._sock = sock
            sock.settimeout(0.5)
            self.connects += 1
            state = "login"
            for line in self._lines(sock):
                self._note(line)
                m = _DELAY.search(line)
                if m:
                    self._login_ok[self.host] = time.monotonic() + float(m.group(1))
                    return float(m.group(1))
                if state == "login" and _LOGIN.search(line):
                    self._login_ok[self.host] = time.monotonic() + self.backoff_min
                    sock.sendall(self.login.encode("ascii") + b"\r\n")
                    self._said, self._login_at = "", time.monotonic()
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

    def _note(self, line: str) -> None:
        text = " ".join("".join(c if c.isprintable() else " " for c in line).split())
        if any(c.isalnum() for c in text) and not is_prompt(line) and not text.startswith("DX de "):
            self._said = text

    def _reason(self, node_delay: float | None, error: OSError | None) -> str:
        """Why the last session ended, for the user."""
        if node_delay:
            text = f"The cluster asked to wait {node_delay:.0f} seconds."
        elif self._login_at is None and isinstance(error, socket.gaierror):
            return "Its address was not found. Check the internet connection."
        elif self._login_at is None and isinstance(error, TimeoutError):
            return "It did not answer."
        elif self._login_at is None and error:
            return "It refused the connection or could not be reached."
        elif self._login_at is None:
            text = "It closed the connection before the login."
        elif time.monotonic() - self._login_at < QUICK_S:
            text = f"It closed the connection right after the login. Is {self.login} in use in another program?"
        else:
            text = "It closed the connection." if not error else "The connection was lost."
        if self._said:
            said = self._said if len(self._said) <= MAX_QUOTE else self._said[:MAX_QUOTE - 1] + "…"
            text += f" Its last line: “{said}”"
        return text

    def run(self) -> None:
        delay = self.backoff_min
        while not self._stop.is_set():
            if self._switch.is_set():
                with self._lock:
                    self._switch.clear()
                    self._wake.clear()
                    self.login, self.host, self.port = self._next
                if self._stop.is_set():
                    break
                delay = self.backoff_min
                self.q.put(("rbn", "switched", None))
                due = self._login_ok.get(self.host, 0.0) - time.monotonic()
                if due > 0:
                    self.q.put(("rbn", "trying", None))
                    if self._sleep(due):
                        break
                    if self._switch.is_set():
                        continue
            t0 = time.monotonic()
            try:
                node_delay = self.session()
                error = None
            except OSError as e:
                node_delay, error = None, e
            self._sock = None
            self._live = False
            if self._stop.is_set():
                break
            if self._switch.is_set():
                continue
            self.q.put(("rbn", "down", self._reason(node_delay, error)))
            if time.monotonic() - t0 > 60:   # a session that lasted resets the backoff
                delay = self.backoff_min
            wait = node_delay if node_delay else delay
            delay = min(delay * 2, self.backoff_max)
            if self._sleep(wait):
                break
