"""Saved settings: validation, file round trip, command-line precedence, window placement."""
import json
import tkinter as tk

from synthetic_panadapter import settings
from synthetic_panadapter.app import MIN_SIZE, App
from synthetic_panadapter.config import SIM_LOGIN, Config, parse_args

GOOD = {
    "center_mhz": 7.03, "bw_khz": 20.0, "spotters": "Local", "fade_min": 5,
    "login": "N6YU-6", "local": ["W6YX", "N6TV"], "regional_only": ["K6FOD"],
    "window": {"w": 400, "h": 900, "x": 120, "y": 40},
    "spotters_window": {"w": 630, "h": 900, "x": -500, "y": 40},
}


def test_clean_keeps_valid_fields():
    assert settings.clean(GOOD) == GOOD


def test_clean_drops_each_invalid_field_and_keeps_the_rest():
    bad = {
        "center_mhz": 99.0, "bw_khz": "50", "spotters": "Global", "fade_min": True,
        "login": "not a call", "local": [], "regional_only": ["K6FOD", 7],
        "window": {"w": 400, "h": 900, "x": 1.5, "y": 0}, "spotters_window": [1, 2], "unknown": 1,
    }
    assert settings.clean(bad) == {}
    assert settings.clean({**bad, "bw_khz": 30}) == {"bw_khz": 30.0}
    assert settings.clean({"fade_min": 16}) == {} and settings.clean({"fade_min": 4}) == {}


def test_clean_of_a_non_dict_is_empty():
    assert settings.clean([1, 2]) == {} and settings.clean(None) == {}


def test_load_missing_corrupt_or_non_dict_file_gives_defaults(tmp_path):
    p = tmp_path / "settings.json"
    assert settings.load(p) == {}
    p.write_text("{not json", encoding="utf-8")
    assert settings.load(p) == {}
    p.write_text("[]", encoding="utf-8")
    assert settings.load(p) == {}


def test_save_then_load_round_trip_leaves_no_temp_file(tmp_path):
    p = tmp_path / "sub" / "settings.json"
    settings.save(p, GOOD)
    assert settings.load(p) == GOOD
    assert not (p.parent / "settings.tmp").exists()


def test_settings_path_uses_appdata(monkeypatch, tmp_path):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    assert settings.settings_path() == tmp_path / "synthetic-panadapter" / "settings.json"


def test_saved_login_and_lists_apply_unless_given_on_command_line():
    cfg = settings.apply_to_config(parse_args([]), GOOD)
    assert (cfg.login, cfg.local, cfg.regional_only) == ("N6YU-6", ["W6YX", "N6TV"], ["K6FOD"])
    cfg = settings.apply_to_config(parse_args(["--login", "N6YU-7", "--local", "AK6RI-1"]), GOOD)
    assert (cfg.login, cfg.local, cfg.regional_only) == ("N6YU-7", ["AK6RI-1"], ["K6FOD"])


def test_parse_args_records_only_options_given():
    assert parse_args([]).given == set()
    assert parse_args(["--regional", "K6FOD"]).given == {"regional_only"}


SCREEN = (0, 0, 1920, 1080)


def test_place_window_keeps_an_on_screen_position():
    assert settings.place_window({"w": 400, "h": 900, "x": 100, "y": 50}, SCREEN, MIN_SIZE) == "400x900+100+50"


def test_place_window_drops_a_position_off_every_monitor():
    assert settings.place_window({"w": 400, "h": 900, "x": 3000, "y": 50}, SCREEN, MIN_SIZE) == "400x900"
    assert settings.place_window({"w": 400, "h": 900, "x": 100, "y": -200}, SCREEN, MIN_SIZE) == "400x900"


def test_place_window_accepts_a_monitor_left_of_the_primary():
    left_and_primary = (-1920, 0, 3840, 1080)
    assert settings.place_window({"w": 400, "h": 900, "x": -1500, "y": 0}, left_and_primary, MIN_SIZE) == "400x900+-1500+0"


def test_place_window_clamps_size_to_minimum_and_screen():
    assert settings.place_window({"w": 100, "h": 100, "x": 0, "y": 0}, SCREEN, MIN_SIZE) == "300x600+0+0"
    assert settings.place_window({"w": 5000, "h": 5000, "x": 0, "y": 0}, SCREEN, MIN_SIZE) == "1920x1080+0+0"


def test_app_opens_with_saved_controls(tk_root):
    top = tk.Toplevel(tk_root)
    a = App(top, Config(), connect=False, saved=GOOD)
    top.update()
    try:
        assert (a.center_mhz, a.bw_khz, a.spotters_var.get(), a.fade_min) == (7.03, 20.0, "Local", 5)
        assert a.center_var.get() == "7.030" and a.bw_var.get() == "20"
    finally:
        top.destroy()


def test_close_saves_controls_window_and_an_unconfirmed_entry(tk_root, tmp_path):
    p = tmp_path / "settings.json"
    top = tk.Toplevel(tk_root)
    a = App(top, Config(login="N6YU-7"), connect=False, settings_file=p)
    top.update()
    a.center_var.set("21.040")          # typed but not confirmed with Enter
    a.spotters_var.set("Continental (NA)")
    a.close()
    saved = json.loads(p.read_text(encoding="utf-8"))
    assert saved["center_mhz"] == 21.04 and saved["spotters"] == "Continental (NA)"
    assert saved["login"] == "N6YU-7" and saved["fade_min"] == 10
    assert set(saved["window"]) == {"w", "h", "x", "y"} and saved["window"]["w"] >= MIN_SIZE[0]
    assert settings.clean(saved) == saved


def test_close_without_a_settings_file_writes_nothing(tk_root, tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    top = tk.Toplevel(tk_root)
    a = App(top, Config(), connect=False)
    top.update()
    a.close()
    assert not any(tmp_path.iterdir())


def test_close_still_closes_when_the_save_fails(tk_root, tmp_path):
    blocker = tmp_path / "file"
    blocker.write_text("x")
    top = tk.Toplevel(tk_root)
    a = App(top, Config(), connect=False, settings_file=blocker / "settings.json")   # parent is a file
    top.update()
    a.close()
    assert not top.winfo_exists()


def test_sim_placeholder_login_is_not_saved_but_a_real_one_is(tk_root):
    for cfg, expected in ((Config(login=SIM_LOGIN, sim=True), None), (Config(login="G4ABC-1"), "G4ABC-1")):
        top = tk.Toplevel(tk_root)
        a = App(top, cfg, connect=False)
        top.update()
        try:
            assert a.values().get("login") == expected
        finally:
            top.destroy()
