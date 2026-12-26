"""Stage-end live check: the bare window on live NC7J + POTA for ≤45 s (foreground).

Runs synthetic_panadapter.bare_window against the real servers with the default (Regional)
spotter set, records every non-spot line NC7J sends (to confirm the connect settings
were accepted), captures the window to tests/fixtures/, sends BYE, and prints PASS/FAIL.
Wait 30 s between NC7J logins; if NC7J answers "retry in N seconds", wait N s.
"""
from __future__ import annotations

import sys
import time
import tkinter as tk
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from synthetic_panadapter.bare_window import STATUS_COLORS, BareWindow  # noqa: E402
from synthetic_panadapter.config import Config  # noqa: E402
from scripts.measure_layout import capture_window  # noqa: E402

RUN_S = 45.0


def main() -> int:
    cfg = Config(login=sys.argv[1] if len(sys.argv) > 1 else sys.exit("usage: " + Path(__file__).name + " YOURCALL"))
    root = tk.Tk()
    w = BareWindow(root, cfg)
    w.cluster.raw = True
    raw: list[str] = []
    orig_drain = w.drain

    def drain():
        # pull raw node text out before the window's own drain sees the queue
        items = []
        while not w.q.empty():
            it = w.q.get_nowait()
            if it[1] == "text":
                raw.append(it[2])
            else:
                items.append(it)
        for it in items:
            w.q.put(it)
        orig_drain()

    w.drain = drain
    w.start()
    t0 = time.monotonic()
    rbn_live = pota_live = False
    while time.monotonic() - t0 < RUN_S:
        root.update()
        rbn_live |= w.status["rbn"].cget("fg") == STATUS_COLORS["live"]
        pota_live |= w.status["pota"].cget("fg") == STATUS_COLORS["live"]
        time.sleep(0.05)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%MZ")
    shot = ROOT / "tests" / "fixtures" / f"bare_window_live_{stamp}.png"
    try:
        capture_window("DX Spotter").save(shot)
    except Exception as e:  # capture failure must not hide the data result
        print("capture failed:", e)
    rows = list(w.list.get(0, "end"))
    w.stop()
    root.update()
    time.sleep(1.0)
    root.destroy()
    rbn_rows = [r for r in rows if " RBN " in r]
    pota_rows = [r for r in rows if " POTA " in r]
    spotters = sorted({r.split()[-1] for r in rbn_rows})
    print(f"elapsed {time.monotonic() - t0:.1f} s, NC7J connects {w.cluster.connects}")
    print("node replies to settings:")
    for ln in raw:
        if ln.strip() and not ln.startswith("DX de "):
            print("   ", ln.strip()[:150])
    print(f"RBN live: {rbn_live}, rows {len(rbn_rows)}, spotters {spotters}")
    print(f"POTA live: {pota_live}, rows {len(pota_rows)}")
    print("window capture:", shot if shot.exists() else "none")
    ok = rbn_live and pota_live and len(pota_rows) > 0
    print("PASS" if ok else "FAIL", "(RBN rows depend on band activity; 0 is not a failure)")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
