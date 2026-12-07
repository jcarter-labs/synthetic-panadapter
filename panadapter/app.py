"""DX Spotter: the bandmap window.

  python -m panadapter [--sim] [--local CALL,...] [--regional CALL,...] [--login CALL]

The UI thread only drains a queue (every 100 ms) and redraws (on change, and every
second for fading); all network I/O runs in worker threads.
"""
from __future__ import annotations

import queue
import tkinter as tk
from dataclasses import dataclass
from datetime import datetime, timezone
from tkinter import ttk

from .cluster_client import ClusterClient
from .config import SELECTIONS, Config, parse_args
from .fade import FADE_DEFAULT, FADE_MAX, FADE_MIN, blend, clamp_fade, opacity
from .filtering import SpotStore
from .layout import Scale, place_labels, ticks
from .pota_client import PotaPoller
from .spots import Spot

# Palette sampled from figures/screenshot.png
BG = "#f3f6fa"
CANVAS_BG = "#ffffff"
CANVAS_BORDER = "#e0e6ed"
AXIS = "#b4becc"
AXIS_DOT = "#8595aa"
TICK_TEXT = "#6b7684"
HEADING = "#4a5563"
TEAL = "#0a766e"
RBN_TEXT = "#3b4048"
POTA_TEXT = "#1f8a78"
STATUS = {"live": "#1e9e4a", "down": "#d03030", "trying": "#e0a020"}

CENTER_MHZ_RANGE = (1.8, 54.0)
BW_KHZ_RANGE = (5.0, 500.0)
DEFAULTS = {"center_mhz": 14.050, "bw_khz": 50.0, "spotters": "Regional", "fade_min": FADE_DEFAULT}
MIN_SIZE = (300, 600)
OPEN_SIZE = (375, 1381)       # client area; the screenshot is 375 x 1417 with its title bar

LABEL_H = 28                  # callsign row pitch (screenshot: KI5O/KI5OEZ/K4FT/NN0D 28 px apart)
AXIS_X = 58                   # canvas px (screenshot window x 70 − canvas x 12)
TOP_PAD, BOTTOM_PAD = 16, 13  # canvas px from edge to the end ticks (292−276, 1404−1391)
RIGHT_SCALE_INSET = 19        # right tick scale, px from canvas right edge


@dataclass
class Drawn:
    call: str
    source: str
    khz: float
    y_target: float
    y_label: float
    color: str


