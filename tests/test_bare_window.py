"""Bare window against the simulators: spots from selected spotters appear, status goes live."""
import time
import tkinter as tk

from synthetic_panadapter.bare_window import STATUS_COLORS, BareWindow
from synthetic_panadapter.config import Config
from synthetic_panadapter.sim.arcluster_sim import ArClusterSim
from synthetic_panadapter.sim.pota_sim import PotaSim

# Recorded line from a Regional spotter (K6FOD) plus one from an outsider.
LINES = [
    "DX de K6FOD-#:   18080.0  W0PMO        CW 8 dB 21 WPM CQ              1939Z",
    "DX de K1RA-4-#:  21034.2  N6CHU        CW 31 dB 24 WPM CQ             1938Z",
]


def pump(root, cond, timeout=8.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end and not cond():
        root.update()
        time.sleep(0.02)


def test_bare_window_shows_sim_spots_and_live_status(tk_root):
    a, p = ArClusterSim(lines=LINES).start(), PotaSim().start()
    root = tk.Toplevel(tk_root)
    w = BareWindow(root, Config(), ("127.0.0.1", a.port), p.url, pota_period=999)
    w.start()
    try:
        pump(root, lambda: any("W0PMO" in r for r in w.list.get(0, "end"))
             and w.status["rbn"].cget("fg") == STATUS_COLORS["live"]
             and w.status["pota"].cget("fg") == STATUS_COLORS["live"])
        rows = list(w.list.get(0, "end"))
    finally:
        w.stop()
        root.destroy()
        a.close()
        p.close()
    assert any("RBN" in r and "W0PMO" in r and "K6FOD-#" in r for r in rows)
    assert not any("N6CHU" in r and "RBN" in r for r in rows)     # K1RA is not a selected spotter
    assert any("POTA" in r and "AE0YM" in r for r in rows)
