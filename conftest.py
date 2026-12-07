# Root conftest: puts the project root on sys.path so tests import tools/ and scripts/.
import pytest


@pytest.fixture(scope="session")
def tk_root():
    """One Tk interpreter per test session. Creating a new tk.Tk() per test intermittently
    failed on this Windows install (TclError: tcl_findLibrary / tk.tcl unreadable)."""
    import tkinter as tk

    root = tk.Tk()
    root.withdraw()
    yield root
    root.destroy()
