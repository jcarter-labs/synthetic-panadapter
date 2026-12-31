"""The app icon file, the window that uses it, and the desktop shortcut script."""
import subprocess
import sys
import tkinter as tk
from pathlib import Path

import pytest
from PIL import Image

from scripts.make_icon import SIZES, main as make_icon
from synthetic_panadapter import app as app_module
from synthetic_panadapter import theme
from synthetic_panadapter.config import Config

ROOT = Path(__file__).resolve().parents[1]
windows_only = pytest.mark.skipif(sys.platform != "win32", reason="Windows only")


def test_shipped_icon_has_every_size():
    assert Image.open(theme.ICON).info["sizes"] == {(s, s) for s in SIZES}


def test_make_icon_writes_every_size(tmp_path):
    make_icon(tmp_path / "x.ico")
    assert Image.open(tmp_path / "x.ico").info["sizes"] == {(s, s) for s in SIZES}


@windows_only
def test_every_window_uses_icon(tk_root):
    """Windows reports a different title-bar icon for the app than for a plain Tk window."""
    import ctypes
    send = ctypes.windll.user32.SendMessageW
    send.argtypes, send.restype = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_void_p, ctypes.c_void_p], ctypes.c_void_p
    plain, root = tk.Toplevel(tk_root), tk.Toplevel(tk_root)
    a = app_module.App(root, Config(), connect=False)
    a.open_spotters()
    a.open_callsign()
    tk_root.update()
    WM_GETICON, ICON_SMALL = 0x7F, 0
    icons = [send(int(w.wm_frame(), 16), WM_GETICON, ICON_SMALL, 0)
             for w in (plain, root, a.spotters_window, a.callsign_window)]
    plain.destroy()
    root.destroy()
    assert all(i and i != icons[0] for i in icons[1:])


def test_window_opens_without_icon_file(tk_root, monkeypatch, tmp_path):
    monkeypatch.setattr(theme, "ICON", tmp_path / "missing.ico")
    root = tk.Toplevel(tk_root)
    app_module.App(root, Config(), connect=False)
    root.destroy()


def run_shortcut(folder, venv):
    return subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
                           str(ROOT / "scripts" / "create_shortcut.ps1"), "-Folder", str(folder),
                           "-Venv", str(venv)], capture_output=True, text=True, timeout=60)


@windows_only
def test_shortcut_script(tmp_path):
    assert run_shortcut(tmp_path, tmp_path / "none").returncode != 0
    (tmp_path / "Scripts").mkdir()
    (tmp_path / "Scripts" / "pythonw.exe").touch()
    r = run_shortcut(tmp_path, tmp_path)
    assert r.returncode == 0, r.stderr
    assert (tmp_path / "Synthetic Panadapter.lnk").exists()
