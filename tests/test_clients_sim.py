"""Cluster and POTA clients against the local simulators (no network beyond 127.0.0.1)."""
import queue
import time

from synthetic_panadapter.cluster_client import ClusterClient
from synthetic_panadapter.cluster_parser import connect_commands
from synthetic_panadapter.pota_client import PotaPoller, parse_pota
from synthetic_panadapter.sim.arcluster_sim import ArClusterSim, recorded_dx_lines
from synthetic_panadapter.sim.pota_sim import FIXTURE, PotaSim

SPOTTERS = ["W6YX", "AK6RI-1", "N6TV"]


def drain(q, until, timeout=5.0):
    """Collect queue items until `until(items)` is true or timeout."""
    items, end = [], time.monotonic() + timeout
    while time.monotonic() < end and not until(items):
        try:
            items.append(q.get(timeout=0.05))
        except queue.Empty:
            pass
    return items


def spots(items):
    return [p for _, st, p in items if st == "spot"]


def test_client_logs_in_sends_settings_and_receives_spots():
    sim = ArClusterSim(lines=recorded_dx_lines()[:5]).start()
    q = queue.Queue()
    c = ClusterClient(q, "N6YU-6", SPOTTERS, host="127.0.0.1", port=sim.port)
    c.start()
    items = drain(q, lambda it: len(spots(it)) >= 5)
    c.stop()
    sim.close()
    assert sim.logins[0] == "N6YU-6"
    assert sim.commands[0][:4] == connect_commands(SPOTTERS)
    assert [s.call for s in spots(items)] == ["N6CHU"] * 4 + ["CS3B"]
    statuses = [st for _, st, _ in items if st != "spot"]
    assert statuses[:2] == ["trying", "live"]


def test_client_drops_non_cw_spots():
    cw = recorded_dx_lines()[0]
    lines = [cw.replace(" CW ", " RTTY "), cw.replace(" CW ", " FT8 "),
             "DX de N6YU:      14025.0  EG5TD        up 1                           1900Z", cw]
    sim = ArClusterSim(lines=lines).start()
    q = queue.Queue()
    c = ClusterClient(q, "N6YU-6", SPOTTERS, host="127.0.0.1", port=sim.port)
    c.start()
    items = drain(q, lambda it: len(spots(it)) >= 1)
    time.sleep(0.3)
    while not q.empty():
        items.append(q.get())
    c.stop()
    sim.close()
    got = spots(items)
    assert [(s.call, s.mode) for s in got] == [("N6CHU", "CW")]


def test_client_reconnects_and_resends_every_setting():
    sim = ArClusterSim(lines=recorded_dx_lines()[:3], drop_after=3).start()
    q = queue.Queue()
    c = ClusterClient(q, "N6YU-6", SPOTTERS, host="127.0.0.1", port=sim.port, backoff=(0.1, 0.2))
    c.start()
    items = drain(q, lambda it: len(spots(it)) >= 6)
    c.stop()
    sim.close()
    assert sim.connections >= 2
    assert sim.commands[0][:4] == sim.commands[1][:4] == connect_commands(SPOTTERS)
    assert "down" in [st for _, st, _ in items]


def test_client_honours_node_login_delay():
    sim = ArClusterSim(lines=recorded_dx_lines()[:1], delay_first=7).start()
    q = queue.Queue()
    waits = []

    def fake_sleep(s):
        waits.append(s)
        return False

    c = ClusterClient(q, "N6YU-6", SPOTTERS, host="127.0.0.1", port=sim.port, sleep=fake_sleep)
    c.start()
    drain(q, lambda it: len(spots(it)) >= 1)
    c.stop()
    sim.close()
    assert waits[0] == 7.0


def test_client_down_when_nothing_listens():
    import socket
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    q = queue.Queue()
    c = ClusterClient(q, "N6YU-6", SPOTTERS, host="127.0.0.1", port=port, backoff=(0.05, 0.1), io_timeout=1)
    c.start()
    items = drain(q, lambda it: any(st == "down" for _, st, _ in it))
    c.stop()
    assert [st for _, st, _ in items][:2] == ["trying", "down"]


