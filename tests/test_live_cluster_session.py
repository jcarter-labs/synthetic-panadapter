from scripts.live_cluster_session import BUDGET_S, phases, spotter_filter


def test_spotter_filter_matches_skimmer_and_plain():
    assert spotter_filter(["W6YX", "AK6RI-1"]) == (
        "(Spotter=W6YX-# OR Spotter=W6YX OR Spotter=AK6RI-1-# OR Spotter=AK6RI-1)"
    )


def test_phases_fit_budget_and_restore_filter():
    ph = phases(15)
    assert sum(s for *_, s in ph) + 10 + 6 + 1.5 <= 60
    assert BUDGET_S <= 55
    assert ph[-1][1] == "set dx filter"  # leaves the node with no filter
    assert "band=15 AND SkimDupe" in ph[2][1]
