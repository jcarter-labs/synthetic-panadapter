from datetime import datetime, timedelta, timezone

import pytest

from synthetic_panadapter.fade import FLOOR, blend, clamp_fade, opacity
from synthetic_panadapter.filtering import SpotStore, merge
from synthetic_panadapter.layout import Scale, place_labels, tick_step, ticks
from synthetic_panadapter.spots import Spot

T0 = datetime(2026, 12, 7, 19, 40, tzinfo=timezone.utc)
LOCAL = {"W6YX", "AK6RI-1", "N6TV"}


def rep(call, khz, spotter, sec=0):
    return Spot(call, khz, spotter, T0 + timedelta(seconds=sec), "rbn")


# --- filtering / merge ---------------------------------------------------------------

def test_outsider_dropped_before_merge_never_blocks_later_local_spot():
    st = SpotStore()
    st.add(rep("AB4KT", 14038.0, "K1RA-4-#", 0))     # outsider first
    st.add(rep("AB4KT", 14038.0, "W6YX-#", 30))      # local later
    v = st.view(LOCAL)
    assert [(m.call, m.spotters, m.reports) for m in v] == [("AB4KT", ("W6YX",), 1)]


def test_only_outsider_gives_nothing():
    st = SpotStore()
    st.add(rep("AB4KT", 14038.0, "K1RA-4-#"))
    assert st.view(LOCAL) == []


def test_two_selected_spotters_merge_into_one_spot():
    # recorded live 2026-12-07: AB4KT 14038.0 from ND7K-# and WA7LNW-#
    v = merge([rep("AB4KT", 14038.0, "ND7K-#", 0), rep("AB4KT", 14038.0, "WA7LNW-#", 5)])
    assert len(v) == 1 and v[0].spotters == ("ND7K", "WA7LNW") and v[0].reports == 2
    assert v[0].time == T0 + timedelta(seconds=5)


@pytest.mark.parametrize("df,merged", [(0.0, True), (0.1, True), (0.3, True), (-0.3, True), (0.301, False), (0.4, False)])
def test_merge_window_is_plus_minus_300_hz(df, merged):
    v = merge([rep("N3RD", 7033.6, "W6YX-#", 0), rep("N3RD", 7033.6 + df, "N6TV-#", 1)])
    assert (len(v) == 1) is merged


def test_different_calls_same_frequency_not_merged():
    assert len(merge([rep("N3RD", 7033.6, "W6YX-#"), rep("N5OT", 7033.6, "N6TV-#")])) == 2


def test_cluster_dupes_from_same_spotter_collapse():
    v = merge([rep("N6CHU", 21034.2, "W6YX-#", 0), rep("N6CHU", 21034.2, "W6YX-#", 60)])
    assert len(v) == 1 and v[0].spotters == ("W6YX",) and v[0].reports == 2


def test_selection_change_refilters_without_new_data():
    st = SpotStore()
    st.add(rep("W0PMO", 18080.0, "K6FOD-#"))
    assert st.view(LOCAL) == []
    assert [m.call for m in st.view(LOCAL | {"K6FOD"})] == ["W0PMO"]


def test_store_prunes_old_reports():
    st = SpotStore(keep=timedelta(minutes=15))
    st.add(rep("OLD1", 14000.0, "W6YX-#", 0))
    st.add(rep("NEW1", 14001.0, "W6YX-#", 600))
    v = st.view(LOCAL, now=T0 + timedelta(minutes=15, seconds=1))
    assert [m.call for m in v] == ["NEW1"] and len(st) == 1


# --- fade ----------------------------------------------------------------------------

@pytest.mark.parametrize("age_s,expect", [(0, 1.0), (300, 1 - (1 - FLOOR) * 0.5), (600, FLOOR), (601, None)])
def test_opacity_linear_to_floor_then_gone(age_s, expect):
    got = opacity(T0, T0 + timedelta(seconds=age_s), 10)
    assert got == (None if expect is None else pytest.approx(expect))


