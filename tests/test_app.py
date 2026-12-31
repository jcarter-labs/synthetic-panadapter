"""Feature tests for the bandmap window (Tk-driven, no network)."""
from datetime import datetime, timedelta, timezone

import pytest
import tkinter as tk

from synthetic_panadapter.app import CANVAS_BG, LABEL_H, POTA_TEXT, RBN_TEXT, STATUS, App
from synthetic_panadapter.config import Config, parse_args
from synthetic_panadapter.fade import FLOOR, blend, opacity
from synthetic_panadapter.spots import Spot
from synthetic_panadapter.sim.pota_sim import restamped

NOW = datetime(2026, 12, 7, 20, 0, tzinfo=timezone.utc)

# Two setting groups tested for every feature: the screenshot defaults and a second set.
SETTINGS = [
    {"center": "14.050", "bw": "50", "spotters": "Regional", "fade": "10 min", "lo": 14025, "hi": 14075},
    {"center": "7.030", "bw": "20", "spotters": "Local", "fade": "5 min", "lo": 7020, "hi": 7040},
]


@pytest.fixture
def app(tk_root):
    root = tk.Toplevel(tk_root)
    a = App(root, Config(), connect=False)
    a.now = lambda: NOW
    root.update()
    yield a
    root.destroy()


def apply(a, s):
    a.center_var.set(s["center"])
    a.bw_var.set(s["bw"])
    a.apply_entries()
    a.spotters_var.set(s["spotters"])
    a.fade_var.set(s["fade"])
    a.redraw()
    a.root.update()


def rbn(call, khz, spotter, age_s=0):
    return Spot(call, khz, spotter, NOW - timedelta(seconds=age_s), "rbn")


def pota(call, khz, age_s=0):
    return Spot(call, khz, "X", NOW - timedelta(seconds=age_s), "pota", extra={"reference": "US-1"})


def drawn(a, source=None):
    return [d for d in a.drawn if source is None or d.source == source]


def test_defaults_match_screenshot(app):
    assert app.readout.cget("text") == "14.050"
    assert (app.center_var.get(), app.bw_var.get(), app.spotters_var.get(), app.fade_var.get()) == \
        ("14.050", "50", "Regional", "10 min")
    assert (app.scale.lo, app.scale.hi) == (14025, 14075)


@pytest.mark.parametrize("s", SETTINGS, ids=["defaults", "second"])
def test_center_and_bandwidth_set_scale_and_readout(app, s):
    apply(app, s)
    assert (app.scale.lo, app.scale.hi) == (s["lo"], s["hi"])
    assert app.readout.cget("text") == s["center"]


@pytest.mark.parametrize("bad_c,bad_b", [("abc", "x"), ("0.5", "4"), ("60", "501")])
def test_invalid_entries_revert(app, bad_c, bad_b):
    app.center_var.set(bad_c)
    app.bw_var.set(bad_b)
    app.apply_entries()
    assert (app.center_var.get(), app.bw_var.get(), app.readout.cget("text")) == ("14.050", "50", "14.050")


@pytest.mark.parametrize("s", SETTINGS, ids=["defaults", "second"])
def test_spots_in_span_drawn_outside_not(app, s):
    apply(app, s)
    mid = (s["lo"] + s["hi"]) / 2
    for sp in (rbn("INSIDE", mid, "W6YX-#"), rbn("OUTSIDE", s["hi"] + 1, "W6YX-#")):
        app.store.add(sp)
    app.pota_spots = [pota("PINSIDE", mid + 1), pota("POUT", s["lo"] - 1)]
    app.redraw()
    assert [d.call for d in drawn(app, "rbn")] == ["INSIDE"]
    assert [d.call for d in drawn(app, "pota")] == ["PINSIDE"]


def test_spotter_selection(app):
    app.store.add(rbn("REG1", 14040.0, "K6FOD-#"))     # regional-only spotter
    app.store.add(rbn("LOC1", 14050.0, "W6YX-#"))
    app.store.add(rbn("OUT1", 14060.0, "K1RA-4-#"))    # outsider
    app.redraw()
    assert sorted(d.call for d in drawn(app, "rbn")) == ["LOC1", "REG1"]
    app.spotters_var.set("Local")
    app.redraw()
    assert [d.call for d in drawn(app, "rbn")] == ["LOC1"]


