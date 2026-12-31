"""The radio's frequency from N1MM's broadcast (no network beyond 127.0.0.1)."""
import queue
import socket
import time
import tkinter as tk

import pytest

from synthetic_panadapter import app as app_module
from synthetic_panadapter import settings
from synthetic_panadapter.app import AXIS_X, App
from synthetic_panadapter.config import Config
from synthetic_panadapter.radio_client import PORT, STALE_S, RadioListener, Tuned, parse
from synthetic_panadapter.sim.radio_sim import RadioSim, message
from synthetic_panadapter.spots import Spot


def wait(until, timeout=5.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:       # until() may empty the queue, so its answer is used once
        if until():
            return True
        time.sleep(0.02)
    return False


def free_port():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def send(port, data):
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.sendto(data, ("127.0.0.1", port))


# ---------- the message ----------

def test_units_are_tens_of_hertz():
    assert parse(b"<RadioInfo><RadioNr>1</RadioNr><Freq>1405230</Freq></RadioInfo>") == (True, Tuned(14052.30))


def test_split_gives_the_transmit_frequency_only_when_it_differs():
    assert parse(message(14025, tx=14027.5)) == (True, Tuned(14025.0, 14027.5))
    assert parse(message(14025, tx=14025)) == (True, Tuned(14025.0))
    assert parse(message(14025)) == (True, Tuned(14025.0))


def test_only_the_radio_with_focus_is_used():
    assert parse(message(14025, nr=2, focus=1)) == (False, None)
    assert parse(message(14025, nr=2, focus=2)) == (True, Tuned(14025.0))


def test_radio_lost_by_n1mm():
    assert parse(message(14025, connected="False")) == (True, None)
    assert parse(message(14025, connected=""))[1] == Tuned(14025.0)      # as in N1MM's own example


@pytest.mark.parametrize("data", [b"", b"\xff\xfe", b"<contactinfo><Freq>1405230</Freq></contactinfo>",
                                  b"<RadioInfo><Freq>1405", b"<RadioInfo><Freq>0</Freq></RadioInfo>",
                                  b"<RadioInfo><Freq>14,052</Freq></RadioInfo>", b"<RadioInfo><Freq>-5</Freq></RadioInfo>"])
def test_other_and_damaged_messages_are_ignored(data):
    assert parse(data) == (False, None)


# ---------- listening ----------

def test_listener_receives_survives_rubbish_and_frees_the_port():
    port, q = free_port(), queue.Queue()
    r = RadioListener(q, port)
    r.start()
    assert q.get(timeout=3) == ("radio", "ready", None)
    send(port, b"rubbish")
    send(port, message(7030))
    assert q.get(timeout=3) == ("radio", "tuned", Tuned(7030.0))
    r.stop()
    r.join(2)
    assert not r.is_alive()
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.bind(("127.0.0.1", port))


def test_port_in_use_is_reported_and_tried_again():
    q = queue.Queue()
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as other:
        other.bind(("127.0.0.1", 0))
        r = RadioListener(q, other.getsockname()[1], retry=0.1)
        r.start()
        assert q.get(timeout=3) == ("radio", "blocked", None)
    assert wait(lambda: ("radio", "ready", None) in list(q.queue))
    r.stop()


def test_simulator_stays_in_its_range():
    port, q = free_port(), queue.Queue()
    r, s = RadioListener(q, port), RadioSim(port, lo=14047, hi=14049, step=0.5, period=0.02)
    r.start()
    q.get(timeout=3)
    s.start()
    assert wait(lambda: q.qsize() > 12)
    s.close()
    r.stop()
    seen = [p.khz for _, st, p in list(q.queue) if st == "tuned"]
    assert min(seen) >= 14047 and max(seen) <= 14049 and len(set(seen)) > 3


# ---------- the windows ----------

class Client:
    ident = 1

    def start(self): pass
    def stop(self): pass


@pytest.fixture
def app(tk_root, tmp_path):
    top = tk.Toplevel(tk_root)
    a = App(top, Config(login="N0CALL", radio_port=free_port()), connect=False, settings_file=tmp_path / "settings.json")
    a.cluster = a.pota = Client()
    top.geometry("375x700")
    top.update()
    a.set_radio(True)
    assert wait(a.drain)            # the listener is ready
    yield a
    a.stop()
    if top.winfo_exists():
        top.destroy()


def tune(a, *args, **kw):
    a.q.put(("radio", "tuned", Tuned(*args, **kw)))
    assert a.drain()
    a.redraw()


def test_marker_from_a_real_message_to_the_map(app):
    assert app.radio_state == "waiting"
    send(app.cfg.radio_port, message(14052.3))
    assert wait(app.drain)
    app.redraw()
    assert app.khz_label.cget("text") == "14,052.30 kHz"
    y = app.scale.y(14052.3)
    tips = [app.canvas.coords(i)[:2] for i in app.canvas.find_withtag("radio")]
    assert len(tips) == 2 and all(ty == pytest.approx(y) for _, ty in tips)


@pytest.mark.parametrize("width", [375, 300])
def test_pointers_match_and_cover_no_text(app, width):
    app.root.geometry(f"{width}x700")
    app.root.update()
    app.pota_spots = [Spot("K1ABC", 14050.0, "x", app.now(), "pota")]
    app.store.add(Spot("N6CHU", 14050.0, "W6YX-#", app.now(), "rbn"))
    tune(app, 14050.0)                                  # level with a frequency and two callsigns
    cv = app.canvas
    left, right = (cv.coords(i) for i in cv.find_withtag("radio"))
    xr = cv.winfo_width() - app_module.RIGHT_SCALE_INSET
    assert [x - AXIS_X for x in left[::2]] == [xr - x for x in right[::2]]      # mirrored, facing each other
    assert left[0] > left[2] and right[0] < right[2]
    assert max(right[::2]) < cv.winfo_width()           # not cut off
    assert len(cv.find_withtag("call")) == 2
    boxes = [cv.bbox(i) for i in cv.find_withtag("radio")]
    for t in (*cv.find_withtag("call"), *cv.find_withtag("ticklabel")):
        b = cv.bbox(t)
        assert all(b[2] <= p[0] + 1 or p[2] <= b[0] + 1 for p in boxes)


@pytest.mark.parametrize("khz, top", [(14200.0, True), (7030.0, False)])
def test_off_the_map_an_arrow_shows_which_way(app, khz, top):
    tune(app, khz)
    (i,) = app.canvas.find_withtag("radio")
    x0, y0, x1, y1 = app.canvas.bbox(i)
    assert (y1 < app.scale.y_top) if top else (y0 > app.scale.y_bottom)
    assert y0 >= 0 and y1 <= app.canvas.winfo_height()
    assert app.center_mhz == 14.050                     # the map stays where the user set it


def test_split_adds_a_second_pointer(app):
    tune(app, 14040.0, 14042.0)
    fills = [app.canvas.itemcget(i, "fill") for i in app.canvas.find_withtag("radio")]
    assert fills == [app_module.CANVAS_BG] * 2 + [app_module.RADIO] * 2


def test_an_old_frequency_is_removed(app, monkeypatch):
    app.open_spotters()
    tune(app, 14052.3)
    assert "14,052.30 kHz from N1MM" in app.spotters_window.radio_text.cget("text")
    later = time.monotonic() + STALE_S + 1
    monkeypatch.setattr(app_module.time, "monotonic", lambda: later)
    app._tick_loop()
    assert app.tuned is None and not app.canvas.find_withtag("radio") and app.khz_label.cget("text") == "kHz"
    assert "Waiting for N1MM" in app.spotters_window.radio_text.cget("text")


def test_turning_it_off_saves_frees_the_port_and_ignores_late_messages(app):
    app.open_spotters()
    tune(app, 14052.3)
    app.q.put(("radio", "tuned", Tuned(14060.0)))
    app.spotters_window.radio_box.invoke()
    app.drain()
    app.redraw()
    assert app.tuned is None and not app.canvas.find_withtag("radio")
    assert settings.load(app.settings_file)["radio"] is False
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.bind(("127.0.0.1", app.cfg.radio_port))
    app.spotters_window.radio_box.invoke()
    assert app.radio and settings.load(app.settings_file)["radio"] is True


def test_messages_for_no_radio_and_port_in_use(app):
    app.open_spotters()
    for item, text in ((("tuned", None), "no radio connected"), (("blocked", None), "Another program")):
        app.q.put(("radio", *item))
        app.drain()
        assert text in app.spotters_window.radio_text.cget("text") and app.tuned is None


@pytest.mark.parametrize("width", [375, 300])
def test_frequency_fits_between_the_column_heads(app, width):
    app.root.geometry(f"{width}x700")
    tune(app, 144200.55)
    app.root.update()
    k = app.khz_label
    heads = [w for w in app.root.winfo_children() if w.winfo_class() == "TLabel" and w.cget("text") in ("RBN", "POTA")]
    rbn, pota = sorted(heads, key=lambda w: w.winfo_x())
    assert rbn.winfo_x() + rbn.winfo_width() <= k.winfo_x() and k.winfo_x() + k.winfo_width() <= pota.winfo_x()


def test_radio_choice_is_visible_on_a_768_px_screen(app, monkeypatch):
    monkeypatch.setattr(tk.Misc, "winfo_screenheight", lambda self: 768)
    app.open_spotters()
    w = app.spotters_window
    app.root.update()
    title_bar = 32
    assert w.winfo_reqheight() + title_bar <= 768
    row = w.radio_box.master
    assert row.winfo_ismapped() and row.winfo_y() + row.winfo_height() <= w.winfo_height()


def test_messages_do_not_resize_the_window(app):
    app.open_spotters()
    w = app.spotters_window
    sizes = set()
    for item in (("tuned", Tuned(144200.55, 144210.55)), ("tuned", None), ("blocked", None), ("ready", None)):
        app.q.put(("radio", *item))
        app.drain()
        app.root.update()
        sizes.add((w.winfo_width(), w.winfo_height()))
        assert w.radio_text.winfo_reqwidth() <= w.radio_text.winfo_width()
    assert len(sizes) == 1


def test_settings_and_default_port():
    assert Config().radio_port == PORT
    good = {"radio": False, "radio_port": 12099}
    assert settings.clean(good) == good and settings.apply_to_config(Config(), good).radio_port == 12099
    assert settings.clean({"radio": 1, "radio_port": 80}) == {} == settings.clean({"radio_port": True})
