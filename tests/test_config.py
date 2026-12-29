import pytest

from synthetic_panadapter import app, settings
from synthetic_panadapter.config import (LOCAL_DEFAULT, REGIONAL_ONLY_DEFAULT, SIM_LOGIN, Config, parse_args,
                                         resolve_login, valid_call)


def test_defaults_are_idea_md_lists():
    c = parse_args([])
    assert c.local == ["W6YX", "AK6RI-1", "N6TV"] == LOCAL_DEFAULT
    assert c.regional == LOCAL_DEFAULT + REGIONAL_ONLY_DEFAULT
    assert len(c.regional) == 13
    assert c.login == ""


def test_local_override_also_feeds_regional():
    c = parse_args(["--local", "k6xx, w6yx"])
    assert c.local == ["K6XX", "W6YX"]
    assert c.spotters("Local") == {"K6XX", "W6YX"}
    assert c.regional[:2] == ["K6XX", "W6YX"] and "K6FOD" in c.regional


def test_regional_override_replaces_regional_only():
    c = parse_args(["--regional", "N7XYZ,KW7MM-2"])
    assert c.regional == LOCAL_DEFAULT + ["N7XYZ", "KW7MM-2"]


def test_duplicates_removed():
    assert parse_args(["--local", "W6YX,w6yx"]).local == ["W6YX"]


@pytest.mark.parametrize("bad", ["--local=", "--local=12345", "--regional=W6YX,not a call"])
def test_bad_call_is_usage_error(bad, capsys):
    with pytest.raises(SystemExit) as e:
        parse_args([bad])
    assert e.value.code == 2
    assert "error" in capsys.readouterr().err


@pytest.mark.parametrize("call", ["W6YX", "AK6RI-1", "KW7MM-2", "W1AW/7", "N6YU-6", "EG5TD", "KH6/N6YU"])
def test_valid_calls(call):
    assert valid_call(call)


def test_continental_selects_all():
    from synthetic_panadapter.config import CONTINENTAL, SELECTIONS
    assert SELECTIONS == ("Local", "Regional", "Continental (NA)")
    assert parse_args([]).spotters(CONTINENTAL) is None


def test_no_login_and_no_sim_stops_with_instruction():
    with pytest.raises(SystemExit) as e:
        resolve_login(parse_args([]))
    assert "--login YOURCALL" in str(e.value)


def test_login_from_command_line_or_saved_settings_is_kept():
    assert resolve_login(parse_args(["--login", "g4abc"])).login == "G4ABC"
    cfg = settings.apply_to_config(parse_args([]), {"login": "G4ABC-1"})
    assert resolve_login(cfg).login == "G4ABC-1"


def test_sim_without_login_gets_a_placeholder():
    assert resolve_login(parse_args(["--sim"])).login == SIM_LOGIN


def test_main_without_a_login_opens_the_window_without_connecting(tmp_path, monkeypatch):
    class Stop(Exception):
        pass

    seen = []

    def fake_app(root, cfg, *a, **kw):
        seen.append(cfg.login)
        raise Stop

    monkeypatch.setattr(settings, "settings_path", lambda: tmp_path / "settings.json")
    monkeypatch.setattr(app.tk, "Tk", lambda: None)
    monkeypatch.setattr(app, "App", fake_app)
    with pytest.raises(Stop):
        app.main([])
    assert seen == [""] and not (tmp_path / "settings.json").exists()
