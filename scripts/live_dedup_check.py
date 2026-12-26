"""Core-logic stage live check: real NC7J reports through the local dedup (≤45 s, foreground).

Connects with the app's ClusterClient (Regional set), collects reports for RUN_S seconds,
logs off, then prints reports vs merged spots for Regional and Local, and every
multi-spotter merge. Saves the raw reports as a fixture for offline replay.
Wait 30 s between NC7J logins; if NC7J answers "retry in N seconds", wait N s.
"""
from __future__ import annotations

import queue
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from synthetic_panadapter.cluster_client import ClusterClient  # noqa: E402
from synthetic_panadapter.config import Config  # noqa: E402
from synthetic_panadapter.filtering import SpotStore  # noqa: E402

RUN_S = 45.0


def main() -> int:
    cfg = Config(login=sys.argv[1] if len(sys.argv) > 1 else sys.exit("usage: " + Path(__file__).name + " YOURCALL"))
    q: queue.Queue = queue.Queue()
    c = ClusterClient(q, cfg.login, cfg.regional)
    c.start()
    t0 = time.monotonic()
    store, lines, statuses = SpotStore(), [], []
    while time.monotonic() - t0 < RUN_S:
        try:
            src, st, p = q.get(timeout=0.2)
        except queue.Empty:
            continue
        if st == "spot":
            store.add(p)
            lines.append(f"{p.time:%H%M}Z {p.khz:9.1f} {p.call:<10} {p.spotter}")
        else:
            statuses.append(st)
    c.stop()
    time.sleep(1.0)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%MZ")
    out = ROOT / "tests" / "fixtures" / f"nc7j_regional_reports_{stamp}.txt"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    reg, loc = store.view(cfg.spotters("Regional")), store.view(cfg.spotters("Local"))
    print(f"elapsed {time.monotonic() - t0:.1f} s, statuses {statuses}")
    print(f"reports {len(store)}; Regional merged spots {len(reg)}; Local merged spots {len(loc)}")
    for m in reg:
        if len(m.spotters) > 1 or m.reports > 1:
            print(f"  merged {m.call:<10} {m.khz:9.1f}  {m.reports} reports from {', '.join(m.spotters)}")
    na_only = [ln for ln in lines if ln.split()[-1].removesuffix("-#") not in cfg.spotters("Regional")]
    cont = store.view(None)
    print(f"reports from NA spotters outside Regional: {len(na_only)}; Continental merged spots {len(cont)}")
    print("saved", out)
    ok = "live" in statuses and len(reg) <= len(cont) <= len(store)
    print("PASS" if ok else "FAIL")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
