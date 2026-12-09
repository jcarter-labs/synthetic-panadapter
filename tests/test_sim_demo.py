"""Demo spots in the cluster simulator: --sim must show RBN spots in the opening window."""
from datetime import datetime, timezone

from synthetic_panadapter.cluster_parser import parse_line
from synthetic_panadapter.config import parse_args
from synthetic_panadapter.sim.arcluster_sim import ArClusterSim, demo_dx_lines, recorded_dx_lines

NOW = datetime(2026, 12, 8, 23, 0, tzinfo=timezone.utc)


def test_demo_lines_parse_as_cw_spots_from_selected_receivers_in_window():
    cfg = parse_args([])
    receivers = set(cfg.local) | set(cfg.regional_only)
    spots = [parse_line(ln, NOW) for ln in demo_dx_lines()]
    assert spots and all(s is not None for s in spots)
    for s in spots:
        assert s.mode == "CW"
        assert 14025.0 <= s.khz <= 14075.0
        assert s.spotter.removesuffix("-#") in receivers


def test_demo_lines_include_one_station_heard_by_two_receivers_within_300_hz():
    spots = [parse_line(ln, NOW) for ln in demo_dx_lines()]
    pairs = [(a, b) for a in spots for b in spots
             if a is not b and a.call == b.call and a.spotter != b.spotter and abs(a.khz - b.khz) <= 0.3]
    assert pairs


def test_default_simulator_sends_demo_spots_before_recorded_session():
    sim = ArClusterSim()
    try:
        assert sim.lines == demo_dx_lines() + recorded_dx_lines()
    finally:
        sim.close()