def test_held_opacity_fades_then_stays_at_floor():
    from synthetic_panadapter.fade import held_opacity
    assert held_opacity(T0, T0, 10) == 1.0
    assert held_opacity(T0, T0 + timedelta(minutes=5), 10) == opacity(T0, T0 + timedelta(minutes=5), 10)
    assert held_opacity(T0, T0 + timedelta(minutes=22), 10) == FLOOR


def test_fade_time_clamped_5_to_15():
    assert (clamp_fade(1), clamp_fade(10), clamp_fade(99)) == (5, 10, 15)
    assert opacity(T0, T0 + timedelta(minutes=4, seconds=59), 2) is not None   # clamped to 5 min
    assert opacity(T0, T0 + timedelta(minutes=5, seconds=1), 2) is None


def test_future_time_is_fresh():
    assert opacity(T0 + timedelta(seconds=30), T0, 10) == 1.0


def test_blend():
    assert blend("#000000", "#ffffff", 1.0) == "#000000"
    assert blend("#000000", "#ffffff", 0.0) == "#ffffff"
    assert blend("#0a766e", "#ffffff", 0.5) == "#84bab6"


# --- layout --------------------------------------------------------------------------

SHOT = Scale(14050.0, 50.0, 292.0, 1391.0)   # measured screenshot: 14075 @ 292, 14025 @ 1391


def test_scale_matches_screenshot_ticks():
    assert SHOT.px_per_khz == pytest.approx(21.98, abs=0.01)
    for khz, y in [(14070, 402), (14060, 622), (14050, 842), (14040, 1061), (14030, 1281)]:
        assert SHOT.y(khz) == pytest.approx(y, abs=1.0)
    assert SHOT.khz(SHOT.y(14033.3)) == pytest.approx(14033.3)


def test_ticks_match_screenshot_labels():
    majors, minors = ticks(SHOT)
    assert majors == [14075, 14070, 14060, 14050, 14040, 14030, 14025]
    assert minors == [14065, 14055, 14045, 14035]


@pytest.mark.parametrize("ppk,step", [(21.98, 10), (2.2, 100), (60, 5), (400, 0.5)])
def test_tick_step(ppk, step):
    assert tick_step(ppk) == step


def test_place_labels_no_overlap_order_kept_and_in_bounds():
    targets = [100, 101, 102, 103, 500, 990]
    out = place_labels(targets, 28, 0, 1000)
    assert all(out[i + 1] - out[i] >= 28 - 1e-9 for i in range(len(out) - 1))
    assert out[4] == 500                          # isolated label stays on target
    assert out[5] <= 1000 - 14                     # clamped inside bottom
    assert sum(out[:4]) / 4 == pytest.approx(101.5)  # cluster centered on its targets


def test_place_labels_cascading_merge():
    out = place_labels([100, 120, 140, 160], 28, 0, 1000)
    assert [b - a for a, b in zip(out, out[1:])] == [28, 28, 28]
    assert sum(out) / 4 == pytest.approx(130)


def test_place_labels_drops_lowest_priority_when_full():
    out = place_labels([10, 20, 30, 40], 30, 0, 90, priority=[4, 1, 3, 2])  # room for 3
    assert out[1] is None and all(o is not None for i, o in enumerate(out) if i != 1)


def test_place_labels_empty():
    assert place_labels([], 28, 0, 100) == []


def test_view_none_selects_all_and_range_limits():
    st = SpotStore()
    st.add(rep("NA1", 14040.0, "K1RA-4-#"))
    st.add(rep("LOC", 14041.0, "W6YX-#"))
    st.add(rep("FAR", 14100.0, "K1RA-4-#"))
    assert [m.call for m in st.view(None)] == ["NA1", "LOC", "FAR"]
    assert [m.call for m in st.view(None, khz_range=(14025, 14075))] == ["NA1", "LOC"]
    assert [m.call for m in st.view(LOCAL, khz_range=(14025, 14075))] == ["LOC"]


def test_range_padding_keeps_edge_merge():
    st = SpotStore()
    st.add(rep("EDGE", 14075.2, "W6YX-#", 0))
    st.add(rep("EDGE", 14074.9, "N6TV-#", 5))
    v = st.view(LOCAL, khz_range=(14025, 14075))
    assert len(v) == 1 and v[0].reports == 2
