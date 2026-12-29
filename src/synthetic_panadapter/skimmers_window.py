"""The Skimmers window: find active skimmers near a grid square and apply them to the map.

Find only previews; Apply changes the map and saves. Searches and downloads run in one
background thread at a time and report ("skimmers", status, payload) through the app's queue;
only the UI thread touches the widgets. Closing hides the window, so a running download keeps
its progress for the next time it is opened.
"""
from __future__ import annotations

import threading
import tkinter as tk
from tkinter import ttk

from . import skimmers

COLUMNS = (("call", "Call", 90), ("uptime", "Uptime", 65), ("spots", "Spots/day", 80), ("km", "km", 55),
           ("miles", "Miles", 55), ("range", "Range", 75), ("note", "Notes", 100))
WRAP = 520


class SkimmersWindow(tk.Toplevel):
    def __init__(self, app):
        super().__init__(app.root, bg=app.root.cget("bg"), padx=14, pady=12)
        self.app, self.data = app, app.skimmer_data
        self.busy = False
        self.choice: skimmers.Choice | None = None
        self.log: list[str] = []
        self.title("Skimmers")
        self.resizable(False, False)
        self.protocol("WM_DELETE_WINDOW", self.hide)
        self.bind("<Escape>", lambda e: self.hide())

        top = ttk.Frame(self)
        top.pack(fill="x")
        self.grid_var, self.bands_var = tk.StringVar(self), tk.StringVar(self)
        for col, (text, var, width) in enumerate((("Grid square", self.grid_var, 9),
                                                  ("Bands, to rank skimmers", self.bands_var, 24))):
            ttk.Label(top, text=text).grid(row=0, column=col, sticky="w", padx=(0, 12))
            e = ttk.Entry(top, textvariable=var, width=width)
            e.grid(row=1, column=col, sticky="w", padx=(0, 12))
            e.bind("<Return>", lambda ev: self.find())
            if col == 0:
                self.grid_entry = e
        self.find_button = ttk.Button(top, text="Find", command=self.find)
        self.find_button.grid(row=1, column=2)

        self.table = ttk.Treeview(self, columns=[c[0] for c in COLUMNS], show="headings", height=13,
                                  selectmode="none")
        for key, text, width in COLUMNS:
            anchor = "e" if key in ("uptime", "spots", "km", "miles") else "w"
            self.table.heading(key, text=text, anchor=anchor)
            self.table.column(key, width=width, anchor=anchor)
        self.table.pack(fill="x", pady=(10, 6))
        self.message = ttk.Label(self, wraplength=WRAP, justify="left")
        self.message.pack(fill="x", pady=(0, 8))

        self.status = ttk.Label(self, wraplength=WRAP, justify="left")
        self.status.pack(fill="x", pady=(0, 8))
        row = ttk.Frame(self)
        row.pack(fill="x")
        self.update_button = ttk.Button(row, text="Update data", command=self.update_data)
        self.update_button.pack(side="left")
        ttk.Button(row, text="Close", command=self.hide).pack(side="right")
        self.apply_button = ttk.Button(row, text="Apply", command=self.apply)
        self.apply_button.pack(side="right", padx=(0, 8))
        self.reset()

    # --- showing and hiding ------------------------------------------------------------
    def reset(self) -> None:
        """Fields as last applied, and no preview."""
        self.grid_var.set(self.app.cfg.grid)
        self.bands_var.set(",".join(map(str, self.app.cfg.bands)))
        if not self.busy:
            self.log = []
            self.message.configure(text="")
        self._clear()
        self._refresh()

    def show(self) -> None:
        if not self.winfo_viewable():
            self.reset()
        self.deiconify()
        self.lift()
        self.grid_entry.focus_set()

    def hide(self) -> None:
        self.withdraw()

    def _clear(self) -> None:
        self.choice = None
        self.table.delete(*self.table.get_children())

    def _refresh(self) -> None:
        state = "disabled" if self.busy else "normal"
        self.find_button.configure(state=state)
        self.update_button.configure(state=state)
        self.apply_button.configure(state="normal" if self.choice and not self.busy else "disabled")
        self.status.configure(text=f"Saved data: {skimmers.status(self.data)}")

    # --- background work ---------------------------------------------------------------
    def _run(self, done: str, job) -> None:
        """One job at a time. The thread is a daemon: closing the app abandons it safely,
        because the finder writes each finished file in one step."""
        self.busy = True
        self._clear()
        self._refresh()
        q = self.app.q

        def work():
            try:
                q.put(("skimmers", done, job()))
            except skimmers.FinderError as e:
                q.put(("skimmers", "failed", str(e)))
            except Exception as e:      # never leave the buttons disabled
                q.put(("skimmers", "failed", f"unexpected problem: {e!r}"))

        threading.Thread(target=work, daemon=True, name="skimmers").start()

    def find(self) -> None:
        if self.busy:
            return
        try:
            grid = skimmers.check_grid(self.grid_var.get())
            bands = skimmers.check_bands(self.bands_var.get())
        except ValueError as e:
            self._clear()
            self._refresh()
            self.message.configure(text=f"Error: {e}")
            return
        self.message.configure(text="Searching…")
        self._run("found", lambda: skimmers.choose(grid, bands, self.data))

    def update_data(self) -> None:
        if self.busy:
            return
        self.log = []
        self.message.configure(text="Downloading from reversebeacon.net. This can take about a minute.")
        q = self.app.q
        self._run("updated", lambda: skimmers.update(self.data, lambda m: q.put(("skimmers", "progress", m))))

    def handle(self, status: str, payload) -> None:
        """A message from the background thread, passed on by the app's queue loop."""
        if status == "progress":
            self.log.append(payload)
            self.message.configure(text="\n".join(self.log[-10:]))
            return
        self.busy = False
        if status == "found":
            self._show_choice(payload)
        elif status == "updated":
            self.message.configure(text="\n".join([*self.log[-10:], "Update finished. Press Find."]))
        else:
            self.message.configure(text="\n".join([*self.log[-10:], f"Error: {payload}"]))
        self.log = []
        self._refresh()

    def _show_choice(self, c: skimmers.Choice) -> None:
        self.choice = c
        limit, per_mile = skimmers.finder.LIMIT_KM["local"], skimmers.finder.KM_PER_MILE
        for g in c.rows:
            up = "-" if g["uptime"] is None else f"{g['uptime']:.0%}"
            note = ", ".join(t for t, on in (("new", g["new"]), ("QRZ grid", g["qrz"])) if on)
            self.table.insert("", "end", values=(g["call"], up, f"{g['spots']:,.0f}", f"{g['km']:,.0f}",
                                                 f"{g['km'] / per_mile:,.0f}",
                                                 "Local" if g["km"] <= limit else "Regional", note))
        head = f"{len(c.rows)} skimmers near {c.grid}. Press Apply to use them."
        self.message.configure(text="\n".join([head, *c.notes]))

    # --- applying ----------------------------------------------------------------------
    def apply(self) -> None:
        if self.busy or not self.choice:
            return
        saved = self.app.apply_skimmers(self.choice)
        text = ["Applied. Spots from newly added skimmers appear as they arrive."]
        if not saved:
            text.append("The lists could not be saved and will be lost when the app closes.")
        if self.app.cfg.given & {"local", "regional_only"}:
            text.append("The app was started with --local or --regional; those options replace these lists at the next start.")
        self.message.configure(text="\n".join(text))
