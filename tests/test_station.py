"""Changing the callsign and the cluster (no network beyond 127.0.0.1)."""
import queue
import time
import tkinter as tk
from datetime import timedelta

import pytest

from synthetic_panadapter import clusters, settings, spotters_window
from synthetic_panadapter.app import MIN_SIZE, App
from synthetic_panadapter.cluster_client import ClusterClient
from synthetic_panadapter.clusters import CLUSTERS, near_region
from synthetic_panadapter.config import SIM_LOGIN, Config
from synthetic_panadapter.sim.arcluster_sim import ArClusterSim
from synthetic_panadapter.spots import Spot

# As recorded from K3LR and G3FCA-8, whose prompt is not "login:".
OTHER_BANNER = ("At the login prompt please enter your amateur radio callsign.\r\n"
                "Please enter your call:  \r\n")


def wait(until, timeout=5.0):
    end = time.monotonic() + timeout
    while not until() and time.monotonic() < end:
        time.sleep(0.02)
    return until()


def ready(sim, n=0):
    return len(sim.commands) > n and len(sim.commands[n]) >= 4


@pytest.fixture
def sims():
    made = []

    def make(**kw):
        made.append(ArClusterSim(lines=[], **kw).start())
        return made[-1]

    yield make
    for s in made:
        s.close()


def client(sim, **kw):
    c = ClusterClient(queue.Queue(), "N0CALL-2", ["W6YX"], host="127.0.0.1", port=sim.port, **kw)
    c.start()
    return c


# ---------- clusters ----------

def test_six_clusters_in_two_groups_of_three():
    assert [sum(c.region == r for c in CLUSTERS.values()) for r in clusters.REGIONS] == [3, 3]
    assert near_region("CM87vk") == "North America" and near_region("IO91") == "Europe"
    assert near_region("") is None and near_region("CM") is None


# ---------- connection ----------

@pytest.mark.parametrize("newline", ["", "\r\n"])
def test_other_login_prompt_is_answered(sims, newline):
    sim = sims(banner=OTHER_BANNER.rstrip() + "  " + newline)
    c = client(sim)
    assert wait(lambda: ready(sim))
    c.stop()
    assert sim.logins == ["N0CALL-2"]


def test_switching_cluster_logs_off_and_connects_at_once(sims):
    a, b = sims(), sims(banner=OTHER_BANNER)
    c = client(a)
    assert wait(lambda: ready(a))
    c.set_station("N0CALL-2", "localhost", b.port)      # a different host name: no wait
    assert wait(lambda: ready(b))
    c.stop()
    assert a.commands[0][-1] == "bye" and a.connections == b.connections == 1
    got = [st for _, st, _ in c.q.queue]
    assert got == ["trying", "live", "switched", "trying", "live"]      # never "down"


def test_new_callsign_on_the_same_cluster_waits_between_logins(sims):
    sim = sims()
    c = client(sim, backoff=(1.0, 1.0))
    assert wait(lambda: ready(sim))
    t0 = time.monotonic()
    c.set_station("N0CALL-3", "127.0.0.1", sim.port)
    assert wait(lambda: ready(sim, 1))
    c.stop()
    assert sim.logins == ["N0CALL-2", "N0CALL-3"]
    assert time.monotonic() - t0 >= 0.7


def test_switching_ends_the_wait_after_a_failed_connection(sims):
    import socket
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        dead = s.getsockname()[1]
    sim = sims()
    c = ClusterClient(queue.Queue(), "N0CALL-2", ["W6YX"], host="127.0.0.1", port=dead, io_timeout=3)
    c.start()
    assert wait(lambda: any(st == "down" for _, st, _ in list(c.q.queue)))
    c.set_station("N0CALL-2", "localhost", sim.port)     # otherwise a 30 s wait
    assert wait(lambda: ready(sim))
    c.stop()


def test_stop_during_the_wait_between_logins(sims):
    sim = sims()
    c = client(sim)
    assert wait(lambda: ready(sim))
    c.set_station("N0CALL-3", "127.0.0.1", sim.port)
    assert wait(lambda: any(st == "switched" for _, st, _ in list(c.q.queue)))
    c.stop()
    c.join(2)
    assert not c.is_alive() and sim.logins == ["N0CALL-2"]


# ---------- settings ----------

def test_cluster_setting():
    assert settings.clean({"cluster": "K3LR"}) == {"cluster": "K3LR"}
    assert settings.clean({"cluster": "NOWHERE"}) == {} == settings.clean({"cluster": ["K3LR"]})
    assert settings.apply_to_config(Config(), {"cluster": "K3LR"}).cluster == "K3LR"


