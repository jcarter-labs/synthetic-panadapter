"""Stands in for N1MM's radio broadcast: a radio tuned slowly up and down the CW band."""
from __future__ import annotations

import socket
import threading

MESSAGE = """<?xml version="1.0" encoding="utf-8"?>
<RadioInfo>
  <app>N1MM</app>
  <StationName>SIM</StationName>
  <RadioNr>{nr}</RadioNr>
  <Freq>{freq}</Freq>
  <TXFreq>{tx}</TXFreq>
  <Mode>CW</Mode>
  <FocusRadioNr>{focus}</FocusRadioNr>
  <IsSplit>{split}</IsSplit>
  <ActiveRadioNr>{focus}</ActiveRadioNr>
  <RadioName>Simulated</RadioName>
  <IsConnected>{connected}</IsConnected>
</RadioInfo>"""


def message(khz: float, tx: float | None = None, nr: int = 1, focus: int = 1, connected: str = "True") -> bytes:
    return MESSAGE.format(nr=nr, focus=focus, freq=round(khz * 100), tx=round((tx or khz) * 100),
                          split=tx is not None, connected=connected).encode()


class RadioSim(threading.Thread):
    def __init__(self, port: int, lo: float = 14020.0, hi: float = 14080.0, step: float = 0.25, period: float = 0.25):
        super().__init__(daemon=True, name="radio-sim")
        self.port, self.lo, self.hi, self.step, self.period = port, lo, hi, step, period
        self._stop = threading.Event()

    def close(self) -> None:
        self._stop.set()

    def run(self) -> None:
        khz, step = 14048.0, self.step
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            while not self._stop.wait(self.period):
                if not self.lo <= khz + step <= self.hi:
                    step = -step
                khz += step
                s.sendto(message(khz), ("127.0.0.1", self.port))