def test_poller_passes_only_cw_spots():
    sim = PotaSim().start()
    q = queue.Queue()
    p = PotaPoller(q, url=sim.url, period=60)
    p.poll_once()
    sim.close()
    live = [pl for _, st, pl in q.queue if st == "live"]
    assert len(live) == 1 and len(live[0]) == 15
    assert {s.mode for s in live[0]} == {"CW"}


def test_spot_is_cw():
    from datetime import datetime, timezone
    from synthetic_panadapter.spots import Spot
    t = datetime(2026, 12, 8, tzinfo=timezone.utc)
    modes = {m: Spot("K1A", 14030.0, "W6YX-#", t, "rbn", mode=m).is_cw
             for m in ("CW", "cw", " CW", "RTTY", "FT8", "FT4", "SSB", "USB", "")}
    assert modes == {"CW": True, "cw": True, " CW": True, "RTTY": False, "FT8": False,
                     "FT4": False, "SSB": False, "USB": False, "": False}


def test_parse_pota_fixture():
    got = parse_pota(FIXTURE.read_bytes())
    assert len(got) == 70
    first = got[0]
    assert (first.call, first.khz, first.mode, first.extra["reference"]) == ("AE0YM", 14065.5, "CW", "US-5657")
    assert first.time.tzinfo is not None and first.time.isoformat() == "2026-12-07T19:00:16+00:00"


def test_parse_pota_skips_invalid_and_bad_frequency():
    body = b'[{"activator":"a1","frequency":"x","spotTime":"2026-12-07T19:00:00"},' \
           b'{"activator":"a2","frequency":"7030","spotTime":"2026-12-07T19:00:00","invalid":true},' \
           b'{"activator":"a3","frequency":"7031","spotTime":"2026-12-07T19:00:00"}]'
    assert [s.call for s in parse_pota(body)] == ["A3"]


def test_pota_poller_live_then_down_then_live():
    sim = PotaSim().start()
    q = queue.Queue()
    p = PotaPoller(q, url=sim.url, period=999, timeout=2)
    p.poll_once()
    sim.fail = True
    p.poll_once()
    sim.fail = False
    p.poll_once()
    sim.close()
    items = [q.get_nowait() for _ in range(q.qsize())]
    assert [st for _, st, _ in items] == ["trying", "live", "trying", "down", "trying", "live"]
    assert len(items[1][2]) == 15   # CW only: 15 of the 70 fixture spots


def test_client_sends_bye_on_stop():
    sim = ArClusterSim(lines=recorded_dx_lines()[:1]).start()
    q = queue.Queue()
    c = ClusterClient(q, "N6YU-6", SPOTTERS, host="127.0.0.1", port=sim.port)
    c.start()
    drain(q, lambda it: len(spots(it)) >= 1)
    c.stop()
    end = time.monotonic() + 3
    while time.monotonic() < end and "bye" not in sim.commands[0]:
        time.sleep(0.05)
    sim.close()
    assert sim.commands[0][-1] == "bye"


def test_client_raw_mode_passes_node_text():
    sim = ArClusterSim(lines=["DX filter set to: band = 15", recorded_dx_lines()[0]]).start()
    q = queue.Queue()
    c = ClusterClient(q, "N6YU-6", SPOTTERS, host="127.0.0.1", port=sim.port)
    c.raw = True
    c.start()
    items = drain(q, lambda it: len(spots(it)) >= 1)
    c.stop()
    sim.close()
    assert ("rbn", "text", "DX filter set to: band = 15") in items


def test_default_reconnect_wait_is_30_s():
    c = ClusterClient(queue.Queue(), "N6YU-6", SPOTTERS)
    assert (c.backoff_min, c.backoff_max) == (30.0, 30.0)
