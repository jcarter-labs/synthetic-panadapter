from datetime import datetime, timezone
from pathlib import Path

from scripts.panadapter.cluster_parser import connect_commands, is_prompt, parse_line, spot_time, spotter_filter_command

FIX = Path(__file__).parent / "fixtures" / "nc7j_session_20261207T1938Z.txt"
NOW = datetime(2026, 12, 7, 19, 39, 30, tzinfo=timezone.utc)


def _recorded_lines():
    for ln in FIX.read_text(encoding="utf-8").splitlines():
        if ln.startswith("[") and "] " in ln:
            yield ln.split("] ", 1)[1]


def test_parse_recorded_skimmer_line():
    s = parse_line("DX de K1RA-4-#:  21034.2  N6CHU        CW 31 dB 24 WPM CQ             1938Z", NOW)
    assert (s.call, s.khz, s.spotter, s.spotter_base, s.mode) == ("N6CHU", 21034.2, "K1RA-4-#", "K1RA-4", "CW")
    assert s.extra == {"db": 31, "wpm": 24, "kind": "CQ"}
    assert s.time == datetime(2026, 12, 7, 19, 38, tzinfo=timezone.utc)


def test_parse_long_spotter_with_single_space():
    s = parse_line("DX de KM3T-3-2-#: 7033.6  N3RD         CW 36 dB 25 WPM CQ             1939Z", NOW)
    assert (s.spotter, s.khz, s.call) == ("KM3T-3-2-#", 7033.6, "N3RD")


def test_parse_human_spot_without_skimmer_fields():
    s = parse_line("DX de N6YU:      14025.0  EG5TD        up 1                           1900Z", NOW)
    assert (s.call, s.mode, s.comment) == ("EG5TD", "", "up 1")


def test_every_recorded_dx_line_parses_and_nothing_else_does():
    lines = list(_recorded_lines())
    dx = [ln for ln in lines if ln.startswith("DX de ")]
    assert len(dx) == 31
    assert all(parse_line(ln, NOW) for ln in dx)
    assert not any(parse_line(ln, NOW) for ln in lines if not ln.startswith("DX de "))


def test_prompt_detection():
    assert is_prompt("N6YU-6 de NC7J 07-Dec 1938Z arc6>")
    assert not is_prompt("DX filter cleared.")


def test_spot_time_wraps_midnight():
    late = datetime(2026, 12, 8, 0, 1, tzinfo=timezone.utc)
    assert spot_time("2359", late) == datetime(2026, 12, 7, 23, 59, tzinfo=timezone.utc)


def test_filter_never_excludes_node_dupes_and_matches_skimmer_suffix():
    cmd = spotter_filter_command(["w6yx", "AK6RI-1"])
    assert cmd == ("set dx filter Spotter=W6YX-# OR Spotter=W6YX OR Spotter=AK6RI-1-# OR Spotter=AK6RI-1"
                   " OR SpotterCont=NA")
    assert "SkimDupe" not in cmd


def test_connect_commands_always_include_filter():
    cmds = connect_commands(["N6TV"])
    assert cmds[-1].startswith("set dx filter ") and "N6TV-#" in cmds[-1]


def test_filter_without_continent():
    assert spotter_filter_command(["N6TV"], continent=None) == "set dx filter Spotter=N6TV-# OR Spotter=N6TV"
