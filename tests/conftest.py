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


@pytest.fixture(autouse=True)
def leave_running_programs_alone(monkeypatch):
    """The user's own app may be open. main() must neither find its window nor be stopped by it,
    and N1MM may be sending real frequencies to the default port, so no test listens there.
    tests/test_single_instance.py passes its own names, so it still tests the real check."""
    from synthetic_panadapter import single_instance

    real = single_instance.may_start
    monkeypatch.setattr(single_instance, "may_start", lambda *a, **kw: real(*a, **kw) if a else "start")
    real_mark = single_instance.mark
    monkeypatch.setattr(single_instance, "mark", lambda root, *a: real_mark(root, *a) if a else None)

    from synthetic_panadapter import app, radio_client

    def tune(khz, nr, port):
        assert port != radio_client.TUNE_PORT, "a test tried to tune the user's radio"
        radio_client.tune(khz, nr, port)

    monkeypatch.setattr(app, "tune_radio", tune)

    monkeypatch.setattr(app, "RadioListener", lambda q, port: radio_client.RadioListener(
        q, 0 if port == radio_client.PORT else port))