# ---------- windows ----------

class FakeClient:
    def __init__(self, ident=1):
        self.ident, self.calls, self.started = ident, [], 0

    def set_station(self, *a):
        self.calls.append(a)

    def start(self):
        self.started += 1
        self.ident = 1

    def stop(self):
        pass


@pytest.fixture
def make_app(tk_root, tmp_path):
    tops = []

    def make(cfg, **kw):
        top = tk.Toplevel(tk_root)
        tops.append(top)
        a = App(top, cfg, connect=False, settings_file=tmp_path / "settings.json", **kw)
        a.cluster_addr = kw.get("cluster_addr")
        a.cluster, a.pota = FakeClient(), FakeClient()
        top.update()
        return a

    yield make
    for t in tops:
        if t.winfo_exists():
            t.destroy()


def state(w):
    return str(w.cget("state"))


def test_first_start_asks_for_a_callsign_then_connects_and_saves(make_app):
    a = make_app(Config())
    a.cluster = FakeClient(ident=None)
    assert a.callsign_button.cget("text") == "Set callsign"
    a.start()
    assert a.cluster.started == 0 and a.pota.started == 1 and a.rbn_status == "down"
    end = time.monotonic() + 3
    while a.callsign_window is None and time.monotonic() < end:
        a.root.update()
    w = a.callsign_window
    for bad in ("", "hello", "W1AW\n!", SIM_LOGIN):
        w.call_var.set(bad)
        w.save()
        assert w.winfo_exists() and a.cluster.started == 0
    w.call_var.set(" n0abc-2 ")
    w.save()
    assert not w.winfo_exists() and a.cluster.started == 1
    assert a.cluster.calls == [("N0ABC-2", "dxc.ng7m.com", 7373)]
    assert a.callsign_button.cget("text") == "N0ABC-2"
    assert settings.load(a.settings_file)["login"] == "N0ABC-2"


def test_callsign_can_be_changed_and_an_unchanged_one_does_not_reconnect(make_app):
    a = make_app(Config(login="N0ABC-2"))
    a.open_callsign()
    assert a.callsign_window.call_var.get() == "N0ABC-2"
    a.callsign_window.save()
    assert a.cluster.calls == []
    a.open_callsign()
    a.callsign_window.call_var.set("N0ABC-3")
    a.callsign_window.save()
    assert [c[0] for c in a.cluster.calls] == ["N0ABC-3"] and a.cfg.login == "N0ABC-3"


def test_spots_from_the_old_station_are_dropped(make_app):
    a = make_app(Config(login="N0ABC-2"))
    old, new = (Spot(c, 14050.0 + i, "W6YX-#", a.now() - timedelta(seconds=5), "rbn")
                for i, c in enumerate(("K1OLD", "K1NEW")))
    for item in (("rbn", "spot", old), ("rbn", "switched", None), ("rbn", "spot", new)):
        a.q.put(item)
    a.drain()
    a.redraw()
    assert [d.call for d in a.drawn] == ["K1NEW"]


def test_cluster_choice_takes_effect_after_a_moment(make_app, monkeypatch):
    monkeypatch.setattr(spotters_window, "CLUSTER_DELAY_MS", 150)
    a = make_app(Config(login="N0ABC-2"))
    a.open_spotters()
    w = a.spotters_window
    lists = (a.cfg.local, a.cfg.regional_only)
    w.radios["W4MYA"].invoke()
    w.radios["K3LR"].invoke()                           # passing over W4MYA must not log in there
    assert a.cluster.calls == [] and "Switching to K3LR" in w.connection.cget("text")
    assert wait(lambda: a.root.update() or a.cluster.calls)
    assert a.cluster.calls == [("N0ABC-2", "dx.k3lr.com", 23)]
    assert "Connecting to K3LR" in w.connection.cget("text") and a.rbn_status == "trying"
    assert (a.cfg.local, a.cfg.regional_only) == lists
    assert settings.load(a.settings_file)["cluster"] == "K3LR"
    w.radios["NC7J"].invoke()
    w.radios["K3LR"].invoke()                           # back again: nothing to do
    w.radios["EA1DX"].invoke()
    w.hide()                                            # closing keeps the choice shown
    assert [c[1] for c in a.cluster.calls] == ["dx.k3lr.com", "ea1dx.lynxdxg.com"]