class App:
    def __init__(self, root: tk.Tk, cfg: Config, cluster_addr: tuple[str, int] | None = None,
                 pota_url: str | None = None, pota_period: float = 60.0, connect: bool = True):
        self.root, self.cfg = root, cfg
        self.q: queue.Queue = queue.Queue()
        self.store = SpotStore()
        self.pota_spots: list[Spot] = []
        self.center_mhz = DEFAULTS["center_mhz"]
        self.bw_khz = DEFAULTS["bw_khz"]
        self.now = lambda: datetime.now(timezone.utc)
        self.drawn: list[Drawn] = []
        self.item_call: dict[int, str] = {}
        self.copied: str | None = None
        self._build()
        self.cluster = self.pota = None
        if connect:
            kw = {"host": cluster_addr[0], "port": cluster_addr[1]} if cluster_addr else {}
            self.cluster = ClusterClient(self.q, cfg.login, cfg.regional, **kw)
            self.pota = PotaPoller(self.q, **({"url": pota_url} if pota_url else {}), period=pota_period)

    # --- widgets -------------------------------------------------------------------
    def _build(self) -> None:
        r = self.root
        r.title("DX Spotter")
        r.configure(bg=BG)
        r.geometry(f"{OPEN_SIZE[0]}x{OPEN_SIZE[1]}")
        r.minsize(*MIN_SIZE)
        st = ttk.Style(r)
        st.configure("TLabel", background=BG)
        st.configure("TFrame", background=BG)
        r.columnconfigure(0, weight=1, uniform="col")
        r.columnconfigure(1, weight=1, uniform="col")

        ttk.Label(r, text="SYNTHETIC PANADAPTER", foreground=HEADING,
                  font=("Segoe UI", 11, "bold")).grid(row=0, column=0, columnspan=2, sticky="w", padx=10, pady=(10, 0))
        ro = ttk.Frame(r)
        ro.grid(row=1, column=0, columnspan=2, sticky="w", padx=10)
        self.readout = ttk.Label(ro, text="", foreground=TEAL, font=("Segoe UI Light", 32))
        self.readout.pack(side="left")
        ttk.Label(ro, text="MHz", foreground=TEAL, font=("Segoe UI", 10)).pack(side="left", anchor="s", pady=(0, 10), padx=(6, 0))

        ttk.Label(r, text="Center (MHz)", foreground=HEADING).grid(row=2, column=0, sticky="w", padx=(10, 5))
        ttk.Label(r, text="Bandwidth (kHz)", foreground=HEADING).grid(row=2, column=1, sticky="w", padx=(5, 10))
        self.center_var = tk.StringVar(value=f"{self.center_mhz:.3f}")
        self.bw_var = tk.StringVar(value=f"{self.bw_khz:g}")
        self.center_entry = ttk.Entry(r, textvariable=self.center_var)
        self.center_entry.grid(row=3, column=0, sticky="ew", padx=(10, 5))
        self.bw_entry = ttk.Entry(r, textvariable=self.bw_var)
        self.bw_entry.grid(row=3, column=1, sticky="ew", padx=(5, 10))
        for w in (self.center_entry, self.bw_entry):
            w.bind("<Return>", lambda e: self.apply_entries())
            w.bind("<FocusOut>", lambda e: self.apply_entries())

        ttk.Label(r, text="DX spotters", foreground=HEADING).grid(row=4, column=0, sticky="w", padx=(10, 5), pady=(4, 0))
        ttk.Label(r, text="Fade time", foreground=HEADING).grid(row=4, column=1, sticky="w", padx=(5, 10), pady=(4, 0))
        self.spotters_var = tk.StringVar(value=DEFAULTS["spotters"])
        self.spotters_box = ttk.Combobox(r, textvariable=self.spotters_var, values=SELECTIONS, state="readonly", width=16)
        self.spotters_box.grid(row=5, column=0, sticky="ew", padx=(10, 5))
        self.spotters_box.bind("<<ComboboxSelected>>", lambda e: self.redraw())
        self.fade_var = tk.StringVar(value=f"{DEFAULTS['fade_min']} min")
        self.fade_box = ttk.Spinbox(r, textvariable=self.fade_var, state="readonly", command=self.redraw,
                                    values=tuple(f"{m} min" for m in range(FADE_MIN, FADE_MAX + 1)))
        self.fade_box.grid(row=5, column=1, sticky="ew", padx=(5, 10))

        sr = ttk.Frame(r)
        sr.grid(row=6, column=0, columnspan=2, sticky="ew", padx=10, pady=(8, 2))
        sr.columnconfigure(1, weight=1)
        self.dots: dict[str, tuple[tk.Canvas, int]] = {}
        left = ttk.Frame(sr)
        left.grid(row=0, column=0, sticky="w")
        self.dots["rbn"] = self._dot(left)
        self.dots["rbn"][0].pack(side="left")
        ttk.Label(left, text="RBN", foreground=RBN_TEXT, font=("Segoe UI", 10, "bold")).pack(side="left", padx=(4, 0))
        ttk.Label(sr, text="kHz", foreground=TICK_TEXT, font=("Segoe UI", 8)).grid(row=0, column=1)
        right = ttk.Frame(sr)
        right.grid(row=0, column=2, sticky="e")
        ttk.Label(right, text="POTA", foreground=TEAL, font=("Segoe UI", 10, "bold")).pack(side="left", padx=(0, 4))
        self.dots["pota"] = self._dot(right)
        self.dots["pota"][0].pack(side="left")

        self.canvas = tk.Canvas(r, bg=CANVAS_BG, highlightthickness=1, highlightbackground=CANVAS_BORDER)
        self.canvas.grid(row=7, column=0, columnspan=2, sticky="nsew", padx=12, pady=(0, 12))
        r.rowconfigure(7, weight=1)
        self.canvas.bind("<Configure>", lambda e: self.redraw())
        self.canvas.tag_bind("call", "<Button-1>", self.on_click)
        self.canvas.tag_bind("call", "<Enter>", lambda e: self.canvas.configure(cursor="hand2"))
        self.canvas.tag_bind("call", "<Leave>", lambda e: self.canvas.configure(cursor=""))
        self._set_readout()

    def _dot(self, parent) -> tuple[tk.Canvas, int]:
        c = tk.Canvas(parent, width=12, height=12, bg=BG, highlightthickness=0)
        oid = c.create_oval(0, 0, 11, 11, fill=STATUS["trying"], outline="")
        return c, oid

    # --- state -----------------------------------------------------------------------
    @property
    def scale(self) -> Scale:
        h = max(self.canvas.winfo_height(), 50)
        return Scale(self.center_mhz * 1000.0, self.bw_khz, TOP_PAD, h - BOTTOM_PAD)

    @property
    def fade_min(self) -> int:
        return clamp_fade(int(self.fade_var.get().split()[0]))

    def _set_readout(self) -> None:
        self.readout.configure(text=f"{self.center_mhz:.3f}")

    def apply_entries(self) -> None:
        """Validate both entries; invalid input reverts to the previous value."""
        try:
            c = float(self.center_var.get())
            if not CENTER_MHZ_RANGE[0] <= c <= CENTER_MHZ_RANGE[1]:
                raise ValueError
            self.center_mhz = round(c, 4)
        except ValueError:
            pass
        try:
            b = float(self.bw_var.get())
            if not BW_KHZ_RANGE[0] <= b <= BW_KHZ_RANGE[1]:
                raise ValueError
            self.bw_khz = b
        except ValueError:
            pass
        self.center_var.set(f"{self.center_mhz:.3f}")
        self.bw_var.set(f"{self.bw_khz:g}")
        self._set_readout()
        self.redraw()

    def set_status(self, src: str, status: str) -> None:
        c, oid = self.dots[src]
        c.itemconfigure(oid, fill=STATUS[status])

    def status_color(self, src: str) -> str:
        c, oid = self.dots[src]
        return c.itemcget(oid, "fill")

    # --- data ------------------------------------------------------------------------
    def start(self) -> None:
        if self.cluster:
            self.cluster.start()
            self.pota.start()
        self.root.after(100, self._drain_loop)
        self.root.after(1000, self._tick_loop)

    def stop(self) -> None:
        if self.cluster:
            self.cluster.stop()
            self.pota.stop()

    def drain(self) -> bool:
        changed = False
        try:
            while True:
                src, status, payload = self.q.get_nowait()
                if status in STATUS:
                    self.set_status(src, status)
                    if src == "pota" and status == "live" and payload is not None:
                        self.pota_spots = payload
                        changed = True
                elif status == "spot":
                    self.store.add(payload)
                    changed = True
        except queue.Empty:
            pass
        return changed

    def _drain_loop(self) -> None:
        if self.drain():
            self.redraw()
        self.root.after(100, self._drain_loop)

    def _tick_loop(self) -> None:
        self.redraw()
        self.root.after(1000, self._tick_loop)

    # --- drawing ---------------------------------------------------------------------
    def visible(self) -> tuple[list[tuple[str, float, datetime]], list[tuple[str, float, datetime]]]:
        """(rbn, pota) as (call, kHz, time) inside the span and not yet faded out."""
        now, sc, fade = self.now(), self.scale, self.fade_min
        sel = self.cfg.spotters(self.spotters_var.get())
        rbn = [(m.call, m.khz, m.time) for m in self.store.view(sel, now, (sc.lo, sc.hi))
               if sc.contains(m.khz) and opacity(m.time, now, fade) is not None]
        latest: dict[str, Spot] = {}
        for s in self.pota_spots:
            if sc.contains(s.khz) and opacity(s.time, now, fade) is not None:
                if s.call not in latest or s.time > latest[s.call].time:
                    latest[s.call] = s
        pota = [(s.call, s.khz, s.time) for s in latest.values()]
        return rbn, pota

    def redraw(self) -> None:
        cv = self.canvas
        cv.delete("all")
        self.drawn, self.item_call = [], {}
        w, h = cv.winfo_width(), cv.winfo_height()
        if w < 50 or h < 50:
            return
        sc, now, fade = self.scale, self.now(), self.fade_min
        font_tick = ("Segoe UI", 9)
        font_call = ("Segoe UI Semibold", 11)
        xr = w - RIGHT_SCALE_INSET
        cv.create_line(AXIS_X, sc.y_top, AXIS_X, sc.y_bottom, fill=AXIS, width=3, tags=("axis",))
        majors, minors = ticks(sc)
        for f in majors:
            y = sc.y(f)
            cv.create_line(AXIS_X - 8, y, AXIS_X - 1, y, fill=AXIS_DOT, tags=("tick",))
            cv.create_text(AXIS_X - 12, y, text=f"{f:g}", anchor="e", fill=TICK_TEXT, font=font_tick, tags=("ticklabel",))
            cv.create_line(xr - 4, y, xr + 4, y, fill=AXIS, tags=("rtick",))
        for f in minors:
            y = sc.y(f)
            cv.create_line(AXIS_X + 2, y, AXIS_X + 6, y, fill=AXIS, tags=("minor",))
            cv.create_line(xr - 4, y, xr + 4, y, fill=AXIS, tags=("rtick",))
        rbn, pota = self.visible()
        self._column(rbn, "rbn", RBN_TEXT, AXIS_X, +1, sc, now, fade, font_call)
        self._column(pota, "pota", POTA_TEXT, xr, -1, sc, now, fade, font_call)

    def _column(self, spots, source, color, x_scale, direction, sc, now, fade, font) -> None:
        cv = self.canvas
        targets = [sc.y(k) for _, k, _ in spots]
        prio = [t.timestamp() for _, _, t in spots]
        placed = place_labels(targets, LABEL_H, sc.y_top - LABEL_H / 2, sc.y_bottom + LABEL_H / 2, prio)
        x_text = x_scale + direction * 30
        x_elbow = x_scale + direction * 16
        for (call, khz, t), ty, ly in zip(spots, targets, placed):
            if ly is None:
                continue
            a = opacity(t, now, fade) or 0.0
            fg = blend(color, CANVAS_BG, a)
            line = blend(AXIS_DOT, CANVAS_BG, a)
            cv.create_line(x_scale, ty, x_elbow, ly, x_text - direction * 4, ly, fill=line, tags=("leader", source))
            cv.create_oval(x_scale - 3, ty - 3, x_scale + 3, ty + 3, fill=line, outline="", tags=("spotdot", source))
            tid = cv.create_text(x_text, ly, text=call, anchor="w" if direction > 0 else "e",
                                 fill=fg, font=font, tags=("call", source))
            self.item_call[tid] = call
            self.drawn.append(Drawn(call, source, khz, ty, ly, fg))

    # --- clipboard -------------------------------------------------------------------
    def on_click(self, event=None) -> None:
        cur = self.canvas.find_withtag("current")
        if not cur or cur[0] not in self.item_call:
            return
        self.copy(self.item_call[cur[0]])

    def copy(self, call: str) -> None:
        self.root.clipboard_clear()
        self.root.clipboard_append(call)
        self.root.update()          # keep the clipboard content after the call returns
        self.copied = call


def main(argv: list[str] | None = None) -> int:
    cfg = parse_args(argv)
    root = tk.Tk()
    sims = []
    cluster_addr = pota_url = None
    if cfg.sim:
        from sim.arcluster_sim import ArClusterSim
        from sim.pota_sim import PotaSim
        a, p = ArClusterSim(rate=2, loop=True).start(), PotaSim(restamp=True).start()
        sims = [a, p]
        cluster_addr, pota_url = ("127.0.0.1", a.port), p.url
    app = App(root, cfg, cluster_addr, pota_url)
    app.start()
    try:
        root.mainloop()
    finally:
        app.stop()
        for s in sims:
            s.close()
    return 0
