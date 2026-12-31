"""Spotter search, data updates and the Spotters window, on made-up data (no network beyond 127.0.0.1)."""
import datetime as dt
import hashlib
import json
import os
import queue
import threading
import time
import tkinter as tk
import tomllib
import urllib.error
from pathlib import Path

import pytest

from synthetic_panadapter import settings
from synthetic_panadapter import spotter_search as search
from synthetic_panadapter.app import MIN_SIZE, App
from synthetic_panadapter.cluster_client import ClusterClient
from synthetic_panadapter.cluster_parser import spotter_filter_command
from synthetic_panadapter.config import LOCAL_DEFAULT, REGIONAL_ONLY_DEFAULT, Config, valid_call
from synthetic_panadapter.sim.arcluster_sim import ArClusterSim, recorded_dx_lines
from synthetic_panadapter.spots import Spot

TODAY = dt.datetime.now(dt.timezone.utc).date()
# From CM87: CN85 is 890 km and DM37 about 800 km; DN06 is 1,054 km, just outside Regional.
NODES = {"W6YX": "CM87", "K2PO/7": "CN85", "WA7LNW": "DM37", "N7TUG": "DN06", "JH7CSU1": "CM87"}
COPIES = {
    "skimmer_finder.py": "a861044b0d4d157f14b1ba8eb3058581c2f89089e7d2b21d896c49874e7a51cd",
    "skimmer_grid_overrides.csv": "83c5501784c660710ae836cb1186e7063dce7e8683995616f3a068e4937fc782",
}


def write_data(folder: Path, nodes=NODES, age=1) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "nodes.json").write_text(json.dumps({
        "fetched": time.time(), "nodes": {c: {"grid": g, "first_seen_days": 900} for c, g in nodes.items()}}))
    rec = {"hours": {"20m": (1 << 24) - 1}, "spots": {"20m": 1000}}
    day = TODAY - dt.timedelta(days=age)
    (folder / f"day_{day:%Y%m%d}.json").write_text(json.dumps({c: rec for c in nodes}))
    return folder


# ---------- the copied files ----------

@pytest.mark.parametrize("name", COPIES)
def test_copied_files_are_unchanged(name):
    body = (Path(search.__file__).parent / name).read_bytes().replace(b"\r\n", b"\n")   # git may convert line ends
    assert hashlib.sha256(body).hexdigest() == COPIES[name], "change this file in spot_filt, then copy it again"


def test_overrides_file_is_found_and_packaged():
    assert search.finder.OVERRIDES.exists()       # the finder says nothing if it is missing
    project = tomllib.loads((Path(__file__).parents[1] / "pyproject.toml").read_text(encoding="utf-8"))
    assert "*.csv" in project["tool"]["setuptools"]["package-data"]["synthetic_panadapter.spotter_search"]


# ---------- choose ----------

def test_choose_splits_local_and_regional_and_names_a_rejected_call(tmp_path):
    c = search.choose("CM87", [20], write_data(tmp_path))
    assert c.local == ["W6YX"] and set(c.regional) == {"W6YX", "K2PO/7", "WA7LNW"}
    assert c.regional[0] == "W6YX" and len(c.rows) == 3
    assert c.notes == ["Left out, not a usable callsign: JH7CSU1."]


def test_no_local_spotters_uses_regional(tmp_path):
    c = search.choose("CM87", [20], write_data(tmp_path, {"K2PO/7": "CN85"}))
    assert c.local == c.regional == ["K2PO/7"]
    assert c.notes == []            # the window says so under the list


def test_nothing_in_range_names_the_nearest(tmp_path):
    write_data(tmp_path)
    with pytest.raises(search.FinderError, match="nearest is .* km"):
        search.choose("IO91", [20], tmp_path)
    with pytest.raises(search.FinderError, match="on those bands$"):
        search.choose("CM87", [10], tmp_path)


def test_no_data_names_the_button_not_an_option(tmp_path):
    with pytest.raises(search.FinderError) as e:
        search.choose("CM87", [20], tmp_path)
    assert "press Update" in str(e.value) and "--" not in str(e.value) and "kimmer" not in str(e.value)
    assert search.freshness(tmp_path).last is None and not search.freshness(tmp_path).due