def test_nearer_group_is_marked_but_any_cluster_can_be_chosen(make_app):
    a = make_app(Config(login="N0ABC-2"))
    a.open_spotters()
    w = a.spotters_window
    marks = lambda: [r for r, lab in w.region_labels.items() if "nearer you" in lab.cget("text")]
    assert marks() == []
    a.cfg.grid = "IO91"
    w._show_fields()
    assert marks() == ["Europe"] and w.cluster_var.get() == "NC7J"
    a.cfg.grid = "CM87"
    w._show_fields()
    assert marks() == ["North America"]
    assert all(state(b) == "normal" for b in w.radios.values())


def test_connection_line_follows_the_status(make_app):
    a = make_app(Config(login="N0ABC-2"))
    a.open_spotters()
    for status, text in (("live", "Connected to NC7J"), ("down", "choose another"), ("trying", "Connecting to NC7J")):
        a.q.put(("rbn", status, None))
        a.drain()
        assert text in a.spotters_window.connection.cget("text")


def test_simulator_cannot_switch_to_a_live_cluster(make_app):
    a = make_app(Config(login=SIM_LOGIN, sim=True), cluster_addr=("127.0.0.1", 1))
    a.open_spotters()
    assert all(state(b) == "disabled" for b in a.spotters_window.radios.values())
    a.set_station(login="N0ABC")
    assert a.cluster.calls == [("N0ABC", "127.0.0.1", 1)]


@pytest.mark.parametrize("width", [375, MIN_SIZE[0]])
def test_callsign_button_fits(make_app, width):
    a = make_app(Config(login="N0ABC-12"))
    a.root.geometry(f"{width}x700")
    a.root.update()
    b, m, s = a.callsign_button, a.mhz_label, a.spotters_button
    assert b.winfo_x() >= m.winfo_x() + m.winfo_width() and b.winfo_x() + b.winfo_width() <= width
    assert b.winfo_y() + b.winfo_height() <= s.winfo_y()


# ---------- why a connection was lost ----------

def refuse(after_login: bytes, reset=False):
    """A one-shot cluster that answers the login with `after_login` and closes."""
    import socket
    import struct
    import threading
    srv = socket.create_server(("127.0.0.1", 0))

    def serve():
        conn, _ = srv.accept()
        conn.sendall(b"login: ")
        conn.recv(100)
        conn.sendall(after_login)
        time.sleep(0.2)
        if reset:
            conn.setsockopt(socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("hh", 1, 0))
        conn.close()
        srv.close()

    threading.Thread(target=serve, daemon=True).start()
    return srv.getsockname()[1]


def down_reason(**kw):
    c = ClusterClient(queue.Queue(), "N0CALL-2", ["W6YX"], host="127.0.0.1", **kw)
    c.start()
    assert wait(lambda: any(st == "down" for _, st, _ in list(c.q.queue)))
    c.stop()
    return next(p for _, st, p in list(c.q.queue) if st == "down")


@pytest.mark.parametrize("reset", [False, True])
@pytest.mark.parametrize("end", [b"", b"\r\n"])
def test_refused_login_names_the_callsign_and_quotes_the_cluster(end, reset):
    text = down_reason(port=refuse(b"Hello\r\nAlready \x07 connected" + end, reset))
    assert "right after the login" in text and "Is N0CALL-2 in use" in text
    assert text.endswith("Its last line: “Already connected”")


def test_silent_close_quotes_nothing_and_long_text_is_cut():
    assert "last line" not in down_reason(port=refuse(b""))
    assert down_reason(port=refuse(b"word " * 100)).endswith("…”")


def test_unreachable_cluster_reason():
    import socket
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        dead = s.getsockname()[1]
    text = down_reason(port=dead, io_timeout=3)
    assert "refused" in text or "did not answer" in text


def test_window_keeps_the_reason_until_connected_without_moving(make_app):
    a = make_app(Config(login="N0ABC-2"))
    a.open_spotters()
    w = a.spotters_window
    a.root.update()
    y = w.table.winfo_rooty()
    why = "It closed the connection right after the login. Is N0ABC-2 in use in another program? Its last line: “" + "x " * 45 + "”"
    for status, payload, shown in (("down", why, why), ("trying", None, why), ("live", None, "")):
        a.q.put(("rbn", status, payload))
        a.drain()
        a.root.update()
        assert w.reason.cget("text") == shown and w.table.winfo_rooty() == y
        assert w.reason.winfo_reqheight() == w.reason.winfo_height()
    a.q.put(("rbn", "down", why))
    a.drain()
    a.set_station(cluster="K3LR")           # NC7J's reason says nothing about K3LR
    assert w.reason.cget("text") == ""
