"""Shared test setup: project root on sys.path, and one Tk interpreter per session."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


@pytest.fixture(scope="session")
def tk_root():
    """One Tk interpreter per test session. Creating a new tk.Tk() per test intermittently
    failed on this Windows install (TclError: tcl_findLibrary / tk.tcl unreadable)."""
    import tkinter as tk

    root = tk.Tk()
    root.withdraw()
    yield root
    root.destroy()