@pytest.mark.parametrize("name", ["nodes.json", "day"])
@pytest.mark.parametrize("text", ["{cut off", "[]", '{"W6YX": 3}'])
def test_damaged_data_is_reported_and_update_removes_it(tmp_path, name, text):
    write_data(tmp_path)
    path = tmp_path / name if name == "nodes.json" else next(tmp_path.glob("day_*.json"))
    path.write_text(text)
    with pytest.raises(search.FinderError, match="damaged"):
        search.choose("CM87", [20], tmp_path)

    def offline(url, timeout):
        raise OSError("offline")

    try:
        search.update(tmp_path, lambda *a: None, threading.Event(), opener=offline)
    except search.FinderError as e:
        assert name == "nodes.json" and "node list" in str(e)
    assert not path.exists()


# ---------- updates ----------

def test_failed_days_are_counted_with_progress(tmp_path):
    write_data(tmp_path)

    def offline(url, timeout):
        raise OSError("offline")

    seen = []
    u = search.update(tmp_path, lambda *a: seen.append(a), threading.Event(), opener=offline)
    assert u == search.Updated(0, 6) and seen == [(n, 6) for n in range(7)]


def test_a_day_not_published_yet_is_not_a_failure(tmp_path):
    write_data(tmp_path)
    for n in range(2, 8):
        day = TODAY - dt.timedelta(days=n)
        (tmp_path / f"day_{day:%Y%m%d}.json").write_text("{}")
    next(tmp_path.glob(f"day_{TODAY - dt.timedelta(days=1):%Y%m%d}.json")).unlink()

    def not_there(url, timeout):
        raise urllib.error.HTTPError(url, 404, "Not Found", None, None)

    u = search.update(tmp_path, lambda *a: None, threading.Event(), opener=not_there)
    assert u == search.Updated(0, 0, unpublished=True)


def test_cancel_stops_before_the_next_day(tmp_path):
    write_data(tmp_path)
    cancel, asked = threading.Event(), []

    def opener(url, timeout):
        asked.append(url)
        cancel.set()
        raise OSError("offline")

    u = search.update(tmp_path, lambda *a: None, cancel, opener=opener)
    assert u.cancelled and len(asked) == 1


@pytest.mark.parametrize("days_ago, left, due", [(0, 10, False), (9, 1, False), (10, 0, True), (30, -20, True)])
def test_update_is_due_ten_days_after_the_last_download(tmp_path, days_ago, left, due):
    write_data(tmp_path)
    then = dt.datetime.now().replace(hour=12) - dt.timedelta(days=days_ago)
    for f in tmp_path.glob("day_*.json"):
        os.utime(f, (then.timestamp(),) * 2)
    f = search.freshness(tmp_path)
    assert (f.last, f.left, f.due, f.missing) == (then.date(), left, due, 6)


# ---------- the user's own changes in a search ----------

def test_figures_match_the_finder(tmp_path):
    write_data(tmp_path)
    c = search.choose("CM87", [20], tmp_path)
    assert search.describe([r["call"] for r in c.rows], "CM87", [20], tmp_path) == c.rows


def test_removed_is_never_chosen_and_added_always_is(tmp_path):
    write_data(tmp_path)
    c = search.choose("CM87", [20], tmp_path, removed=["W6YX"], added=["N7TUG", "W1AW"])
    assert set(c.regional) == {"K2PO/7", "WA7LNW", "N7TUG", "W1AW"} and c.regional[-1] == "W1AW"
    assert c.rows[-1]["km"] is None and next(r for r in c.rows if r["call"] == "N7TUG")["km"] > 1000


def test_thirteen_at_most_counting_added(tmp_path):
    write_data(tmp_path, {f"W6{a}{b}": "CM87" for a in "ABCD" for b in "ABCDE"})
    assert len(search.choose("CM87", [20], tmp_path).regional) == 13
    c = search.choose("CM87", [20], tmp_path, added=["W1AW"])
    assert len(c.regional) == 13 and "W1AW" in c.regional


