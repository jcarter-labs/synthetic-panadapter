"""Bare live-data window: connection status and a rolling list of RBN and POTA spots.

  python -m synthetic_panadapter.bare_window            # live NC7J + POTA
  python -m synthetic_panadapter.bare_window --sim      # local simulators
The UI thread only drains a queue (every 100 ms); all I/O runs in worker threads.
"""
from __future__ import annotations

import queue
import sys
import tkinter as tk

from .cluster_client import ClusterClient
from .config import Config, parse_args, resolve_login
from .pota_client import PotaPoller

STATUS_COLORS = {"live": "#1e9e4a", "down": "#d03030", "trying": "#e0a020"}
MAX_ROWS = 200


class BareWindow:
    def __init__(self, root: tk.Tk, cfg: Config, cluster_addr: tuple[str, int] | None = None,
                 pota_url: str | None = None, pota_period: float = 60.0):
        self.root, self.cfg = root, cfg
        self.q: queue.Queue = queue.Queue()
        root.title("DX Spotter")
        root.geometry("420x600")
        bar = tk.Frame(root)
        bar.pack(fill="x")
        self.status = {}
        for name, side in (("RBN", "left"), ("POTA", "right")):
            lbl = tk.Label(bar, text=f"● {name}", fg=STATUS_COLORS["trying"], font=("Segoe UI", 10, "bold"))
            lbl.pack(side=side, padx=8, pady=4)
            self.status[name.lower()] = lbl
        self.list = tk.Listbox(root, font=("Consolas", 10))
        self.list.pack(fill="both", expand=True)
        self.spotters = cfg.spotters("Regional")
        kw = {}
        if cluster_addr:
            kw = {"host": cluster_addr[0], "port": cluster_addr[1]}
        self.cluster = ClusterClient(self.q, cfg.login, cfg.regional, **kw)
        self.pota = PotaPoller(self.q, **({"url": pota_url} if pota_url else {}), period=pota_period)
        self.rows = 0

    def start(self) -> None:
        self.cluster.start()
        self.pota.start()
        self.root.after(100, self.drain)

    def stop(self) -> None:
        self.cluster.stop()
        self.pota.stop()

    def add_row(self, text: str) -> None:
        self.list.insert(0, text)
        self.rows += 1
        if self.list.size() > MAX_ROWS:
            self.list.delete(MAX_ROWS, "end")

    def drain(self) -> None:
        try:
            while True:
                src, status, payload = self.q.get_nowait()
                if status in STATUS_COLORS:
                    self.status[src].config(fg=STATUS_COLORS[status])
                elif status == "spot" and (self.spotters is None or payload.spotter_base in self.spotters):
                    s = payload
                    self.add_row(f"{s.time:%H%M}Z RBN  {s.khz:9.1f}  {s.call:<10} {s.spotter}")
                if src == "pota" and status == "live" and payload is not None:
                    for s in payload[:30]:
                        self.add_row(f"{s.time:%H%M}Z POTA {s.khz:9.1f}  {s.call:<10} {s.extra.get('reference', '')}")
        except queue.Empty:
            pass
        self.root.after(100, self.drain)


def main(argv: list[str] | None = None) -> int:
    cfg = resolve_login(parse_args(argv))
    root = tk.Tk()
    sims = []
    cluster_addr = pota_url = None
    if cfg.sim:
        from synthetic_panadapter.sim.arcluster_sim import ArClusterSim
        from synthetic_panadapter.sim.pota_sim import PotaSim
        a, p = ArClusterSim(rate=2, loop=True).start(), PotaSim().start()
        sims = [a, p]
        cluster_addr, pota_url = ("127.0.0.1", a.port), p.url
    w = BareWindow(root, cfg, cluster_addr, pota_url)
    w.start()
    try:
        root.mainloop()
    finally:
        w.stop()
        for s in sims:
            s.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
