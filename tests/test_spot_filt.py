"""Receiver lists from spot_filt, using a stand-in program (spot_filt itself is not needed)."""
import subprocess
import sys

import pytest

from synthetic_panadapter import app, settings, spot_filt
from synthetic_panadapter.config import Config, parse_args

HEAD = "Skimmers within 100 km (62 mi) of CM87vk, 7 day(s) to 20261226\n"
NONE = "Error: no active skimmers within 100 km (62 mi) of DN13 on those bands; nearest is N7OR at 130 km\n"


def line(*calls):
    return ("SET DX FILTER Skimmer AND NOT SkimBusted AND Mode=CW AND (Band=40 OR Band=20) AND "
            f"(Spotter=[{','.join(c + '-#' for c in calls)}])\n")


GOOD = {"local": (0, line("W6YX", "AK6RI-1"), HEAD), "regional": (0, line("W6YX", "AK6RI-1", "K2PO/7"), HEAD)}


@pytest.fixture
def fake(monkeypatch):
    """Answers per tier: (exit code, stdout, stderr), or an exception to raise."""
    answers = dict(GOOD)

    def run(cmd, **kw):
        assert kw["input"] == "" and kw["timeout"]
        a = answers[cmd[cmd.index("--spotters") + 1]]
        if isinstance(a, Exception):
            raise a
        return subprocess.CompletedProcess(cmd, *a)

    monkeypatch.setattr(spot_filt.shutil, "which", lambda name: "spot_filt.cmd")
    monkeypatch.setattr(spot_filt.subprocess, "run", run)
    return answers


def test_parse_spotters():
    assert spot_filt.parse_spotters(line("W6YX", "AK6RI-1", "K2PO/7", "W6YX")) == ["W6YX", "AK6RI-1", "K2PO/7"]
    for bad in ("", "SET DX FILTER Skimmer", "Spotter=[]", "Spotter=[???]"):
        with pytest.raises(spot_filt.SpotFiltError):
            spot_filt.parse_spotters(bad)


def test_both_lists_replaced(fake):
    cfg = Config()
    notes = spot_filt.update_config(cfg)
    assert cfg.local == ["W6YX", "AK6RI-1"]
    assert cfg.regional == ["W6YX", "AK6RI-1", "K2PO/7"]
    assert notes == ["Local receivers: W6YX, AK6RI-1", "Regional receivers: W6YX, AK6RI-1, K2PO/7"]


def test_lists_survive_saving_when_regional_adds_nothing(fake):
    fake["regional"] = fake["local"]
    cfg = Config()
    spot_filt.update_config(cfg)
    saved = settings.clean({"local": cfg.local, "regional_only": cfg.regional_only})
    assert settings.apply_to_config(Config(), saved).regional == ["W6YX", "AK6RI-1"]


def test_no_local_receivers_uses_regional(fake):
    fake["local"] = (1, "", NONE)
    cfg = Config()
    notes = spot_filt.update_config(cfg)
    assert cfg.local == cfg.regional == ["W6YX", "AK6RI-1", "K2PO/7"]
    assert "Local uses the Regional receivers" in notes[0]


def test_old_data_is_reported(fake):
    fake["regional"] = (0, GOOD["regional"][1], "Warning: skimmer data is 9 days old; run --update.\n" + HEAD)
    assert "9 days old" in spot_filt.update_config(Config())[0]


@pytest.mark.parametrize("tier", ["local", "regional"])
@pytest.mark.parametrize("answer, message", [
    ((0, line("W6YX"), ""), "no grid square"),              # built-in California list
    ((1, "", "Error: no skimmer data yet; run spot_filt with --update\n"), "no skimmer data yet"),
    ((1, "", ""), "exit code 1"),
    ((0, "", HEAD), "no receivers"),
    (subprocess.TimeoutExpired("spot_filt", 30), "no answer"),
    (OSError("blocked"), "could not start"),
])
def test_failure_changes_neither_list(fake, tier, answer, message):
    fake[tier] = answer
    cfg = Config()
    notes = spot_filt.update_config(cfg)
    assert len(notes) == 1 and message in notes[0] and "not changed" in notes[0]
    assert cfg == Config()


def test_command_missing(monkeypatch):
    monkeypatch.setattr(spot_filt.shutil, "which", lambda name: None)
    cfg = Config()
    assert "not found" in spot_filt.update_config(cfg)[0]
    assert cfg == Config()


@pytest.mark.skipif(sys.platform != "win32", reason="Windows only")
def test_runs_a_real_cmd_file(tmp_path):
    (tmp_path / "out.txt").write_text(line("W6YX"))
    (tmp_path / "err.txt").write_text(HEAD)
    exe = tmp_path / "spot_filt.cmd"
    exe.write_text('@echo off\ntype "%~dp0out.txt"\ntype "%~dp0err.txt" 1>&2\n')
    assert spot_filt.fetch("local", str(exe)) == (["W6YX"], None)


def test_option_conflicts_with_explicit_lists():
    assert parse_args(["--spot-filt"]).spot_filt and not parse_args([]).spot_filt
    for other in ("--local", "--regional"):
        with pytest.raises(SystemExit):
            parse_args(["--spot-filt", other, "W6YX"])


@pytest.mark.parametrize("argv, calls", [(["--spot-filt"], 1), ([], 0)])
def test_main_runs_it_only_when_asked_and_after_saved_lists(monkeypatch, tmp_path, argv, calls):
    seen = []

    class Stop(Exception):
        pass

    def no_window():
        raise Stop

    path = tmp_path / "settings.json"
    settings.save(path, {"local": ["K1ABC"], "login": "N0CALL"})
    monkeypatch.setattr(app.settings, "settings_path", lambda: path)
    monkeypatch.setattr(app.spot_filt, "update_config", lambda cfg: seen.append(cfg.local) or [])
    monkeypatch.setattr(app.tk, "Tk", no_window)
    with pytest.raises(Stop):
        app.main(argv)
    assert seen == [["K1ABC"]] * calls