@pytest.mark.parametrize("text", ["", "CM", "ZZ99", "CM87v", "CM87\nbye"])
def test_bad_grid(text):
    with pytest.raises(ValueError):
        search.check_grid(text)


def test_grid_and_bands_are_normalized():
    assert search.check_grid(" cm87VK ") == "CM87vk"
    assert search.check_bands("40, 20,40") == [40, 20]
    for bad in ("", "40,", "21", "x"):
        with pytest.raises(ValueError):
            search.check_bands(bad)


# ---------- callsign check and settings ----------

def test_a_line_break_cannot_reach_the_cluster():
    assert valid_call("W6YX") and not valid_call("W6YX\n")
    assert settings.clean({"login": "N0CALL\n", "local": ["W6YX\n"]}) == {}


def test_added_removed_and_location_settings():
    good = {"added": ["W1AW"], "removed": ["N6TV"], "locations": {"Home": "CM87vk", "Portable": "DN40"}}
    assert settings.clean(good) == good
    cfg = settings.apply_to_config(Config(), good)
    assert (cfg.added, cfg.removed, cfg.locations) == tuple(good.values())
    bad = {"Home": "CM87", "": "CM87", "Name far too long": "CM87", "Away": "nowhere", "Trip": 5}
    assert settings.clean({"locations": bad}) == {"locations": {"Home": "CM87"}}
    assert settings.clean({"locations": ["CM87"], "added": ["x"]}) == {}


def test_grid_and_bands_settings():
    good = {"grid": "CM87vk", "bands": [40, 20]}
    assert settings.clean(good) == good
    cfg = settings.apply_to_config(Config(), good)
    assert (cfg.grid, cfg.bands) == ("CM87vk", [40, 20])
    assert settings.clean({"grid": "nowhere", "bands": [21]}) == {}
    assert settings.clean({"grid": 5, "bands": []}) == {} == settings.clean({"bands": "40"})


# ---------- the open connection ----------

def wait(until, timeout=5.0):
    end = time.monotonic() + timeout
    while not until() and time.monotonic() < end:
        time.sleep(0.02)
    return until()


def filters(cmds):
    return [c for c in cmds if c.startswith("set dx filter")]


def test_new_list_is_sent_once_on_the_same_connection_even_when_quiet():
    sim = ArClusterSim(lines=[]).start()            # no spots: nothing prompts the client to look
    c = ClusterClient(queue.Queue(), "N0CALL", ["W6YX"], host="127.0.0.1", port=sim.port)
    c.start()
    try:
        assert wait(lambda: sim.commands and len(sim.commands[0]) == 4)
        c.set_spotters(["K2PO/7"])
        assert wait(lambda: len(filters(sim.commands[0])) == 2, 2)
        time.sleep(0.7)
        assert filters(sim.commands[0]) == [spotter_filter_command(["W6YX"]), spotter_filter_command(["K2PO/7"])]
        assert sim.connections == 1
    finally:
        c.stop()
        sim.close()


def test_new_list_is_sent_after_a_dropped_connection():
    sim = ArClusterSim(lines=recorded_dx_lines()[:3], drop_after=3).start()
    resume = threading.Event()
    c = ClusterClient(queue.Queue(), "N0CALL", ["W6YX"], host="127.0.0.1", port=sim.port,
                      sleep=lambda s: not resume.wait(5))
    c.start()
    try:
        assert wait(lambda: c.connects == 1 and c._sock is None and filters(sim.commands[0]))
        c.set_spotters(["K2PO/7"])                  # changed while disconnected
        resume.set()
        assert wait(lambda: len(sim.commands) > 1 and filters(sim.commands[1]))
        assert filters(sim.commands[1]) == [spotter_filter_command(["K2PO/7"])]
    finally:
        c.stop()
        sim.close()


# ---------- the window ----------

