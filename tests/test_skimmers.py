"""Skimmer search, window and Apply, on made-up data (no network beyond 127.0.0.1)."""
import datetime as dt
import hashlib
import json
import queue
import threading
import time
import tkinter as tk
import tomllib
from pathlib import Path

import pytest

from synthetic_panadapter import settings, skimmers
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
    body = (Path(skimmers.__file__).parent / name).read_bytes().replace(b"\r\n", b"\n")   # git may convert line ends
    assert hashlib.sha256(body).hexdigest() == COPIES[name], "change this file in spot_filt, then copy it again"


def test_overrides_file_is_found_and_packaged():
    assert skimmers.finder.OVERRIDES.exists()       # the finder says nothing if it is missing
    project = tomllib.loads((Path(__file__).parents[1] / "pyproject.toml").read_text(encoding="utf-8"))
    assert "*.csv" in project["tool"]["setuptools"]["package-data"]["synthetic_panadapter.skimmers"]


# ---------- choose ----------

def test_choose_splits_local_and_regional_and_names_a_rejected_call(tmp_path):
    c = skimmers.choose("CM87", [20], write_data(tmp_path))
    assert c.local == ["W6YX"] and set(c.regional) == {"W6YX", "K2PO/7", "WA7LNW"}
    assert c.regional[0] == "W6YX" and len(c.rows) == 3
    assert c.notes == ["Left out, not a usable callsign: JH7CSU1."]


def test_no_local_skimmers_uses_regional(tmp_path):
    c = skimmers.choose("CM87", [20], write_data(tmp_path, {"K2PO/7": "CN85"}))
    assert c.local == c.regional == ["K2PO/7"]
    assert "Local will use the Regional list" in c.notes[0]


def test_old_data_is_reported(tmp_path):
    c = skimmers.choose("CM87", [20], write_data(tmp_path, {"W6YX": "CM87"}, age=9))
    assert c.notes == ["Skimmer data is 9 days old; press Update data."]


def test_nothing_in_range_names_the_nearest(tmp_path):
    write_data(tmp_path)
    with pytest.raises(skimmers.FinderError, match="nearest is .* km"):
        skimmers.choose("IO91", [20], tmp_path)
    with pytest.raises(skimmers.FinderError, match="on those bands$"):
        skimmers.choose("CM87", [10], tmp_path)


def test_no_data_names_the_button_not_an_option(tmp_path):
    with pytest.raises(skimmers.FinderError) as e:
        skimmers.choose("CM87", [20], tmp_path)
    assert "press Update data" in str(e.value) and "--" not in str(e.value)
    assert skimmers.status(tmp_path) == "none; press Update data"


@pytest.mark.parametrize("name", ["nodes.json", "day"])
@pytest.mark.parametrize("text", ["{cut off", "[]", '{"W6YX": 3}'])
def test_damaged_data_is_reported_and_update_removes_it(tmp_path, name, text):
    write_data(tmp_path)
    path = tmp_path / name if name == "nodes.json" else next(tmp_path.glob("day_*.json"))
    path.write_text(text)
    with pytest.raises(skimmers.FinderError, match="damaged"):
        skimmers.choose("CM87", [20], tmp_path)

    def offline(url, timeout):
        raise OSError("offline")

    log = []
    try:
        skimmers.update(tmp_path, log.append, opener=offline)
    except skimmers.FinderError as e:
        assert name == "nodes.json" and "node list" in str(e)
    assert not path.exists() and "damaged" in log[0]


def test_update_reports_skipped_days_as_progress(tmp_path):
    write_data(tmp_path)

    def offline(url, timeout):
        raise OSError("offline")

    log = []
    skimmers.update(tmp_path, log.append, opener=offline)
    assert len(log) == 6 and all("skipped (offline)" in m for m in log)


@pytest.mark.parametrize("text", ["", "CM", "ZZ99", "CM87v", "CM87\nbye"])
def test_bad_grid(text):
    with pytest.raises(ValueError):
        skimmers.check_grid(text)


def test_grid_and_bands_are_normalized():
    assert skimmers.check_grid(" cm87VK ") == "CM87vk"
    assert skimmers.check_bands("40, 20,40") == [40, 20]
    for bad in ("", "40,", "21", "x"):
        with pytest.raises(ValueError):
            skimmers.check_bands(bad)


# ---------- callsign check and settings ----------

def test_a_line_break_cannot_reach_the_cluster():
    assert valid_call("W6YX") and not valid_call("W6YX\n")
    assert settings.clean({"login": "N0CALL\n", "local": ["W6YX\n"]}) == {}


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
    """Run the app's queue loop until the window's job is done."""
    def done():
        a.drain()
        return not a.skimmers_window.busy
    assert wait(done)
    a.root.update()
    return a.skimmers_window.message.cget("text")


def search(a, grid="CM87", bands="20"):
    a.open_skimmers()
    w = a.skimmers_window
    w.grid_var.set(grid)
    w.bands_var.set(bands)
    w.find()
    return w, finish(a)


