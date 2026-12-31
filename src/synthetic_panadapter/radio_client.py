"""The radio's frequency, from N1MM Logger+'s radio broadcast (UDP on this computer).

Receives only: nothing is ever sent to N1MM or to the radio. N1MM sends one RadioInfo message
per radio (or per VFO in SO2V) on every change and at least every 10 seconds.
https://n1mmwp.hamdocs.com/appendices/external-udp-broadcasts/

Puts ("radio", "tuned", Tuned or None) on a queue, None if N1MM has lost the radio, and
("radio", "blocked", None) while another program holds the port.
"""
from __future__ import annotations

import queue
import re
import socket
import threading
from dataclasses import dataclass

PORT = 12062                 # not N1MM's usual 12060, which other programs often hold
STALE_S = 25.0               # two missed messages
KHZ_RANGE = (100.0, 500_000.0)
_FIELD = re.compile(r"<(\w+)>([^<]*)</\1>")     # tolerant of the rest of the message


@dataclass(frozen=True)
class Tuned:
    khz: float               # receive frequency
    tx_khz: float | None = None     # transmit frequency, only when split


def _khz(text: str) -> float | None:
    """N1MM sends tens of hertz: 1405230 is 14,052.30 kHz."""
    if not text.strip().isdecimal():
        return None
    khz = int(text) / 100
    return khz if KHZ_RANGE[0] <= khz <= KHZ_RANGE[1] else None


def parse(data: bytes) -> tuple[bool, Tuned | None]:
    """(use this message, frequency). Other messages, damaged ones, and those for a radio
    without the operator's focus are not used."""
    text = data.decode("utf-8", "replace")
    if "<RadioInfo>" not in text:
        return False, None
    f = {k: v.strip() for k, v in _FIELD.findall(text)}
    nr = f.get("RadioNr", "")
    if f.get("FocusRadioNr", nr) not in (nr, "", "0"):
        return False, None
    if f.get("IsConnected", "").lower() == "false":
        return True, None
    khz = _khz(f.get("Freq", ""))
    if khz is None:
        return False, None
    tx = _khz(f.get("TXFreq", "")) if f.get("IsSplit", "").lower() == "true" else None
    return True, Tuned(khz, tx if tx != khz else None)


class RadioListener(threading.Thread):
    def __init__(self, q: queue.Queue, port: int = PORT, retry: float = 10.0):
        super().__init__(daemon=True, name="radio")
        self.q, self.port, self.retry = q, port, retry
        self._stop = threading.Event()
        self._sock: socket.socket | None = None

    def stop(self) -> None:
        self._stop.set()
        if self._sock:
            self._sock.close()          # frees the port at once and ends the wait

    def run(self) -> None:
        while not self._stop.is_set():
            try:
                with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                    s.bind(("127.0.0.1", self.port))    # this computer only
                    self._sock = s
                    self.q.put(("radio", "ready", None))
                    while not self._stop.is_set():
                        use, tuned = parse(s.recv(65535))
                        if use and not self._stop.is_set():
                            self.q.put(("radio", "tuned", tuned))
            except OSError:
                if self._stop.is_set():
                    return
                self.q.put(("radio", "blocked", None))
                self._stop.wait(self.retry)
