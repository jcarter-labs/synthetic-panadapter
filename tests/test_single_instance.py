"""One copy of the app at a time. Each test uses its own name, never the running app's."""
import os
import subprocess
import sys
import tkinter as tk

import pytest

from synthetic_panadapter import app, single_instance as one

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows only")


@pytest.fixture
def name(request):
    return f"spotter-test-{os.getpid()}-{request.node.name}"


@pytest.fixture
def other_copy(name):
    """Another process that holds the name but shows no window."""
    code = ("import sys; from synthetic_panadapter import single_instance as o; h = o.hold(sys.argv[1]); "
            "print(h is not None, flush=True); sys.stdin.read()")
    p = subprocess.Popen([sys.executable, "-c", code, name], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
    assert p.stdout.readline().strip() == "True"
    yield p
    p.kill()
    p.wait()


def test_free_name_starts_and_is_free_again_after_release(name):
    h = one.hold(name)
    assert h and one.hold(name) is None
    one.release(h)
    assert one.may_start(name, wait=0) == "start"


def test_a_copy_without_a_window_is_reported(name, other_copy):
    assert one.may_start(name, wait=0.3) == "stuck"


def test_a_copy_that_ends_during_the_wait_does_not_block(name, other_copy):
    other_copy.kill()
    assert one.may_start(name, wait=5) == "start"


def test_the_open_window_is_found_and_restored(name, tk_root, monkeypatch):
    top = tk.Toplevel(tk_root)
    try:
        top.update()
        assert one.find(name) is None
        one.mark(top, name)
        assert one.find(name) == int(top.wm_frame(), 16)
        top.iconify()
        top.update()
        h = one.hold(name)
        assert one.may_start(name, wait=0) == "shown"
        one.release(h)
        top.update()
        assert top.state() == "normal"
    finally:
        top.destroy()


def test_second_start_opens_no_window(monkeypatch, tmp_path):
    monkeypatch.setattr(app.settings, "settings_path", lambda: tmp_path / "settings.json")
    monkeypatch.setattr(one, "may_start", lambda: "shown")
    monkeypatch.setattr(app.tk, "Tk", lambda: pytest.fail("opened a second window"))
    assert app.main(["--login", "N0CALL-2"]) == 0
