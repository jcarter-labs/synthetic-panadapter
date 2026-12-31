"""Colors, fonts and icon shared by the windows."""
import tkinter as tk
from pathlib import Path

ICON = Path(__file__).resolve().parent / "app.ico"   # drawn by scripts/make_icon.py


def set_icon(window) -> None:
    try:
        window.iconbitmap(str(ICON))
    except tk.TclError:
        pass    # missing file, or a platform without .ico support: keep Tk's icon


# Palette sampled from figures/screenshot.png
BG = "#f3f6fa"
CANVAS_BG = "#ffffff"
CANVAS_BORDER = "#e0e6ed"
FIELD_BORDER = "#c8d2df"
AXIS = "#b4becc"
AXIS_DOT = "#8595aa"
MUTED = "#5b6779"         # heading, field labels, MHz, kHz, tick labels
INK = "#141b26"           # field text, RBN source label
TEAL = "#0a766e"          # readout, POTA source label
RBN_TEXT = "#3b4048"
POTA_TEXT = "#1f8a78"
TICK_TEXT = MUTED
RADIO = TEAL              # the radio's frequency, like the readout
STATUS = {"live": "#1e9e4a", "down": "#d03030", "trying": "#e0a020"}

FONT_HEADING = ("Segoe UI", 13, "bold")
FONT_READOUT = ("Segoe UI Light", 42)
FONT_UNIT = ("Segoe UI", 10)
FONT_LABEL = ("Segoe UI", 11)
FONT_FIELD = ("Segoe UI", 11)
FONT_SOURCE = ("Segoe UI", 10)
FONT_TUNED = ("Segoe UI", 10, "italic")
FONT_TICK = ("Segoe UI", 8)

SELECTED = "#e6f2f0"      # selected row, confirmations
WARN_BG = "#fbe9e9"
DUE_BG = "#fff1b8"        # pale yellow: the spotter data needs an update
FONT_SECTION = ("Segoe UI", 10, "bold")
FONT_SMALL = ("Segoe UI", 9)
FONT_ROW = ("Segoe UI", 10)