@pytest.fixture
def app(tk_root, tmp_path):
    top = tk.Toplevel(tk_root)
    a = App(top, Config(login="N0CALL"), connect=False, settings_file=tmp_path / "settings.json")
    top.update()
    yield a
    if top.winfo_exists():
        top.destroy()


def finish(a):
    """Run the app's queue loop until the download is done."""
    def done():
        a.drain()
        return not a.spotters_window.busy
    assert wait(done)
    a.root.update()
    return said(a)


def said(a):
    return a.spotters_window.message.cget("text")


def opened(a, grid="CM87", bands=(20,), data=True):
    if data:
        write_data(a.spotter_data)
    a.cfg.bands = list(bands)
    a.open_spotters()
    w = a.spotters_window
    a.root.update()
    if grid:
        w.grid_var.set(grid)
        w.use_grid()
    return w


def lists(a):
    return a.cfg.local, a.cfg.regional


def state(button):
    return str(button.cget("state"))


def undo_shown(w):
    return bool(w.undo_button.winfo_manager())


def age_data(a, days):
    for f in a.spotter_data.glob("day_*.json"):
        os.utime(f, (time.time() - days * 86400,) * 2)


def test_window_opens_with_the_list_in_use_even_without_data(app):
    w = opened(app, grid="", data=False)
    assert [r["call"] for r in w.rows] == app.cfg.regional == LOCAL_DEFAULT + REGIONAL_ONLY_DEFAULT
    assert "Enter your grid square" in said(app) and str(w.update_button.cget("style")) == "Due.TButton"


def test_grid_is_used_at_once_saved_and_undone(app):
    app.store.add(Spot("K1ABC", 14050.0, "K2PO/7-#", app.now(), "rbn"))
    before, sent = lists(app), []
    app.cluster = type("Client", (), {"set_spotters": lambda self, s: sent.append(s)})()
    w = opened(app)
    assert app.cfg.local == ["W6YX"] and set(app.cfg.regional) == {"W6YX", "K2PO/7", "WA7LNW"}
    assert sent == [app.cfg.regional] and [d.call for d in app.drawn] == ["K1ABC"]
    assert "Using 3 spotters near CM87" in said(app) and undo_shown(w)
    again = settings.apply_to_config(Config(), settings.load(app.settings_file))
    assert (lists(app), app.cfg.grid, app.cfg.bands) == ((again.local, again.regional), again.grid, again.bands)
    w.undo()
    app.cluster = None
    assert lists(app) == before and app.cfg.grid == "" == w.grid_var.get() and not undo_shown(w)
    assert settings.load(app.settings_file)["local"] == before[0]


@pytest.mark.parametrize("grid, message", [("nowhere", "such as CM87"), ("IO91", "No active spotters"), ("", "such as CM87")])
def test_a_failed_search_changes_nothing(app, grid, message):
    w = opened(app)
    before = lists(app)
    w.grid_var.set(grid)
    w.use_grid()
    assert message in said(app) and "not changed" in said(app) and lists(app) == before and app.cfg.grid == "CM87"
    assert not undo_shown(w)


def test_bands_act_at_once_and_one_must_stay(app):
    w = opened(app)
    w.band_buttons[10].invoke()
    assert app.cfg.bands == [20, 10]
    w.band_buttons[10].invoke()
    w.band_buttons[20].invoke()
    assert app.cfg.bands == [20] and w.band_vars[20].get() and "At least one band" in said(app)
    w.band_buttons[10].invoke()
    w.band_buttons[20].invoke()             # nobody is active on 10 m alone
    assert app.cfg.bands == [20, 10] and w.band_vars[20].get() and "No active spotters" in said(app)


def test_remove_and_restore_by_hand(app):
    w = opened(app)
    w.table.selection_set("WA7LNW")
    app.root.update()
    assert w.remove_button.cget("text") == "Remove WA7LNW"
    w.remove_button.invoke()
    assert "WA7LNW" not in app.cfg.regional and app.cfg.removed == ["WA7LNW"]
    w.grid_var.set("CM87vk")
    w.use_grid()
    assert "WA7LNW" not in app.cfg.regional                         # a new search leaves it out
    w.table.selection_set("WA7LNW")
    app.root.update()
    assert w.remove_button.cget("text") == "Restore WA7LNW"
    w.remove_button.invoke()
    assert "WA7LNW" in app.cfg.regional and app.cfg.removed == [] == app.cfg.added


