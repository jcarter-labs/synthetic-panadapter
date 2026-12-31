"""DX Spotter: the bandmap window.

  python -m synthetic_panadapter [--sim] [--local CALL,...] [--regional CALL,...] [--login CALL]

The UI thread only drains a queue (every 100 ms) and redraws (on change, and every
second for fading); all network I/O runs in worker threads.
"""
from __future__ import annotations

import queue
import socket
import sys
import time
import tkinter as tk
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from tkinter import ttk

from . import settings, single_instance
from .callsign_window import CallsignWindow
from .cluster_client import ClusterClient
from .clusters import CLUSTERS
from .config import SELECTIONS, SIM_LOGIN, Config, parse_args
from .fade import FADE_DEFAULT, FADE_MAX, FADE_MIN, blend, clamp_fade, held_opacity, opacity
from .filtering import SpotStore
from .layout import Scale, place_labels, ticks
from .pota_client import PotaPoller
from .radio_client import STALE_S, RadioListener, Tuned
from .radio_client import tune as tune_radio
from .settings import BW_KHZ_RANGE, CENTER_MHZ_RANGE
from .spotter_search import freshness
from .spotters_window import SpottersWindow, style_spotters
from .theme import (
    BG, CANVAS_BG, CANVAS_BORDER, FIELD_BORDER, AXIS, AXIS_DOT, MUTED, INK, TEAL, RADIO, RBN_TEXT,
    POTA_TEXT, TICK_TEXT, STATUS, FONT_HEADING, FONT_READOUT, FONT_UNIT, FONT_LABEL, FONT_FIELD,
    FONT_SOURCE, FONT_TICK,
)
from .spots import Spot

ICON = Path(__file__).resolve().parent / "app.ico"   # drawn by scripts/make_icon.py

DEFAULTS = {"center_mhz": 14.050, "bw_khz": 50.0, "spotters": "Regional", "fade_min": FADE_DEFAULT}
MIN_SIZE = (300, 600)
OPEN_SIZE = (375, 1380)       # client area of figures/screenshot.png (375 x 1417 incl. 37-px title bar)

# Client-px placement (x, y, relative widths) tuned with scripts/measure_layout.py.
G = {
    "heading": dict(x=9, y=6),
    "readout": dict(x=9, y=28),
    "mhz": dict(x=168, y=68),
    "callsign": dict(relx=1.0, x=-10, y=30, anchor="ne"),
    "spotters": dict(relx=1.0, x=-10, y=62, anchor="ne"),
    "label_l1": dict(x=9, y=102),
    "label_r1": dict(relx=0.5, x=4, y=102),
    "field_l1": dict(x=10, y=125, relwidth=0.5, width=-15.5, height=30),
    "field_r1": dict(relx=0.5, x=4.5, y=125, relwidth=0.5, width=-14.5, height=30),
    "label_l2": dict(x=9, y=155),
    "label_r2": dict(relx=0.5, x=4, y=155),
    "field_l2": dict(x=10, y=177, relwidth=0.5, width=-15.5, height=28),
    "field_r2": dict(relx=0.5, x=4.5, y=177, relwidth=0.5, width=-14.5, height=28),
    "dot_l": dict(x=10, y=216),
    "dot_r": dict(relx=1.0, x=-23, y=216),
    "rbn": dict(x=27, y=212),
    "khz": dict(relx=0.5, x=0, y=214, anchor="n"),
    "pota": dict(relx=1.0, x=-28, y=212, anchor="ne"),
    "canvas": dict(x=11, y=238, relwidth=1.0, width=-22, relheight=1.0, height=-249),
}

# Canvas coordinates include its 1-px highlight border: canvas x 0 = client x 11.
LABEL_H = 28                  # callsign row pitch (screenshot: KI5O/KI5OEZ/K4FT/NN0D 28 px apart)
AXIS_X = 59                   # client x 70
TOP_PAD, BOTTOM_PAD = 17, 15  # end ticks at client y 255 and 1354 (canvas y 17, h − 15)
RIGHT_SCALE_INSET = 12        # 5 px more than the screenshot: room for the radio pointer


