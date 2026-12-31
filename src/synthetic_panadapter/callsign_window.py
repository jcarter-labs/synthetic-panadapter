"""A small window to enter or change the callsign the app logs in with."""
from __future__ import annotations

import tkinter as tk
from tkinter import ttk

from .config import SIM_LOGIN, valid_call
from .theme import set_icon

HELP = "Clusters require a callsign for login."


class CallsignWindow(tk.Toplevel):
    def __init__(self, app):
        super().__init__(app.root, bg=app.root.cget("bg"), padx=14, pady=12)
        self.app = app
        self.title("Callsign")
        set_icon(self)
        self.resizable(False, False)
        self.transient(app.root)
        self.bind("<Escape>", lambda e: self.destroy())
        self.bind("<Return>", lambda e: self.save())
        ttk.Label(self, text=HELP, wraplength=290, justify="left").pack(anchor="w")
        self.call_var = tk.StringVar(self, value="" if app.cfg.login == SIM_LOGIN else app.cfg.login)
        self.entry = ttk.Entry(self, textvariable=self.call_var, width=16)
        self.entry.pack(anchor="w", pady=(8, 4))
        self.message = ttk.Label(self, wraplength=290, justify="left")
        self.message.pack(anchor="w", pady=(0, 8))
        row = ttk.Frame(self)
        row.pack(fill="x")
        ttk.Button(row, text="Cancel", command=self.destroy).pack(side="right")
        ttk.Button(row, text="Save", command=self.save).pack(side="right", padx=(0, 8))
        self.entry.focus_set()
        self.entry.select_range(0, "end")

    def save(self) -> None:
        call = self.call_var.get().strip().upper()
        if not valid_call(call) or call == SIM_LOGIN:
            self.message.configure(text="Enter a callsign such as W1AW or W1AW-2.")
            return
        if self.app.set_station(login=call):
            self.destroy()
        else:
            self.message.configure(text="In use now, but it could not be saved for the next start.")