def test_removing_the_only_local_spotter_leaves_local_usable(app):
    w = opened(app)
    w.table.selection_set("W6YX")
    w.remove_or_restore()
    assert set(app.cfg.local) == set(app.cfg.regional) == {"K2PO/7", "WA7LNW"}
    assert w.table.exists("group Local: none") and "Local uses the Regional list" in w.summary.cget("text")
    for call in ("K2PO/7", "WA7LNW"):
        w.table.selection_set(call)
        w.remove_or_restore()
    assert app.cfg.regional == ["WA7LNW"] and "At least one spotter" in said(app)


def test_add_by_hand(app):
    w = opened(app)
    for text, message in (("hello", "Enter a spotter's callsign"), ("w6yx", "already in the list")):
        w.add_var.set(text)
        w.add()
        assert message in said(app) and app.cfg.added == []
    w.add_var.set("n7tug-#")
    w.add()
    assert app.cfg.added == ["N7TUG"] and "N7TUG" in app.cfg.regional and "N7TUG" not in app.cfg.local
    w.band_buttons[10].invoke()
    assert "N7TUG" in app.cfg.regional                              # kept by a new search
    w.add_var.set("W1AW")
    w.add()
    assert "check the callsign" in said(app)
    w.remove_or_restore()                                           # Add selects the new row
    assert "W1AW" not in app.cfg.regional and app.cfg.removed == []


def test_adding_to_a_full_list_names_the_one_that_makes_room(app):
    w = opened(app, grid="", data=False)
    last = app.cfg.regional[-1]
    assert len(app.cfg.regional) == search.MAX_SPOTTERS
    w.add_var.set("W1AW")
    w.add()
    assert len(app.cfg.regional) == search.MAX_SPOTTERS and last not in app.cfg.regional and last in said(app)
    w.undo()
    assert last in app.cfg.regional and app.cfg.added == []


def test_saved_locations(app):
    w = opened(app)
    w.place_button.invoke()
    w.save_location("Home")
    w.grid_var.set("CN85")
    w.use_grid()
    at_cn85 = lists(app)
    w.save_location("  ")
    assert "Enter a name" in said(app)
    w.save_location("Portable")
    w.place_buttons["Home"].invoke()
    assert app.cfg.grid == "CM87" and app.cfg.local == ["W6YX"] and w.place_var.get() == "Home"
    w.place_buttons["Portable"].invoke()
    assert lists(app) == at_cn85
    assert settings.load(app.settings_file)["locations"] == {"Home": "CM87", "Portable": "CN85"}
    assert w.place_button.cget("text") == "Forget Portable"
    w.place_button.invoke()
    assert app.cfg.locations == {"Home": "CM87"} and lists(app) == at_cn85
    w.undo()
    assert list(app.cfg.locations) == ["Home", "Portable"]
    app.cfg.locations = {str(n): "CM87" for n in range(settings.MAX_LOCATIONS)}
    w.save_location("More")
    assert "saved already" in said(app)


def test_copied_filter_has_only_the_named_spotters(app, monkeypatch):
    # Leave the real clipboard alone: it is the user's.
    monkeypatch.setattr(app.root, "clipboard_clear", lambda: None)
    monkeypatch.setattr(app.root, "clipboard_append", lambda text: None)
    w = opened(app)
    w.copy_buttons["Local"].invoke()
    assert app.copied == "set dx filter Spotter=W6YX-# OR Spotter=W6YX"
    w.copy_buttons["Regional"].invoke()
    assert all(f"Spotter={c}-#" in app.copied for c in app.cfg.regional) and "SpotterCont" not in app.copied