def screen_area(root: tk.Tk) -> tuple[int, int, int, int]:
    """(x, y, width, height) of the desktop across all monitors. Tk reports only the
    primary monitor on Windows, which would drop a window saved on a second monitor."""
    if sys.platform == "win32":
        try:
            import ctypes
            m = ctypes.windll.user32.GetSystemMetrics
            area = (m(76), m(77), m(78), m(79))   # SM_X/Y/CX/CYVIRTUALSCREEN
            if area[2] > 0 and area[3] > 0:
                return area
        except (AttributeError, OSError):
            pass
    return (0, 0, root.winfo_screenwidth(), root.winfo_screenheight())


def set_taskbar_identity() -> None:
    """Give the app its own taskbar button and icon instead of sharing Python's."""
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("jcarter-labs.synthetic-panadapter")
        except (AttributeError, OSError):
            pass


def dot_image(root: tk.Misc, color: str, size: int = 9) -> tk.PhotoImage:
    """A filled circle with a transparent background, for buttons and table rows."""
    im, c = tk.PhotoImage(master=root, width=size, height=size), (size - 1) / 2
    for y in range(size):
        for x in range(size):
            if (x - c) ** 2 + (y - c) ** 2 <= (size / 2) ** 2:
                im.put(color, (x, y))
    return im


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
                 pota_url: str | None = None, pota_period: float = 60.0, connect: bool = True,
                 saved: dict | None = None, settings_file: Path | None = None):
        self.root, self.cfg = root, cfg
        self.saved = settings.clean(saved or {})
        self.settings_file = settings_file      # None: nothing is saved on close
        self.spotter_data = (settings_file or settings.settings_path()).parent / "rbn"
        self.spotters_window: SpottersWindow | None = None
        self.spotters_at: dict | None = self.saved.get("spotters_window")    # where it was last seen
        self.callsign_window: CallsignWindow | None = None
        self.fixed_cluster = cluster_addr is not None    # simulator: never switch to a live cluster
        self.rbn_status = "trying"
        self.rbn_reason = ""         # why the cluster connection was lost, until it is back
        self.q: queue.Queue = queue.Queue()
        self.store = SpotStore()
        self.pota_spots: list[Spot] = []
        self.pota_listed = False     # True while the latest POTA poll succeeded
        self.center_mhz = self.saved.get("center_mhz", DEFAULTS["center_mhz"])
        self.bw_khz = self.saved.get("bw_khz", DEFAULTS["bw_khz"])
        self.now = lambda: datetime.now(timezone.utc)
        self.drawn: list[Drawn] = []
        self.item_call: dict[int, str] = {}
        self.copied: str | None = None
        self.radio: RadioListener | None = None
        self.radio_state = "waiting"            # "waiting", "tuned", "lost" (N1MM has no radio) or "blocked"
        self.tuned: Tuned | None = None         # None: unknown, or too old to show
        self._tuned_at = 0.0
        self._build()
        self.cluster = self.pota = None
        if connect:
            self.cluster_addr = cluster_addr
            host, port = self._address()
            self.cluster = ClusterClient(self.q, cfg.login, cfg.regional, host=host, port=port)
            self.pota = PotaPoller(self.q, **({"url": pota_url} if pota_url else {}), period=pota_period)

    # --- widgets -------------------------------------------------------------------
    def _build(self) -> None:
        """Widgets placed at client-px positions measured from figures/screenshot.png
        (specs/screen_list.json). Columns use relative widths, so the window resizes."""
        r = self.root
        r.title("DX Spotter")
        try:
            r.iconbitmap(str(ICON))
        except tk.TclError:
            pass    # missing file, or a platform without .ico support: keep Tk's icon
        r.configure(bg=BG)
        r.geometry(f"{OPEN_SIZE[0]}x{OPEN_SIZE[1]}")
        if "window" in self.saved:
            r.geometry(settings.place_window(self.saved["window"], screen_area(r), MIN_SIZE))
        r.minsize(*MIN_SIZE)
        r.protocol("WM_DELETE_WINDOW", self.close)
        st = ttk.Style(r)
        st.theme_use("clam")
        st.configure("TLabel", background=BG, foreground=MUTED, font=FONT_LABEL)
        st.configure("TFrame", background=BG)
        for w in ("TEntry", "TCombobox", "TSpinbox"):
            st.configure(w, fieldbackground="#ffffff", background="#ffffff", foreground=INK,
                         bordercolor=FIELD_BORDER, lightcolor="#ffffff", darkcolor="#ffffff",
                         arrowcolor=MUTED, padding=(4, 2), font=FONT_FIELD)
            st.map(w, bordercolor=[("focus", TEAL)], lightcolor=[("focus", "#ffffff")], darkcolor=[("focus", "#ffffff")],
                   fieldbackground=[("readonly", "#ffffff")], foreground=[("readonly", INK)])
        st.configure("TRadiobutton", background=BG, foreground=INK)
        st.map("TRadiobutton", background=[("active", BG)], foreground=[("disabled", AXIS_DOT)])
        st.configure("TButton", background="#ffffff", foreground=INK, bordercolor=FIELD_BORDER,
                     lightcolor="#ffffff", darkcolor="#ffffff")
        st.map("TButton", background=[("disabled", BG), ("active", CANVAS_BORDER)],
               foreground=[("disabled", AXIS_DOT)])
        style_spotters(st)

        def lab(text, **place):
            w = ttk.Label(r, text=text)
            w.place(**place)
            return w

        ttk.Label(r, text="SYNTHETIC PANADAPTER", foreground=MUTED, font=FONT_HEADING).place(**G["heading"])
        self.readout = ttk.Label(r, text="", foreground=TEAL, font=FONT_READOUT)
        self.readout.place(**G["readout"])
        self.mhz_label = ttk.Label(r, text="MHz", foreground=MUTED, font=FONT_UNIT)
        self.mhz_label.place(**G["mhz"])

        self.callsign_button = ttk.Button(r, command=self.open_callsign)
        self.callsign_button.place(**G["callsign"])
        self._set_callsign_text()
        self.due_dot = dot_image(r, STATUS["trying"])
        self.spotters_button = ttk.Button(r, text="Spotters…", command=self.open_spotters)
        self.spotters_button.place(**G["spotters"])
        self.mark_due()

        lab("Center (MHz)", **G["label_l1"])
        lab("Bandwidth (kHz)", **G["label_r1"])
        self.center_var = tk.StringVar(value=f"{self.center_mhz:.3f}")
        self.bw_var = tk.StringVar(value=f"{self.bw_khz:g}")
        self.center_entry = ttk.Entry(r, textvariable=self.center_var, font=FONT_FIELD)
        self.center_entry.place(**G["field_l1"])
        self.bw_entry = ttk.Entry(r, textvariable=self.bw_var, font=FONT_FIELD)
        self.bw_entry.place(**G["field_r1"])
        for w in (self.center_entry, self.bw_entry):
            w.bind("<Return>", lambda e: self.apply_entries())
            w.bind("<FocusOut>", lambda e: self.apply_entries())

        lab("DX spotters", **G["label_l2"])
        lab("Fade time", **G["label_r2"])
        self.spotters_var = tk.StringVar(value=self.saved.get("spotters", DEFAULTS["spotters"]))
        self.spotters_box = ttk.Combobox(r, textvariable=self.spotters_var, values=SELECTIONS,
                                         state="readonly", font=FONT_FIELD)
        self.spotters_box.place(**G["field_l2"])
        self.spotters_box.bind("<<ComboboxSelected>>", lambda e: self.redraw())
        self.fade_var = tk.StringVar(value=f"{self.saved.get('fade_min', DEFAULTS['fade_min'])} min")
        self.fade_box = ttk.Spinbox(r, textvariable=self.fade_var, state="readonly", command=self.redraw,
                                    values=tuple(f"{m} min" for m in range(FADE_MIN, FADE_MAX + 1)),
                                    font=FONT_FIELD)
        self.fade_box.place(**G["field_r2"])

        self.dots: dict[str, tuple[tk.Canvas, int]] = {}
        self.dots["rbn"] = self._dot(r)
        self.dots["rbn"][0].place(**G["dot_l"])
        self.dots["pota"] = self._dot(r)
        self.dots["pota"][0].place(**G["dot_r"])
        ttk.Label(r, text="RBN", foreground=INK, font=FONT_SOURCE).place(**G["rbn"])
        self.khz_label = ttk.Label(r, text="kHz", foreground=MUTED, font=FONT_TICK)
        self.khz_label.place(**G["khz"])
        ttk.Label(r, text="POTA", foreground=TEAL, font=FONT_SOURCE).place(**G["pota"])

        self.canvas = tk.Canvas(r, bg=CANVAS_BG, highlightthickness=1, highlightbackground=CANVAS_BORDER,
                                highlightcolor=CANVAS_BORDER, bd=0)
        self.canvas.place(**G["canvas"])
        self.canvas.bind("<Configure>", lambda e: self.redraw())
        self.canvas.bind("<Button-1>", self.on_tune)
        self.canvas.tag_bind("call", "<Button-3>", self.on_copy)
        self.canvas.tag_bind("call", "<Enter>", lambda e: self.canvas.configure(cursor="hand2"))
        self.canvas.tag_bind("call", "<Leave>", lambda e: self._map_cursor())
        self._set_readout()

    def _dot(self, parent) -> tuple[tk.Canvas, int]:
        c = tk.Canvas(parent, width=12, height=12, bg=BG, highlightthickness=0, bd=0)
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

    def values(self) -> dict:
        """Current settings, in the form settings.save writes."""
        r = self.root
        r.update_idletasks()
        vals = {
            "center_mhz": self.center_mhz, "bw_khz": self.bw_khz,
            "spotters": self.spotters_var.get(), "fade_min": self.fade_min,
            "local": self.cfg.local, "regional_only": self.cfg.regional_only,
            "bands": self.cfg.bands, "cluster": self.cfg.cluster, "locations": self.cfg.locations,
            "radio": self.cfg.radio, "radio_port": self.cfg.radio_port,
            "click_tune": self.cfg.click_tune,
            "window": {"w": r.winfo_width(), "h": r.winfo_height(), "x": r.winfo_x(), "y": r.winfo_y()},
        }
        vals |= {k: getattr(self.cfg, k) for k in ("added", "removed") if getattr(self.cfg, k)}
        if self.cfg.grid:
            vals["grid"] = self.cfg.grid
        if self.cfg.login and self.cfg.login != SIM_LOGIN:   # the --sim placeholder is not saved
            vals["login"] = self.cfg.login
        if self.spotters_window:
            self.spotters_window.note_place()
        if self.spotters_at:
            vals["spotters_window"] = self.spotters_at
        return vals

    def open_spotters(self) -> None:
        if self.spotters_window is None:
            self.spotters_window = SpottersWindow(self)
        self.spotters_window.show()

    def mark_due(self) -> None:
        """An amber dot on the Spotters button while the spotter data needs an update."""
        due = freshness(self.spotter_data).due
        self.spotters_button.configure(image=self.due_dot if due else "", compound="left" if due else "none",
                                        width=-8 if due else -11)      # -11 is the theme's own minimum

    def change_spotters(self, **values) -> bool:
        """Use new spotter lists, search fields or locations (Config field names) now and
        save them. False if they could not be saved."""
        before = self.cfg.regional
        for name, v in values.items():
            setattr(self.cfg, name, v)
        if self.cluster and self.cfg.regional != before:
            self.cluster.set_spotters(self.cfg.regional)
        self.redraw()
        return self._save()

    def _address(self) -> tuple[str, int]:
        c = CLUSTERS[self.cfg.cluster]
        return self.cluster_addr or (c.host, c.port)

    def _set_callsign_text(self) -> None:
        self.callsign_button.configure(text=self.cfg.login or "Set callsign")

    def open_callsign(self) -> None:
        if self.callsign_window is None or not self.callsign_window.winfo_exists():
            self.callsign_window = CallsignWindow(self)
        self.callsign_window.lift()

    def set_station(self, login: str | None = None, cluster: str | None = None) -> bool:
        """Use a new callsign or cluster now and save it. False if it could not be saved."""
        before = (self.cfg.login, self.cfg.cluster)
        self.cfg.login, self.cfg.cluster = login or self.cfg.login, cluster or self.cfg.cluster
        self._set_callsign_text()
        if self.cluster and self.cfg.login and (self.cfg.login, self.cfg.cluster) != before:
            self._set_rbn_status("trying", "")  # until the connection reports for itself
            self.cluster.set_station(self.cfg.login, *self._address())
            if self.cluster.ident is None:      # first start: it waited for a callsign
                self.cluster.start()
        return self._save()

    def _save(self) -> bool:
        if self.settings_file is None:
            return True
        try:
            settings.save(self.settings_file, self.values())
        except OSError:
            return False
        return True

    def close(self) -> None:
        """Window close: save settings (a failed write must not block closing), then quit."""
        if self.settings_file is not None:
            try:
                self.apply_entries()        # an edit not yet confirmed with Enter still counts
                settings.save(self.settings_file, self.values())
            except OSError:
                pass
        self.root.destroy()

    def set_status(self, src: str, status: str) -> None:
        c, oid = self.dots[src]
        c.itemconfigure(oid, fill=STATUS[status])

    def status_color(self, src: str) -> str:
        c, oid = self.dots[src]
        return c.itemcget(oid, "fill")

    # --- data ------------------------------------------------------------------------
    def start(self) -> None:
        if self.cluster:
            self.set_radio(self.cfg.radio)
            self.pota.start()
            if self.cfg.login:
                self.cluster.start()
            else:
                self._set_rbn_status("down")
                self.root.after(300, self.open_callsign)
        self.root.after(100, self._drain_loop)
        self.root.after(1000, self._tick_loop)
        self.root.after(3_600_000, self._due_loop)

    def stop(self) -> None:
        if self.cluster:
            self.cluster.stop()
            self.pota.stop()
        if self.radio:
            self.radio.stop()

    # --- radio -----------------------------------------------------------------------
    def set_radio(self, on: bool) -> bool:
        """Listen for the radio's frequency, or stop. False if the choice could not be saved."""
        changed = on != self.cfg.radio
        self.cfg.radio = on
        if self.radio:
            self.radio.stop()
            self.radio = None
        self._set_tuned("waiting", None)
        if on and self.cluster:
            self.radio = RadioListener(self.q, self.cfg.radio_port)
            self.radio.start()
        return self._save() if changed else True

    def _set_tuned(self, state: str, tuned: Tuned | None) -> None:
        self.radio_state, self.tuned, self._tuned_at = state, tuned, time.monotonic()
        self.khz_label.configure(text=f"{tuned.khz:,.2f} kHz" if tuned else "kHz",
                                 foreground=RADIO if tuned else MUTED, font=FONT_SOURCE if tuned else FONT_TICK)
        self._map_cursor()
        if self.spotters_window:
            self.spotters_window.show_radio()

    # --- click to tune ---------------------------------------------------------------
    def set_click_tune(self, on: bool) -> bool:
        """False if the choice could not be saved."""
        self.cfg.click_tune = on
        self._map_cursor()
        return self._save()

    def _map_cursor(self) -> None:
        """A cross only while a click would tune the radio."""
        self.canvas.configure(cursor="crosshair" if self.cfg.click_tune and self.tuned else "")

    def on_tune(self, event) -> None:
        """Tune to the callsign's own spot, or on the empty map to the pointer. Only while N1MM
        reports a radio. The arrows move when N1MM reports the new frequency, not before."""
        if not (self.cfg.click_tune and self.tuned):
            return
        cur = self.canvas.find_withtag("current")
        khz = self.item_khz.get(cur[0]) if cur else None
        if khz is None:
            khz = round(self.scale.khz(event.y), 1)
            if not self.scale.contains(khz):
                return
        try:
            tune_radio(khz, self.tuned.nr, self.cfg.tune_port)
        except OSError:
            pass                    # the arrows stay where they are

    def _set_rbn_status(self, status: str, reason: str | None = None) -> None:
        """The reason stays through later attempts, so there is time to read it."""
        self.rbn_status = status
        if status == "live" or reason is not None:
            self.rbn_reason = reason or ""
        self.set_status("rbn", status)
        if self.spotters_window:
            self.spotters_window.show_connection()

    def drain(self) -> bool:
        changed = False
        try:
            while True:
                src, status, payload = self.q.get_nowait()
                if src == "spotters":
                    if self.spotters_window:
                        self.spotters_window.handle(status, payload)
                elif src == "radio":
                    if self.radio:              # not a late message after it was turned off
                        state = {"ready": "waiting", "blocked": "blocked"}.get(status, "tuned" if payload else "lost")
                        self._set_tuned(state, payload)
                        changed = True
                elif status in STATUS:
                    if src == "rbn":
                        self._set_rbn_status(status, payload if status == "down" else None)
                    else:
                        self.set_status(src, status)
                    if src == "pota" and status == "live" and payload is not None:
                        self.pota_spots = payload
                        self.pota_listed = True
                        changed = True
                    elif src == "pota" and status == "down":
                        self.pota_listed = False      # last list is stale: normal expiry again
                        changed = True
                elif status == "switched":      # held spots came through the old login or cluster
                    self.store = SpotStore()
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

    def _due_loop(self) -> None:        # the app may stay open for days
        self.mark_due()
        self.root.after(3_600_000, self._due_loop)

    def _tick_loop(self) -> None:
        if self.tuned and time.monotonic() - self._tuned_at > STALE_S:
            self._set_tuned("waiting", None)    # never show an old frequency as current
        self.redraw()
        if self.spotters_window:
            self.spotters_window.show_activity()
        self.root.after(1000, self._tick_loop)

    # --- drawing ---------------------------------------------------------------------
    def visible(self) -> tuple[list[tuple[str, float, datetime]], list[tuple[str, float, datetime]]]:
        """(rbn, pota) as (call, kHz, time) inside the span and not yet faded out.
        POTA spots stay (at the fade floor) as long as the latest successful POTA poll
        lists them; after a failed poll they expire like RBN spots."""
        now, sc, fade = self.now(), self.scale, self.fade_min
        sel = self.cfg.spotters(self.spotters_var.get())
        rbn = [(m.call, m.khz, m.time) for m in self.store.view(sel, now, (sc.lo, sc.hi))
               if sc.contains(m.khz) and opacity(m.time, now, fade) is not None]
        latest: dict[str, Spot] = {}
        for s in self.pota_spots:
            if sc.contains(s.khz) and (self.pota_listed or opacity(s.time, now, fade) is not None):
                if s.call not in latest or s.time > latest[s.call].time:
                    latest[s.call] = s
        pota = [(s.call, s.khz, s.time) for s in latest.values()]
        return rbn, pota

    def redraw(self) -> None:
        cv = self.canvas
        cv.delete("all")
        self.drawn, self.item_call, self.item_khz = [], {}, {}
        w, h = cv.winfo_width(), cv.winfo_height()
        if w < 50 or h < 50:
            return
        sc, now, fade = self.scale, self.now(), self.fade_min
        font_tick = ("Segoe UI", 10)
        font_call = ("Segoe UI Semibold", 13)
        xr = w - RIGHT_SCALE_INSET
        cv.create_line(AXIS_X, sc.y_top - 1, AXIS_X, sc.y_bottom + 2, fill=AXIS, width=3, tags=("axis",))
        majors, minors = ticks(sc)
        for f in majors:
            y = sc.y(f)
            cv.create_line(AXIS_X - 8, y, AXIS_X - 1, y, fill=AXIS_DOT, tags=("tick",))
            cv.create_text(AXIS_X - 12, y, text=f"{f:g}", anchor="e", fill=TICK_TEXT, font=font_tick, tags=("ticklabel",))
            cv.create_line(xr - 8, y, xr - 1, y, fill=AXIS, tags=("rtick",))
        for f in minors:
            y = sc.y(f)
            cv.create_line(AXIS_X + 2, y, AXIS_X + 6, y, fill=AXIS, tags=("minor",))
            cv.create_line(xr - 8, y, xr - 1, y, fill=AXIS, tags=("rtick",))
        if self.tuned:
            self._radio_marker(sc, xr)
        rbn, pota = self.visible()
        self._column(rbn, "rbn", RBN_TEXT, AXIS_X, +1, sc, now, fade, font_call)
        self._column(pota, "pota", POTA_TEXT, xr, -1, sc, now, fade, font_call)

    def _radio_marker(self, sc: Scale, xr: float) -> None:
        """A pointer on each scale, from the outside, clear of the callsigns and of the
        frequencies on the left. Drawn first, so spot dots stay visible on top. Hollow: the
        transmit frequency when split. Off the map: an arrow at that end."""
        cv, t = self.canvas, self.tuned
        for khz, fill in ((t.tx_khz, CANVAS_BG), (t.khz, RADIO)):
            if khz is None:
                continue
            if sc.contains(khz):
                y = sc.y(khz)
                for x, out in ((AXIS_X, -1), (xr, +1)):
                    tip, back = x - out * 6, x + out * 10
                    cv.create_polygon(tip, y, back, y - 9, back, y + 9, fill=fill, outline=RADIO, tags=("radio",))
            elif khz == t.khz:
                up = sc.y(khz) < sc.y_top
                y, d = (3, 9) if up else (sc.y_bottom + 13, -9)
                cv.create_polygon(AXIS_X, y, AXIS_X - 6, y + d, AXIS_X + 6, y + d, fill=RADIO, outline=RADIO,
                                  tags=("radio", "radio_off_map"))

    def _column(self, spots, source, color, x_scale, direction, sc, now, fade, font) -> None:
        cv = self.canvas
        targets = [sc.y(k) for _, k, _ in spots]
        prio = [t.timestamp() for _, _, t in spots]
        placed = place_labels(targets, LABEL_H, sc.y_top - LABEL_H / 2, sc.y_bottom + LABEL_H / 2, prio)
        # screenshot: RBN text starts 18 px right of the axis; POTA text ends 16 px left of its dots
        x_text = x_scale + direction * (18 if direction > 0 else 16)
        x_elbow = x_scale + direction * 11
        for (call, khz, t), ty, ly in zip(spots, targets, placed):
            if ly is None:
                continue
            if source == "pota" and self.pota_listed:
                a = held_opacity(t, now, fade)
            else:
                a = opacity(t, now, fade) or 0.0
            fg = blend(color, CANVAS_BG, a)
            line = blend(AXIS_DOT, CANVAS_BG, a)
            cv.create_line(x_scale, ty, x_elbow, ly, x_text - direction * 4, ly, fill=line, tags=("leader", source))
            cv.create_oval(x_scale - 3, ty - 3, x_scale + 3, ty + 3, fill=line, outline="", tags=("spotdot", source))
            tid = cv.create_text(x_text, ly, text=call, anchor="w" if direction > 0 else "e",
                                 fill=fg, font=font, tags=("call", source))
            self.item_call[tid], self.item_khz[tid] = call, khz
            self.drawn.append(Drawn(call, source, khz, ty, ly, fg))

    # --- clipboard -------------------------------------------------------------------
    def on_copy(self, event=None) -> None:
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
    path = settings.settings_path()
    saved = settings.load(path)
    settings.apply_to_config(cfg, saved)
    if cfg.sim and not cfg.login:
        cfg.login = SIM_LOGIN
    set_taskbar_identity()
    if not cfg.sim:             # the simulator logs in nowhere, so it may run beside the app
        first = single_instance.may_start()
        if first == "stuck":
            from tkinter import messagebox
            messagebox.showwarning("DX Spotter", "DX Spotter is already running but shows no window. End "
                                   "“pythonw” in Task Manager, or restart the computer, then start it again.")
        if first != "start":
            return 0
    root = tk.Tk()
    sims = []
    cluster_addr = pota_url = None
    if cfg.sim:
        from synthetic_panadapter.sim.arcluster_sim import ArClusterSim
        from synthetic_panadapter.sim.pota_sim import PotaSim
        from synthetic_panadapter.sim.radio_sim import RadioSim
        a, p = ArClusterSim(rate=2, loop=True).start(), PotaSim(restamp=True).start()
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.bind(("127.0.0.1", 0))
            cfg.radio_port = s.getsockname()[1]     # a free port: N1MM's is left to the real app
        n = RadioSim(cfg.radio_port)
        cfg.tune_port = n.tune_port                 # clicks must not reach the real radio
        n.start()
        sims = [a, p, n]
        cluster_addr, pota_url = ("127.0.0.1", a.port), p.url
    app = App(root, cfg, cluster_addr, pota_url, saved=saved, settings_file=path)
    if not cfg.sim:
        single_instance.mark(root)
    app.start()
    try:
        root.mainloop()
    finally:
        app.stop()
        for s in sims:
            s.close()
    return 0
