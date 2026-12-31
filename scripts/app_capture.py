"""Capture the real app window and measure it against docs/design/screen_list.json.

  python scripts/app_capture.py                 # simulators (offline), default + resized
  python scripts/app_capture.py --live          # live NC7J + POTA (≤45 s, foreground)

Runs the app, waits `--seconds` for data, captures the window at its opening size
(defaults) and at a resized size, saves PNGs under tests/fixtures/captures/, and prints
the pixel-measured PASS/FAIL table for the opening size. Live mode: wait 30 s between
NC7J logins; if NC7J answers "retry in N seconds", wait N s.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
import tkinter as tk
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from synthetic_panadapter.app import App  # noqa: E402
from synthetic_panadapter.config import SIM_LOGIN, Config  # noqa: E402
from scripts.measure_layout import capture_window, compare, expected_at_size, measure  # noqa: E402

OUT = ROOT / "tests" / "fixtures" / "captures"


def pump(root: tk.Tk, seconds: float) -> None:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        root.update()
        time.sleep(0.03)


def main(argv=None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--live", action="store_true")
    p.add_argument("--seconds", type=float, default=None)
    p.add_argument("--resized", default="320x800")
    a = p.parse_args(argv)
    seconds = a.seconds if a.seconds is not None else (35.0 if a.live else 6.0)
    OUT.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%MZ")
    tag = "live" if a.live else "sim"
    sims = []
    root = tk.Tk()
    if a.live:
        app = App(root, Config())
    else:
        from synthetic_panadapter.sim.arcluster_sim import ArClusterSim
        from synthetic_panadapter.sim.pota_sim import PotaSim
        cl, po = ArClusterSim(rate=20, loop=True).start(), PotaSim(restamp=True).start()
        sims = [cl, po]
        app = App(root, Config(login=SIM_LOGIN, sim=True, radio=False), ("127.0.0.1", cl.port), po.url)
    title = f"DX Spotter capture {os.getpid()}"     # a running app has the plain title
    root.title(title)
    root.geometry("+20+20")     # Windows may place it partly off the screen, which captures as black
    app.start()
    t0 = time.monotonic()
    try:
        pump(root, seconds)
        shots = {}
        shots["open"] = capture_window(title)
        root.geometry(a.resized)
        pump(root, 1.5)
        shots["resized"] = capture_window(title)
    finally:
        app.stop()
        pump(root, 0.5)
        root.destroy()
        for s in sims:
            s.close()
    ref = json.loads((ROOT / "docs" / "design" / "screen_list.json").read_text(encoding="utf-8"))
    rc = 0
    for name, im in shots.items():
        path = OUT / f"app_{tag}_{name}_{stamp}.png"
        im.save(path)
        m = measure(im)
        print(f"== {name}: {im.size[0]}x{im.size[1]}  saved {path.relative_to(ROOT)}")
        print("   measured:", json.dumps(m))
        exp = ref if name == "open" else expected_at_size(ref, m["width"], m["height"])
        rows = compare(m, exp)
        fails = [r for r in rows if not r[3]]
        for k, r, g, ok in rows:
            if not ok:
                print(f"   FAIL {k:22} ref={r} got={g}")
        print(f"   screen list ({name}): {len(rows) - len(fails)}/{len(rows)} PASS")
        rc = rc or (1 if fails else 0)
    print(f"elapsed {time.monotonic() - t0:.1f} s; rbn/pota spots drawn at capture: "
          f"{sum(d.source == 'rbn' for d in app.drawn)}/{sum(d.source == 'pota' for d in app.drawn)}")
    return rc


if __name__ == "__main__":
    sys.exit(main())