def test_live_activity_counts_each_spotter(app):
    w = opened(app)
    now = app.now()
    for minutes in (0, 3, 20):                                      # the last is too old to count
        app.store.add(Spot("K1ABC", 14050.0, "W6YX-#", now - dt.timedelta(minutes=minutes), "rbn"))
    app.rbn_status = "live"
    w.show_activity()
    assert str(w.table.set("W6YX", "heard")) == "2" and w.table.set("W6YX", "last") == "just now"
    assert str(w.table.set("K2PO/7", "heard")) == "0" and w.table.set("K2PO/7", "last") == "not yet"
    assert "Heard 1 of 3" in w.summary.cget("text")


def test_failed_save_is_reported(app, monkeypatch):
    w = opened(app)
    app.cfg.given.add("local")

    def fail(*a):
        raise OSError("disk full")

    monkeypatch.setattr(settings, "save", fail)
    w.band_buttons[10].invoke()
    assert "could not be saved" in said(app) and "--local" in said(app) and app.cfg.bands == [20, 10]


def test_reminder_colors_the_button_and_marks_the_main_window(app):
    w = opened(app)
    assert "App will request update in 10 days to update spotter activity." in w.status.cget("text")
    assert f"downloaded last on {dt.date.today():%d/%m/%y}." in w.status.cget("text")
    assert str(w.update_button.cget("style")) == "TButton" and not str(app.spotters_button.cget("image")[0] if app.spotters_button.cget("image") else "")
    age_data(app, 11)
    w.show_data()
    assert "Update now?" in w.status.cget("text") and str(w.update_button.cget("style")) == "Due.TButton"
    assert str(app.due_dot) in str(app.spotters_button.cget("image"))
    assert not w.busy                                               # only the button starts a download


@pytest.mark.parametrize("result, message", [
    (search.Updated(0, 0), "you have the newest data"), (search.Updated(0, 0, unpublished=True), "not published"),
    (search.Updated(0, 3), "did not send"), (search.Updated(2, 0, cancelled=True), "cancelled"),
    (search.Updated(2, 0), "Downloaded 2 days. Using 3 spotters"), (search.Updated(2, 1), "1 failed")])
def test_update_refreshes_the_list_and_says_what_happened(app, monkeypatch, result, message):
    w = opened(app)
    app.cfg.local, app.cfg.regional_only = ["N6TV"], ["K7CO"]
    monkeypatch.setattr(search, "update", lambda *a: result)
    w.update_button.invoke()
    assert message in finish(app)
    assert (app.cfg.local == ["W6YX"]) == (result.got > 0 and not result.cancelled)
    assert w.update_button.cget("text") == "Update" and state(w.update_button) == "normal"


def test_first_start_grid_then_update_makes_the_list(app, monkeypatch):
    w = opened(app, data=False)
    assert app.cfg.grid == "CM87" and "Press Update" in said(app) and app.cfg.local == LOCAL_DEFAULT

    def fake(data, progress, cancel):
        write_data(data)
        return search.Updated(7, 0)

    monkeypatch.setattr(search, "update", fake)
    w.update_button.invoke()
    assert "Using 3 spotters near CM87" in finish(app) and app.cfg.local == ["W6YX"]


def test_one_download_with_progress_kept_while_hidden_and_cancel(app, monkeypatch):
    calls = []

    def slow(data, progress, cancel):
        calls.append(data)
        progress(1, 3)
        cancel.wait(5)
        return search.Updated(1, 2, cancelled=cancel.is_set())

    monkeypatch.setattr(search, "update", slow)
    w = opened(app)
    w.update_button.invoke()
    assert wait(lambda: app.drain() or w.progress == (1, 3))
    w.hide()
    app.open_spotters()
    assert "Downloading day 2 of 3" in w.status.cget("text") and w.update_button.cget("text") == "Cancel"
    w.update_button.invoke()
    assert state(w.update_button) == "disabled"
    assert "cancelled" in finish(app) and calls == [app.spotter_data]


def test_unexpected_error_enables_the_button_again(app, monkeypatch):
    monkeypatch.setattr(search, "update", lambda *a: 1 / 0)
    w = opened(app)
    w.update_button.invoke()
    assert "ZeroDivisionError" in finish(app) and state(w.update_button) == "normal"