def state(button):
    return str(button.cget("state"))


def test_find_previews_and_apply_changes_and_saves(app):
    write_data(app.skimmer_data)
    now = app.now()
    app.store.add(Spot("K1ABC", 14050.0, "K2PO/7-#", now, "rbn"))
    app.redraw()
    w, text = search(app)
    assert "3 skimmers near CM87" in text and len(w.table.get_children()) == 3
    assert app.cfg.local == LOCAL_DEFAULT and not app.drawn          # a preview changes nothing
    assert not app.settings_file.exists()

    sent = []
    app.cluster = type("Client", (), {"set_spotters": lambda self, s: sent.append(s)})()
    w.apply()
    app.cluster = None
    assert "Applied" in w.message.cget("text")
    assert app.cfg.local == ["W6YX"] and set(app.cfg.regional) == {"W6YX", "K2PO/7", "WA7LNW"}
    assert sent == [app.cfg.regional]
    assert [d.call for d in app.drawn] == ["K1ABC"]                 # a held spot appears at once
    saved = settings.load(app.settings_file)
    again = settings.apply_to_config(Config(), saved)
    assert (again.local, again.regional, again.grid, again.bands) == (app.cfg.local, app.cfg.regional, "CM87", [20])
    app.close()
    assert settings.load(app.settings_file)["grid"] == "CM87"       # closing does not erase it


def test_closing_the_window_discards_the_preview(app):
    write_data(app.skimmer_data)
    w, _ = search(app)
    w.hide()
    app.open_skimmers()
    assert w.grid_var.get() == "" and w.choice is None and state(w.apply_button) == "disabled"
    assert app.cfg.local == LOCAL_DEFAULT


@pytest.mark.parametrize("grid, bands, message", [
    ("nowhere", "20", "not a valid grid"), ("CM87", "21", "not a valid band"),
    ("IO91", "20", "no active skimmers"), ("CM87", "20", "no skimmer data yet")])
def test_failure_changes_nothing(app, grid, bands, message):
    if message != "no skimmer data yet":
        write_data(app.skimmer_data)
    w, text = search(app, grid, bands)
    assert text.startswith("Error: ") and message in text
    assert state(w.apply_button) == "disabled" and state(w.find_button) == "normal"
    w.apply()
    assert (app.cfg.local, app.cfg.regional_only) == (LOCAL_DEFAULT, REGIONAL_ONLY_DEFAULT)


def test_failed_save_is_reported_and_command_line_lists_are_mentioned(app, monkeypatch):
    write_data(app.skimmer_data)
    w, _ = search(app)
    app.cfg.given.add("local")

    def fail(*a):
        raise OSError("disk full")

    monkeypatch.setattr(settings, "save", fail)
    w.apply()
    assert "could not be saved" in w.message.cget("text") and "--local" in w.message.cget("text")
    assert app.cfg.local == ["W6YX"]


def test_one_download_at_a_time_with_progress_kept_while_hidden(app, monkeypatch):
    release, calls = threading.Event(), []

    def slow(data, log):
        calls.append(data)
        log("20261227: skipped (offline)")
        release.wait(5)

    monkeypatch.setattr(skimmers, "update", slow)
    app.open_skimmers()
    w = app.skimmers_window
    w.update_data()
    w.update_data()
    w.find()
    assert state(w.find_button) == state(w.update_button) == "disabled"
    assert wait(lambda: app.drain() or w.log)
    w.hide()
    app.open_skimmers()
    assert "skipped" in w.message.cget("text")
    release.set()
    text = finish(app)
    assert calls == [app.skimmer_data] and "skipped" in text and "Press Find" in text


def test_unexpected_error_enables_the_buttons_again(app, monkeypatch):
    monkeypatch.setattr(skimmers, "update", lambda data, log: 1 / 0)
    app.open_skimmers()
    app.skimmers_window.update_data()
    assert "ZeroDivisionError" in finish(app)
    assert state(app.skimmers_window.update_button) == "normal"


def test_app_closes_promptly_during_a_download(app, monkeypatch):
    release = threading.Event()
    monkeypatch.setattr(skimmers, "update", lambda data, log: release.wait(5))
    app.open_skimmers()
    app.skimmers_window.update_data()
    worker = next(t for t in threading.enumerate() if t.name == "skimmers")
    t0 = time.monotonic()
    app.close()
    assert time.monotonic() - t0 < 1 and worker.is_alive() and worker.daemon
    release.set()
    worker.join(2)


@pytest.mark.parametrize("width", [375, MIN_SIZE[0]])
def test_button_does_not_cover_the_readout(app, width):
    app.root.geometry(f"{width}x700")
    app.root.update()
    b, m = app.skimmers_button, app.mhz_label
    assert b.winfo_x() >= m.winfo_x() + m.winfo_width() and b.winfo_x() + b.winfo_width() <= width
    assert b.winfo_y() + b.winfo_height() <= app.bw_entry.winfo_y()