def test_merged_report_drawn_once(app):
    app.store.add(rbn("AB4KT", 14038.0, "ND7K-#", 10))
    app.store.add(rbn("AB4KT", 14038.0, "WA7LNW-#", 5))
    app.redraw()
    assert [d.call for d in drawn(app, "rbn")] == ["AB4KT"]


@pytest.mark.parametrize("s", SETTINGS, ids=["defaults", "second"])
def test_fading_colors_and_expiry(app, s):
    apply(app, s)
    fade_s = int(s["fade"].split()[0]) * 60
    mid = (s["lo"] + s["hi"]) / 2
    app.store.add(rbn("FRESH", mid - 2, "W6YX-#", 0))
    app.store.add(rbn("HALF", mid, "W6YX-#", fade_s // 2))
    app.store.add(rbn("GONE", mid + 2, "W6YX-#", fade_s + 1))
    app.redraw()
    got = {d.call: d.color for d in drawn(app, "rbn")}
    assert set(got) == {"FRESH", "HALF"}
    assert got["FRESH"] == RBN_TEXT
    half = opacity(NOW - timedelta(seconds=fade_s // 2), NOW, fade_s // 60)
    assert got["HALF"] == blend(RBN_TEXT, CANVAS_BG, half)


def test_pota_color_and_latest_per_activator(app):
    app.pota_spots = [pota("K4FT", 14036.0, 120), pota("K4FT", 14037.0, 10)]
    app.redraw()
    d = drawn(app, "pota")
    assert [(x.call, x.khz) for x in d] == [("K4FT", 14037.0)]
    assert d[0].color == blend(POTA_TEXT, CANVAS_BG, opacity(NOW - timedelta(seconds=10), NOW, 10))


def test_listed_pota_spot_stays_at_floor_past_fade_time(app):
    # N6HU case: last POTA spot 22 min ago, still listed by POTA, fade time 10 min
    app.q.put(("pota", "live", [pota("N6HU", 14047.0, 22 * 60), pota("K4FT", 14036.0, 0)]))
    app.drain()
    app.redraw()
    got = {d.call: d.color for d in drawn(app, "pota")}
    assert got == {"N6HU": blend(POTA_TEXT, CANVAS_BG, FLOOR), "K4FT": POTA_TEXT}


def test_pota_spot_expires_after_failed_poll(app):
    app.q.put(("pota", "live", [pota("N6HU", 14047.0, 22 * 60), pota("K4FT", 14036.0, 0)]))
    app.q.put(("pota", "trying", None))
    app.q.put(("pota", "down", None))
    app.drain()
    app.redraw()
    assert [d.call for d in drawn(app, "pota")] == ["K4FT"]


def test_click_copies_callsign_to_clipboard(app):
    root = app.root
    try:
        saved = root.clipboard_get()
    except tk.TclError:
        saved = None
    try:
        app.store.add(rbn("W1AW/7", 14063.0, "W6YX-#"))
        app.redraw()
        root.update()
        item = next(i for i, c in app.item_call.items() if c == "W1AW/7")
        x0, y0, x1, y1 = app.canvas.bbox(item)
        app.canvas.event_generate("<Motion>", x=(x0 + x1) // 2, y=(y0 + y1) // 2)
        app.canvas.event_generate("<Button-3>", x=(x0 + x1) // 2, y=(y0 + y1) // 2)
        root.update()
        assert app.copied == "W1AW/7"
        assert root.clipboard_get() == "W1AW/7"
    finally:
        root.clipboard_clear()
        if saved is not None:
            root.clipboard_append(saved)
        root.update()


def _no_overlap(app):
    for src in ("rbn", "pota"):
        ys = sorted(d.y_label for d in drawn(app, src))
        assert all(b - a >= LABEL_H - 1e-6 for a, b in zip(ys, ys[1:]))
        h = app.canvas.winfo_height()
        assert all(0 <= y <= h for y in ys)


def test_resize_reflows_without_overlap(app):
    for i in range(25):   # dense cluster near 14045 plus spread
        app.store.add(rbn(f"K{i}AA", 14045.0 + (i % 5) * 0.4 + (i // 5) * 6, "W6YX-#", i))
        app.pota_spots.append(pota(f"N{i}PP", 14030.0 + i * 1.7, i))
    app.redraw()
    _no_overlap(app)
    tall = app.scale.y_bottom
    app.root.geometry("300x600")       # minimum size
    app.root.update()
    app.redraw()
    _no_overlap(app)
    assert app.scale.y_bottom < tall
    assert app.root.winfo_width() >= 300 and app.root.winfo_height() >= 600


@pytest.mark.parametrize("height, expected", [
    (1131, ["14025", "14030", "14040", "14050", "14060", "14070", "14075"]),   # opening size
    (500, ["14025", "14040", "14060", "14075"]),                               # short screen
])
def test_ticks_follow_scale(app, monkeypatch, height, expected):
    # Fixed heights: Windows shrinks the real window to fit the screen the tests run on.
    monkeypatch.setattr(app.canvas, "winfo_height", lambda: height)
    app.redraw()
    labels = sorted(app.canvas.itemcget(i, "text") for i in app.canvas.find_withtag("ticklabel"))
    assert labels == expected


@pytest.mark.parametrize("status", ["trying", "live", "down"])
def test_status_dots(app, status):
    app.q.put(("rbn", status, None))
    app.q.put(("pota", status, [] if status == "live" else None))
    app.drain()
    assert app.status_color("rbn") == STATUS[status]
    assert app.status_color("pota") == STATUS[status]


def test_queue_spots_reach_canvas(app):
    app.q.put(("rbn", "spot", rbn("KW5CW", 14045.0, "N6TV-#")))
    app.q.put(("pota", "live", [pota("KW5CW", 14045.0)]))
    assert app.drain()
    app.redraw()
    assert {(d.source, d.call) for d in app.drawn} == {("rbn", "KW5CW"), ("pota", "KW5CW")}


def test_cli_spotter_override_drives_selection(tk_root):
    root = tk.Toplevel(tk_root)
    try:
        a = App(root, parse_args(["--local", "K6XX", "--regional", "N7AAA"]), connect=False)
        a.now = lambda: NOW
        root.update()
        a.store.add(rbn("X1X", 14050.0, "K6XX-#"))
        a.store.add(rbn("Y1Y", 14051.0, "N7AAA-#"))
        a.store.add(rbn("Z1Z", 14052.0, "W6YX-#"))     # default local, not selected any more
        a.spotters_var.set("Local")
        a.redraw()
        assert [d.call for d in a.drawn] == ["X1X"]
        a.spotters_var.set("Regional")
        a.redraw()
        assert sorted(d.call for d in a.drawn) == ["X1X", "Y1Y"]
    finally:
        root.destroy()


def test_pota_sim_restamp_makes_newest_now():
    body = b'[{"spotTime":"2026-12-07T19:00:00"},{"spotTime":"2026-12-07T18:50:00"}]'
    out = restamped(body, datetime(2026, 12, 7, 21, 0, tzinfo=timezone.utc))
    assert out == b'[{"spotTime": "2026-12-07T21:00:00"}, {"spotTime": "2026-12-07T20:50:00"}]'


def test_continental_shows_any_na_spotter(app):
    assert tuple(app.spotters_box.cget("values")) == ("Local", "Regional", "Continental (NA)")
    app.store.add(rbn("NA1X", 14040.0, "K1RA-4-#"))      # NA skimmer outside Regional
    app.store.add(rbn("LOC1", 14050.0, "W6YX-#"))
    app.redraw()
    assert [d.call for d in drawn(app, "rbn")] == ["LOC1"]
    app.spotters_var.set("Continental (NA)")
    app.redraw()
    assert sorted(d.call for d in drawn(app, "rbn")) == ["LOC1", "NA1X"]