def test_app_closes_promptly_during_a_download(app, monkeypatch):
    release = threading.Event()
    monkeypatch.setattr(search, "update", lambda *a: release.wait(5))
    w = opened(app)
    w.update_button.invoke()
    worker = next(t for t in threading.enumerate() if t.name == "spotters")
    t0 = time.monotonic()
    app.close()
    assert time.monotonic() - t0 < 1 and worker.is_alive() and worker.daemon
    release.set()
    worker.join(2)


def test_messages_never_move_the_controls_and_text_fits(app):
    w = opened(app)
    app.root.update()
    y, width = w.table.winfo_rooty(), w.winfo_width()
    for text in ("", "Short.", "A long message about the spotters in use. " * 4):
        w._say(text, undo=True)
        app.root.update()
        assert (w.table.winfo_rooty(), w.winfo_width()) == (y, width)


def test_no_text_says_skimmer(app):
    w = opened(app)

    def texts(widget):
        for c in widget.winfo_children():
            try:
                yield str(c.cget("text"))
            except tk.TclError:
                pass
            yield from texts(c)

    assert not [t for t in texts(app.root) if "kimmer" in t]


@pytest.mark.parametrize("due", [False, True])
@pytest.mark.parametrize("width", [375, MIN_SIZE[0]])
def test_button_does_not_cover_the_readout(app, width, due):
    write_data(app.spotter_data)
    age_data(app, 11 if due else 0)
    app.mark_due()
    app.root.geometry(f"{width}x700")
    app.root.update()
    b, m = app.spotters_button, app.mhz_label
    assert b.winfo_x() >= m.winfo_x() + m.winfo_width() and b.winfo_x() + b.winfo_width() <= width
    assert b.winfo_y() + b.winfo_height() <= app.bw_entry.winfo_y()


# ---------- where the window opens ----------

def position(a):
    a.root.update()
    w = a.spotters_window
    return w.winfo_x(), w.winfo_y()


def restart(tk_root, a):
    top = tk.Toplevel(tk_root)
    b = App(top, Config(login="N0CALL"), connect=False, saved=settings.load(a.settings_file), settings_file=a.settings_file)
    top.update()
    return b


@pytest.mark.parametrize("quit_while_open", [False, True])
def test_window_reopens_where_it_was(app, tk_root, quit_while_open):
    app.open_spotters()
    app.root.update()
    app.spotters_window.geometry("+143+87")
    assert position(app) == (143, 87)
    size = app.spotters_window.winfo_width(), app.spotters_window.winfo_height()
    if not quit_while_open:
        app.spotters_window.hide()
        app.root.update()
        app.open_spotters()
        assert position(app) == (143, 87)
        app.spotters_window.hide()
    app.close()
    b = restart(tk_root, app)
    b.open_spotters()
    assert position(b) == (143, 87)
    assert (b.spotters_window.winfo_width(), b.spotters_window.winfo_height()) == size
    b.root.destroy()


def test_position_is_kept_when_the_window_is_never_opened(app, tk_root):
    app.spotters_at = {"w": 630, "h": 900, "x": 143, "y": 87}
    app.close()
    assert settings.load(app.settings_file)["spotters_window"]["x"] == 143


def test_a_position_on_a_missing_monitor_is_not_used(app):
    app.root.geometry("+60+50")
    app.root.update()
    app.spotters_at = {"w": 630, "h": 900, "x": 90000, "y": 87}
    app.open_spotters()
    assert position(app) == (app.root.winfo_x() + 40, app.root.winfo_y() + 40)


def test_a_minimized_window_does_not_overwrite_the_position(app):
    app.open_spotters()
    app.root.update()
    app.spotters_window.geometry("+143+87")
    app.root.update()
    app._save()
    app.spotters_window.iconify()
    app.root.update()
    app._save()
    assert settings.load(app.settings_file)["spotters_window"]["x"] == 143
    app.open_spotters()
    assert position(app) == (143, 87)
