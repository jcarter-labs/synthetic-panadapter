"""The Spotters window: cluster, spotter list, live activity and spotter data.

Every change takes effect at once and is saved; Undo takes back the latest list or location
change. The window always shows what is in use, so nothing waits for an Apply. Searches use
saved data only and take well under a second. The download runs in one background thread and
reports ("spotters", status, payload) through the app's queue; it starts only from the button.
"""
from __future__ import annotations

import threading
import tkinter as tk
from datetime import timezone
from tkinter import ttk

from . import spotter_search as search
from .cluster_parser import spotter_filter_command
from .clusters import CLUSTERS, REGIONS, near_region
from .config import valid_call
from .settings import MAX_LOCATIONS, MAX_NAME, place_window
from .theme import (AXIS, AXIS_DOT, BG, CANVAS_BG, CANVAS_BORDER, DUE_BG, FIELD_BORDER, FONT_ROW, FONT_SECTION,
                    FONT_SMALL, INK, MUTED, RADIO, RBN_TEXT, SELECTED, STATUS, TEAL, WARN_BG,
                    set_icon)

COLUMNS = (("km", "km", 58), ("miles", "Miles", 58), ("uptime", "Uptime, 7 days", 98), ("spots", "Spots/day", 74),
           ("heard", "Heard, 15 min", 94), ("last", "Last spot", 80))
CALL_WIDTH = 126
WIDTH = CALL_WIDTH + sum(c[2] for c in COLUMNS)
ROW_HEIGHT, MAX_ROWS = 23, 20
CLUSTER_DELAY_MS = 1000         # passing over a button with the arrow keys must not log in
UNDO_FIELDS = ("local", "regional_only", "grid", "bands", "added", "removed", "locations")


def style_spotters(st: ttk.Style) -> None:
    st.configure("Panel.TFrame", background=CANVAS_BG)
    st.configure("Panel.TLabel", background=CANVAS_BG, foreground=INK, font=FONT_ROW)
    st.configure("PanelMuted.TLabel", background=CANVAS_BG, foreground=MUTED, font=FONT_ROW)
    st.configure("Section.TLabel", font=FONT_SECTION)
    st.configure("Small.TLabel", font=FONT_SMALL)
    st.configure("Field.TLabel", font=FONT_ROW)
    st.configure("Panel.TRadiobutton", background=CANVAS_BG, foreground=INK, font=FONT_ROW, indicatorforeground=TEAL)
    st.map("Panel.TRadiobutton", background=[("active", CANVAS_BG)], foreground=[("disabled", AXIS_DOT)])
    st.configure("Radio.TCheckbutton", background=BG, foreground=INK, font=FONT_ROW)
    st.map("Radio.TCheckbutton", background=[("active", BG)])
    chosen = [("selected", TEAL), ("active", CANVAS_BORDER)]
    st.configure("Chip.Toolbutton", background=CANVAS_BG, foreground=MUTED, bordercolor=FIELD_BORDER, relief="solid",
                 lightcolor=CANVAS_BG, darkcolor=CANVAS_BG, padding=(7, 4), font=FONT_ROW, anchor="center")
    st.map("Chip.Toolbutton", background=chosen, lightcolor=chosen, darkcolor=chosen, relief=[],
           foreground=[("selected", CANVAS_BG)])
    st.configure("Due.TButton", background=DUE_BG, lightcolor=DUE_BG, darkcolor=DUE_BG, bordercolor=STATUS["trying"])
    st.map("Due.TButton", background=[("active", "#ffe58a")])
    st.configure("Spotters.Treeview", background=CANVAS_BG, fieldbackground=CANVAS_BG, foreground=INK, borderwidth=0,
                 bordercolor=CANVAS_BG, lightcolor=CANVAS_BG, darkcolor=CANVAS_BG, rowheight=ROW_HEIGHT,
                 font=FONT_ROW, indent=0)
    st.layout("Spotters.Treeview", [("Treeview.treearea", {"sticky": "nswe"})])
    st.layout("Spotters.Treeview.Item", [("Treeitem.padding", {"sticky": "nswe", "children": [
        ("Treeitem.image", {"side": "left", "sticky": ""}), ("Treeitem.text", {"side": "left", "sticky": ""})]})])
    st.configure("Spotters.Treeview.Item", padding=(4, 0))
    st.map("Spotters.Treeview", background=[("selected", SELECTED)], foreground=[("selected", INK)])
    st.configure("Spotters.Treeview.Heading", background=CANVAS_BG, foreground=MUTED, font=FONT_SMALL, relief="flat",
                 borderwidth=0, padding=(4, 3))
    st.map("Spotters.Treeview.Heading", background=[("active", CANVAS_BG)], relief=[("active", "flat")])
    st.configure("Spotters.Horizontal.TProgressbar", background=TEAL, troughcolor=CANVAS_BORDER, borderwidth=0,
                 lightcolor=TEAL, darkcolor=TEAL, bordercolor=CANVAS_BORDER, thickness=6)


def count(n: int, what: str) -> str:
    return f"{n} {what}{'' if n == 1 else 's'}"


class SpottersWindow(tk.Toplevel):
    def __init__(self, app):
        super().__init__(app.root, bg=BG, padx=14, pady=10)
        self.withdraw()                 # set_icon would show it before show() has placed it
        from .app import dot_image      # not at the top: app imports this module
        self.app, self.data = app, app.spotter_data
        self.busy, self.cancel = False, threading.Event()
        self.progress = (0, 0)
        self.undo_state: dict | None = None
        self.rows: list[dict] = []
        self._cluster_job: str | None = None
        self.on, self.off = dot_image(self, STATUS["live"]), dot_image(self, AXIS)
        self.title("Spotters")
        set_icon(self)
        self.resizable(False, False)
        self.protocol("WM_DELETE_WINDOW", self.hide)
        self.bind("<Escape>", lambda e: self.hide())
        self._build_cluster()
        self._build_search()
        self._build_list()
        self._build_data()
        self._build_radio()
        self.reset()

    # --- widgets -------------------------------------------------------------------
    def _section(self, text: str, above: int = 9) -> None:
        ttk.Label(self, text=text, style="Section.TLabel").pack(anchor="w", pady=(above, 3))

    def _panel(self, padx: int = 10, pady: int = 7) -> tk.Frame:
        f = tk.Frame(self, bg=CANVAS_BG, highlightbackground=CANVAS_BORDER, highlightthickness=1, padx=padx, pady=pady)
        f.pack(fill="x")
        return f

    def _build_cluster(self) -> None:
        self._section("CLUSTER", above=0)
        box = self._panel()
        self.cluster_var = tk.StringVar(self)
        self.region_labels: dict[str, ttk.Label] = {}
        self.radios: dict[str, ttk.Radiobutton] = {}
        for col, region in enumerate(REGIONS):
            box.columnconfigure(col, weight=1, uniform="region")
            lab = self.region_labels[region] = ttk.Label(box, style="PanelMuted.TLabel")
            lab.grid(row=0, column=col, sticky="w")
            for i, (name, c) in enumerate((n, c) for n, c in CLUSTERS.items() if c.region == region):
                b = self.radios[name] = ttk.Radiobutton(box, text=f"{name}, {c.place}", value=name,
                                                        style="Panel.TRadiobutton", variable=self.cluster_var,
                                                        command=self._cluster_picked)
                b.grid(row=i + 1, column=col, sticky="w", pady=1)
        line = ttk.Frame(box, style="Panel.TFrame")
        line.grid(row=4, column=0, columnspan=2, sticky="ew", pady=(6, 0))
        self.state_dot = tk.Canvas(line, width=12, height=12, bg=CANVAS_BG, highlightthickness=0, bd=0)
        self.state_dot.create_oval(0, 0, 11, 11, outline="", tags="dot")
        self.state_dot.pack(side="left", padx=(2, 7))
        self.connection = ttk.Label(line, style="Panel.TLabel")
        self.connection.pack(side="left")
        self.callsign_button = ttk.Button(line, text="Set callsign", command=self.app.open_callsign)
        # Always two lines high, so a lost connection does not move the controls below.
        self.reason = tk.Label(box, bg=CANVAS_BG, fg=MUTED, font=FONT_SMALL, height=2, anchor="nw", justify="left",
                               wraplength=WIDTH - 50)
        self.reason.grid(row=5, column=0, columnspan=2, sticky="ew", padx=(19, 0))

    def _build_search(self) -> None:
        self._section("SPOTTERS NEAR YOU")
        top = ttk.Frame(self)
        top.pack(fill="x")
        ttk.Label(top, text="Grid square", style="Field.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Label(top, text="Bands (m)", style="Field.TLabel").grid(row=0, column=1, sticky="w", padx=(14, 0))
        self.grid_var = tk.StringVar(self)
        self.grid_entry = ttk.Entry(top, textvariable=self.grid_var, width=10)
        self.grid_entry.grid(row=1, column=0, sticky="nsw")
        self.grid_entry.bind("<Return>", lambda e: self.use_grid())
        self.grid_entry.bind("<FocusOut>", lambda e: self.use_grid(leaving=True))
        chips = ttk.Frame(top)
        chips.grid(row=1, column=1, sticky="w", padx=(14, 0))
        self.band_vars: dict[int, tk.BooleanVar] = {}
        self.band_buttons: dict[int, ttk.Checkbutton] = {}
        for b in search.VALID_BANDS:
            v = self.band_vars[b] = tk.BooleanVar(self)
            w = self.band_buttons[b] = ttk.Checkbutton(chips, text=str(b), variable=v, style="Chip.Toolbutton",
                                                       command=lambda b=b: self.toggle_band(b))
            w.pack(side="left")
        self.places = ttk.Frame(self, height=31)
        self.places.pack(fill="x", pady=(6, 0))
        self.places.pack_propagate(False)
        # Fixed height, so messages never move the controls below.
        self.notice = tk.Frame(self, bg=BG, height=42, width=WIDTH)
        self.notice.pack(fill="x", pady=(6, 6))
        self.notice.pack_propagate(False)
        self.message = tk.Label(self.notice, bg=BG, fg=INK, font=FONT_ROW, justify="left", anchor="w", wraplength=WIDTH - 90)
        self.message.pack(side="left", padx=8)
        self.undo_button = ttk.Button(self.notice, text="Undo", width=7, command=self.undo)

    def _build_list(self) -> None:
        box = self._panel(padx=6, pady=4)
        self.table = ttk.Treeview(box, columns=[c[0] for c in COLUMNS], show="tree headings", selectmode="browse",
                                  style="Spotters.Treeview")
        self.table.heading("#0", text="Spotter", anchor="w")
        self.table.column("#0", width=CALL_WIDTH, stretch=False)
        for key, text, width in COLUMNS:
            self.table.heading(key, text=text, anchor="e")
            self.table.column(key, width=width, anchor="e", stretch=False)
        self.table.tag_configure("group", foreground=TEAL, font=FONT_SECTION)
        self.table.tag_configure("spotter", foreground=RBN_TEXT)
        self.table.tag_configure("removed", foreground=AXIS_DOT)
        self.scroll = ttk.Scrollbar(box, orient="vertical", command=self.table.yview)
        self.table.configure(yscrollcommand=self.scroll.set)
        self.table.pack(side="left", fill="x")
        self.table.bind("<<TreeviewSelect>>", lambda e: self._selection())
        self.table.bind("<Delete>", lambda e: self.remove_or_restore())
        self.summary = ttk.Label(self, style="Small.TLabel")
        self.summary.pack(anchor="w", pady=(3, 5))
        row = ttk.Frame(self)
        row.pack(fill="x")
        ttk.Label(row, text="Add spotter", style="Field.TLabel").pack(side="left")
        self.add_var = tk.StringVar(self)
        self.add_entry = ttk.Entry(row, textvariable=self.add_var, width=11)
        self.add_entry.pack(side="left", padx=6)
        self.add_entry.bind("<Return>", lambda e: self.add())
        ttk.Button(row, text="Add", width=6, command=self.add).pack(side="left")
        self.remove_button = ttk.Button(row, width=18, command=self.remove_or_restore)
        self.remove_button.pack(side="right")
        row = ttk.Frame(self)
        row.pack(fill="x", pady=(6, 0))
        ttk.Label(row, text="Copy filter command for another program", style="Field.TLabel").pack(side="left")
        self.copy_buttons = {}
        for name in ("Regional", "Local"):
            b = self.copy_buttons[name] = ttk.Button(row, text=f"Copy {name}", width=13, command=lambda n=name: self.copy_filter(n))
            b.pack(side="right", padx=(6, 0))

    def _build_data(self) -> None:
        self._section("SPOTTER DATA")
        box = self._panel()
        box.columnconfigure(0, weight=1)
        self.status = ttk.Label(box, style="Panel.TLabel", wraplength=WIDTH - 130, justify="left")
        self.status.grid(row=0, column=0, sticky="w")
        self.status2 = ttk.Label(box, style="PanelMuted.TLabel")
        self.status2.grid(row=1, column=0, sticky="w")
        self.bar = ttk.Progressbar(box, style="Spotters.Horizontal.TProgressbar")
        self.update_button = ttk.Button(box, text="Update", width=10, command=self.update_data)
        self.update_button.grid(row=0, column=1, rowspan=2, padx=(10, 0))

    def _build_radio(self) -> None:
        row = ttk.Frame(self)
        row.pack(fill="x", pady=(8, 0))
        self.radio_var = tk.BooleanVar(self)
        self.radio_box = ttk.Checkbutton(row, text="Show radio frequency", variable=self.radio_var,
                                         style="Radio.TCheckbutton", command=self._radio_picked)
        self.radio_box.pack(side="left")
        self.tune_var = tk.BooleanVar(self)
        self.tune_box = ttk.Checkbutton(row, text="Click to tune", variable=self.tune_var,
                                        style="Radio.TCheckbutton", command=self._tune_picked)
        self.tune_box.pack(side="left", padx=(12, 0))
        self.radio_text = ttk.Label(row, style="Small.TLabel")
        self.radio_text.pack(side="left", padx=(12, 0))

    def _radio_picked(self) -> None:
        if not self.app.set_radio(self.radio_var.get()):
            self._say("The radio choice is in use, but could not be saved for the next start.", error=True)

    def _tune_picked(self) -> None:
        if not self.app.set_click_tune(self.tune_var.get()):
            self._say("The tuning choice is in use, but could not be saved for the next start.", error=True)

    def show_radio(self) -> None:
        app, port = self.app, self.app.cfg.radio_port
        self.radio_var.set(app.cfg.radio)
        self.tune_var.set(app.cfg.click_tune)
        self.tune_box.state(["!disabled" if app.cfg.radio else "disabled"])     # needs N1MM's reports
        if not app.cfg.radio:
            text = ""
        elif app.tuned:
            text = f"{app.tuned.khz:,.2f} kHz from N1MM"
            if app.tuned.tx_khz:
                text += f", transmitting on {app.tuned.tx_khz:,.2f} kHz"
        else:
            text = {"lost": "N1MM is running but reports no radio connected.",
                    "blocked": f"Another program is using port {port}."}.get(
                app.radio_state, f"Waiting for N1MM (Broadcast Data tab: Radio, 127.0.0.1:{port})")
        self.radio_text.configure(text=text, foreground=RADIO if app.tuned else MUTED)

    # --- showing and hiding ----------------------------------------------------------
    def reset(self) -> None:
        """Everything as now in use."""
        self.undo_state = None
        self._say("" if self.app.cfg.grid else "Enter your grid square to find the spotters near you.")
        self.cluster_var.set(self.app.cfg.cluster)
        self._show_fields()
        self._show_list()
        self.show_connection()
        self.show_data()
        self.show_radio()

    def show(self) -> None:
        from .app import screen_area    # not at the top: app imports this module
        if not self.winfo_viewable():
            self.reset()
            at = self.app.spotters_at
            if at and self.state() != "iconic":     # a minimized window goes back by itself
                _, on_screen, xy = place_window(at, screen_area(self), (1, 1)).partition("+")
                main = self.app.root            # its monitor may be gone: then beside the main window
                self.geometry(f"+{xy}" if on_screen else f"+{main.winfo_x() + 40}+{main.winfo_y() + 40}")
        self.deiconify()
        self.lift()
        self.grid_entry.focus_set()

    def hide(self) -> None:
        if self._cluster_job:           # a choice the user can see is never dropped
            self._use_cluster()
        self.app._save()                # with the position; if that fails, this session still has it
        self.withdraw()

    def note_place(self) -> None:
        """Remember the position, unless the window is hidden or minimized."""
        if self.winfo_viewable():
            self.app.spotters_at = {"w": self.winfo_width(), "h": self.winfo_height(),
                                    "x": self.winfo_x(), "y": self.winfo_y()}

    def _say(self, text: str, error: bool = False, undo: bool = False) -> None:
        """Show a message. Undo appears only beside the change it takes back."""
        color = (WARN_BG if error else SELECTED) if text else BG
        self.notice.configure(bg=color)
        self.message.configure(text=text, bg=color)
        if undo:
            self.undo_button.pack(side="right", padx=8)
        else:
            self.undo_state = None
            self.undo_button.pack_forget()

    def _show_fields(self) -> None:
        cfg = self.app.cfg
        self.grid_var.set(cfg.grid)
        for b, v in self.band_vars.items():
            v.set(b in cfg.bands)
        near = near_region(cfg.grid)
        for region, lab in self.region_labels.items():
            lab.configure(text=region + (" (nearer you)" if region == near else ""))
        self._show_places()

    def _show_list(self) -> None:
        cfg, t = self.app.cfg, self.table
        self.rows = search.describe(cfg.regional, cfg.grid, cfg.bands, self.data)
        chosen = t.selection()
        t.delete(*t.get_children())
        shared = self._local_is_shared()
        local = [] if shared else [r for r in self.rows if r["call"] in cfg.local]
        far = [r for r in self.rows if r not in local]
        self._group(f"Local: {len(local) or 'none'}")
        for r in local:
            self._row(r)
        if far:
            self._group(f"Regional: {len(far)}" + ("" if shared else " more"))
            for r in far:
                self._row(r)
        if cfg.removed:
            self._group("Removed by you")
            for c in cfg.removed:
                t.insert("", "end", iid=c, text=f"  {c}", tags=("removed",))
        n = len(t.get_children())
        room = max(3, (self.winfo_screenheight() - 725) // ROW_HEIGHT)      # 725: all but the list; 3 fit 768
        rows = min(n, MAX_ROWS, room)
        t.configure(height=rows)
        self.scroll.pack_forget()
        if n > rows:
            self.scroll.pack(side="right", fill="y")
        if chosen and t.exists(chosen[0]):
            t.selection_set(chosen)
        self.show_activity()
        self._selection()

    def _group(self, text: str) -> None:
        self.table.insert("", "end", iid=f"group {text}", text=text, tags=("group",))

    def _row(self, r: dict) -> None:
        def num(v, form="{:,.0f}"):
            return "–" if v is None else form.format(v)
        miles = None if r["km"] is None else r["km"] / search.finder.KM_PER_MILE
        self.table.insert("", "end", iid=r["call"], text=f"  {r['call']}", image=self.off, tags=("spotter",),
                          values=(num(r["km"]), num(miles), num(r["uptime"], "{:.0%}"), num(r["spots"]), "", ""))

    def _local_is_shared(self) -> bool:
        """True if no spotter is within 100 km, so the Local list is a copy of the Regional one."""
        return (set(self.app.cfg.local) == set(self.app.cfg.regional) and any(r["km"] is not None for r in self.rows)
                and not any(r["km"] is not None and r["km"] <= search.LOCAL_KM for r in self.rows))

    def show_activity(self) -> None:
        """The live columns, from spots the app already holds. Called every second."""
        if not self.winfo_viewable() and self.state() == "withdrawn":
            return
        now, held = self.app.now(), self.app.store.activity(self.app.now())
        live, heard = self.app.rbn_status == "live", 0
        for r in self.rows:
            n, last = held.get(r["call"], (0, None))
            heard += bool(n)
            if last:
                minutes = max(0, int((now - last.astimezone(timezone.utc)).total_seconds() // 60))
                ago = f"{minutes} min ago" if minutes else "just now"
            else:
                ago = "not yet" if live else "–"
            self.table.set(r["call"], "heard", n if n or live else "–")
            self.table.set(r["call"], "last", ago)
            image = str(self.on if n else self.off)
            if self.table.item(r["call"], "image") not in (image, (image,), [image]):
                self.table.item(r["call"], image=image)
        text = (f"Heard {heard} of {len(self.rows)} in the last 15 minutes. A quiet spotter can mean a closed band."
                if live or heard else "Activity appears once the cluster is connected.")
        if self._local_is_shared():
            text = f"No spotter within 100 km: Local uses the Regional list. Heard {heard} of {len(self.rows)} in 15 minutes."
        self.summary.configure(text=text)

    def show_connection(self) -> None:
        app = self.app
        name = "the simulator" if app.fixed_cluster else app.cfg.cluster
        status = app.rbn_status
        if not app.cfg.login:
            status, text = "down", "Clusters require a callsign for login."
        elif self._cluster_job:
            status, text = "trying", f"Switching to {self.cluster_var.get()}…"
        else:
            text = {"live": f"Connected to {name} as {app.cfg.login}.", "trying": f"Connecting to {name}…",
                    "down": f"No connection to {name}. Trying again every 30 seconds, or choose another."}[status]
        self.connection.configure(text=text)
        self.reason.configure(text="" if self._cluster_job else app.rbn_reason)
        self.state_dot.itemconfigure("dot", fill=STATUS[status])
        if app.cfg.login:
            self.callsign_button.pack_forget()
        else:
            self.callsign_button.pack(side="left", padx=10)
        for b in self.radios.values():
            b.configure(state="disabled" if app.fixed_cluster else "normal")

    def show_data(self) -> None:
        f = search.freshness(self.data)
        button, style, second = "Update", "TButton", ""
        if self.busy:
            n, total = self.progress
            stopping = self.cancel.is_set()
            text = "Cancelling…" if stopping else f"Downloading day {min(n + 1, total)} of {total}." if total else "Checking for new data…"
            second = "" if stopping else "You can keep using the app."
            button = "Cancel"
            self.bar.configure(maximum=max(total, 1), value=n)
            self.bar.grid(row=2, column=0, columnspan=2, sticky="ew", pady=(6, 0))
        else:
            self.bar.grid_forget()
            if f.last is None:
                text = "No spotter data yet. Update downloads 7 days of activity from reversebeacon.net, in about a minute."
                style = "Due.TButton"
            else:
                text = f"Active spotter list downloaded last on {f.last:%d/%m/%y}. "
                if f.due:
                    text += "Spotter activity needs an update. Update now?"
                    style = "Due.TButton"
                else:
                    text += f"App will request update in {count(f.left, 'day')} to update spotter activity."
                second = f"Up to {count(f.missing, 'new day')} to download." if f.missing else "You have the newest data."
        self.status.configure(text=text)
        self.status2.configure(text=second)
        self.update_button.configure(text=button, style=style,
                                     state="disabled" if self.busy and self.cancel.is_set() else "normal")
        self.app.mark_due()

    # --- cluster -----------------------------------------------------------------------
    def _cluster_picked(self) -> None:
        if self._cluster_job:
            self.after_cancel(self._cluster_job)
        self._cluster_job = self.after(CLUSTER_DELAY_MS, self._use_cluster)
        if self.cluster_var.get() == self.app.cfg.cluster:
            self.after_cancel(self._cluster_job)
            self._cluster_job = None
        self.show_connection()

    def _use_cluster(self) -> None:
        self.after_cancel(self._cluster_job)
        self._cluster_job = None
        if not self.app.set_station(cluster=self.cluster_var.get()):
            self._say("The cluster is in use, but could not be saved for the next start.", error=True)
        self.show_connection()

    # --- changes to the list -------------------------------------------------------------
    def _change(self, message: str, **values) -> None:
        """Use and save new values, remembering the old ones for Undo."""
        cfg = self.app.cfg
        self.undo_state = {k: (dict if k == "locations" else type(getattr(cfg, k)))(getattr(cfg, k)) for k in UNDO_FIELDS}
        saved = self.app.change_spotters(**values)
        if cfg.given & {"local", "regional_only"} and {"local", "regional_only"} & set(values):
            message += " At the next start, --local or --regional replaces this list."
        if not saved:
            message += " It could not be saved and will be lost when the app closes."
        self._show_fields()
        self._show_list()
        self._say(message, undo=True)

    def undo(self) -> None:
        if not self.undo_state:
            return
        values, self.undo_state = self.undo_state, None
        saved = self.app.change_spotters(**values)
        self._show_fields()
        self._show_list()
        self._say("The last change was undone." + ("" if saved else " It could not be saved."))

    def _search(self, grid: str, bands: list[int], why: str = "", **values) -> bool:
        """Find and use the spotters for a grid square and bands."""
        cfg = self.app.cfg
        try:
            c = search.choose(grid, bands, self.data, cfg.removed, cfg.added)
        except search.FinderError as e:
            text = str(e)
            if search.freshness(self.data).last is None:
                # Remember the square, so the first update can make the list by itself.
                self._change(f"Grid square {grid} is set. Press Update below to download spotter data.",
                             grid=grid, bands=bands, **values)
                return False
            self._say(f"{text[0].upper()}{text[1:]}. The spotters in use have not changed.", error=True)
            return False
        old, new = set(cfg.regional), set(c.regional)
        parts = [f"{len(s)} {word}" for s, word in ((new - old, "added"), (old - new, "removed")) if s]
        text = f"{why}Using {count(len(new), 'spotter')} near {grid}: {', '.join(parts) or 'same spotters'}."
        self._change(" ".join([text, *c.notes]), local=c.local, regional_only=c.regional, grid=c.grid, bands=c.bands, **values)
        return True

    def use_grid(self, leaving: bool = False) -> None:
        cfg = self.app.cfg
        text = self.grid_var.get().strip()
        if leaving and text.lower() == cfg.grid.lower():
            return
        try:
            grid = search.check_grid(text)
        except ValueError:
            if text or not leaving:
                self._say("Enter a grid square such as CM87 or CM87vk. The spotters in use have not changed.", error=True)
            return
        self._search(grid, cfg.bands)

    def toggle_band(self, band: int) -> None:
        cfg = self.app.cfg
        bands = [b for b in search.VALID_BANDS if self.band_vars[b].get()]
        if not bands:
            self.band_vars[band].set(True)
            self._say("At least one band must stay selected.", error=True)
        elif not cfg.grid:
            self._change("Bands are set. Enter your grid square to find the spotters near you.", bands=bands)
        elif not self._search(cfg.grid, bands):
            self._show_bands()

    def _show_bands(self) -> None:
        for b, v in self.band_vars.items():
            v.set(b in self.app.cfg.bands)

    def _selected(self) -> str | None:
        chosen = self.table.selection()
        return chosen[0] if chosen and not chosen[0].startswith("group ") else None

    def _selection(self) -> None:
        call = self._selected()
        word = "Restore" if call in self.app.cfg.removed else "Remove"
        self.remove_button.configure(text=f"{word} {call}" if call else "Remove spotter", state="normal" if call else "disabled")

    def remove_or_restore(self) -> None:
        call, cfg = self._selected(), self.app.cfg
        if not call:
            return
        if call in cfg.removed:
            self._put_in(call, by_hand=False)
            return
        rest = [c for c in cfg.regional if c != call]
        if not rest:
            self._say("At least one spotter must stay in the list.", error=True)
            return
        km = next(r["km"] for r in self.rows if r["call"] == call)
        # An added call that RBN does not know is probably a typing error: do not keep it.
        removed = cfg.removed if call in cfg.added and km is None else [*cfg.removed, call]
        self._change(f"{call} removed. It stays out of later searches until you restore it." if call in removed else f"{call} removed.",
                     local=[c for c in cfg.local if c != call] or rest, regional_only=[c for c in cfg.regional_only if c != call],
                     added=[c for c in cfg.added if c != call], removed=removed)

    def add(self) -> None:
        call, cfg = self.add_var.get().strip().upper(), self.app.cfg
        call = call.removesuffix("-#")
        if not valid_call(call):
            self._say("Enter a spotter's callsign, such as W6YX or AK6RI-1.", error=True)
        elif call in cfg.regional:
            self.table.selection_set(call)
            self.table.see(call)
            self._say(f"{call} is already in the list.")
        elif self._put_in(call, by_hand=True):
            self.add_var.set("")

    def _put_in(self, call: str, by_hand: bool) -> bool:
        """Add or restore a spotter. A full list drops its last one that was not added by hand."""
        cfg = self.app.cfg
        row = search.describe([call], cfg.grid, cfg.bands, self.data)[0]
        calls, dropped = cfg.regional, None
        if len(calls) >= search.MAX_SPOTTERS:
            others = [c for c in calls if c not in cfg.added]
            if not others:
                self._say(f"The list is full with {search.MAX_SPOTTERS} spotters you added. Remove one first.", error=True)
                return False
            dropped = others[-1]
        shared, near = self._local_is_shared(), row["km"] is not None and row["km"] <= search.LOCAL_KM
        regional = [c for c in calls if c != dropped] + [call]
        local = [c for c in cfg.local if c != dropped]
        if near:
            local = [call] if shared else [*local, call]
        elif shared or not local:
            local = list(regional)
        text = f"{call} {'added' if by_hand else 'restored'}."
        if dropped:
            text += f" {dropped}, last in the list, made room: {search.MAX_SPOTTERS} is the most the app uses."
        if by_hand and row["km"] is None and cfg.grid and search.freshness(self.data).last:
            text += " It is not in the spotter data, so check the callsign."
        self._change(text, local=local, regional_only=regional, removed=[c for c in cfg.removed if c != call],
                     added=[*cfg.added, call] if by_hand else cfg.added)
        if self.table.exists(call):
            self.table.selection_set(call)
            self.table.see(call)
        return True

    # --- locations -----------------------------------------------------------------------
    def _show_places(self, naming: bool = False) -> None:
        cfg, row = self.app.cfg, self.places
        for w in row.winfo_children():
            w.destroy()
        ttk.Label(row, text="Location", style="Field.TLabel").pack(side="left", padx=(0, 8))
        if naming:
            var = tk.StringVar(self, value=next((n for n in ("Home", "Portable") if n not in cfg.locations), ""))
            ttk.Label(row, text=f"Name for {cfg.grid}", style="Field.TLabel").pack(side="left")
            e = self.name_entry = ttk.Entry(row, textvariable=var, width=12)
            e.pack(side="left", padx=6)
            e.bind("<Return>", lambda ev: self.save_location(var.get()))
            ttk.Button(row, text="Save", width=6, command=lambda: self.save_location(var.get())).pack(side="left")
            ttk.Button(row, text="Cancel", width=7, command=self._show_places).pack(side="left", padx=6)
            e.focus_set()
            e.select_range(0, "end")
            return
        self.place_buttons, here = {}, None
        self.place_var = tk.StringVar(self)
        for name, grid in cfg.locations.items():
            if grid == cfg.grid and here is None:
                here = name
                self.place_var.set(name)
            b = self.place_buttons[name] = ttk.Radiobutton(row, text=name, value=name, variable=self.place_var,
                                                           style="Chip.Toolbutton", command=lambda n=name: self.go_to(n))
            b.pack(side="left")
        text, command = (f"Forget {here}", lambda: self.forget(here)) if here else ("Save this grid…", lambda: self._show_places(True))
        self.place_button = ttk.Button(row, text=text, command=command, state="normal" if cfg.grid else "disabled")
        self.place_button.pack(side="left", padx=(8 if cfg.locations else 0, 0))

    def go_to(self, name: str) -> None:
        if not self._search(self.app.cfg.locations[name], self.app.cfg.bands):
            self._show_fields()

    def save_location(self, name: str) -> None:
        cfg, name = self.app.cfg, name.strip()
        if not name or len(name) > MAX_NAME or not name.isprintable():
            self._say(f"Enter a name of 1 to {MAX_NAME} characters, such as Home.", error=True)
        elif name not in cfg.locations and len(cfg.locations) >= MAX_LOCATIONS:
            self._say(f"{MAX_LOCATIONS} locations are saved already. Forget one first, or use its name.", error=True)
        else:
            self._change(f"{name} is saved as {cfg.grid}.", locations={**cfg.locations, name: cfg.grid})

    def forget(self, name: str) -> None:
        self._change(f"{name} is no longer saved. The spotters in use have not changed.",
                     locations={n: g for n, g in self.app.cfg.locations.items() if n != name})

    # --- copying ---------------------------------------------------------------------------
    def copy_filter(self, name: str) -> None:
        calls = self.app.cfg.local if name == "Local" else self.app.cfg.regional
        self.app.copy(spotter_filter_command(calls, continent=None))
        self._say(f"Copied the filter for {count(len(calls), f'{name} spotter')}. Paste it into a program connected to an "
                  "AR-Cluster 6 cluster.")

    # --- updating the data -------------------------------------------------------------------
    def update_data(self) -> None:
        """Start a download, or cancel the one running. The thread is a daemon: closing the app
        abandons it safely, because the finder writes each finished file in one step."""
        if self.busy:
            self.cancel.set()
            self.show_data()
            return
        self.busy, self.cancel, self.progress = True, threading.Event(), (0, 0)
        q, cancel = self.app.q, self.cancel

        def work():
            try:
                done = search.update(self.data, lambda n, total: q.put(("spotters", "progress", (n, total))), cancel)
                q.put(("spotters", "updated", done))
            except search.FinderError as e:
                q.put(("spotters", "failed", str(e)))
            except Exception as e:      # never leave the button on Cancel
                q.put(("spotters", "failed", f"unexpected problem: {e!r}"))

        self.show_data()
        threading.Thread(target=work, daemon=True, name="spotters").start()

    def handle(self, status: str, payload) -> None:
        """A message from the download thread, passed on by the app's queue loop."""
        if status == "progress":
            self.progress = payload
        else:
            self.busy = False
            if status == "failed":
                self._say(f"The update failed: {payload}. The spotters in use have not changed.", error=True)
            else:
                self._updated(payload)
        self.show_data()

    def _updated(self, u: search.Updated) -> None:
        cfg = self.app.cfg
        if u.cancelled:
            self._say(f"Update cancelled. {count(u.got, 'finished day')} kept. The spotters in use have not changed.")
            return
        if not u.got:
            if u.failed:
                self._say("The update failed: reversebeacon.net did not send the data. Try again later.", error=True)
            else:
                self._say("No newer data yet: reversebeacon.net has not published it." if u.unpublished
                          else f"Checked at {self.app.now().astimezone():%H:%M}: you have the newest data.")
            return
        why = f"Downloaded {count(u.got, 'day')}" + (f"; {u.failed} failed, so press Update again. " if u.failed else ". ")
        if cfg.given & {"local", "regional_only"}:
            self._show_list()
            self._say(why + "Your --local or --regional list has not changed.")
        elif cfg.grid:
            self._search(cfg.grid, cfg.bands, why)
        else:
            self._show_list()
            self._say(why + "Enter your grid square to find the spotters near you.")
