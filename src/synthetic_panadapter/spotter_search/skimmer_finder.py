"""Find active RBN skimmers near a grid square. Stdlib only, no AI.

Only update() (RBN) and qrz_grids() (QRZ) go online. find() uses saved data only.
"""
import csv
import datetime as dt
import io
import json
import math
import re
import time
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE.parent / "data"
OVERRIDES = HERE / "skimmer_grid_overrides.csv"

NODES_URL = "https://reversebeacon.net/cont_includes/status.php?t=skt"
QRZ_URL = "https://xmldata.qrz.com/xml/current/"
DAY_URL = "https://data.reversebeacon.net/rbn_history/{}.zip"

KM_PER_MILE = 1.609344
LIMIT_KM = {"local": 100, "regional": 1000}
RINGS_KM = (LIMIT_KM["local"], 500, LIMIT_KM["regional"])     # filled in this order
MAX_SPOTTERS = 13        # longest spotter list vetted on NC7J
WINDOW_DAYS = 7
MIN_UPTIME = 0.25        # drop only persistently intermittent nodes
PEER_KM = 500            # neighbors that show a band was open; not a selection limit
MIN_PEERS = 5            # sparse areas: use the nearest five instead
STALE_DAYS = 5
NODE_REFRESH_S = 20 * 3600
UPDATE_BUDGET_S = 55     # whole update, network and parsing
MAX_ZIP = 150_000_000
MAX_CSV = 2_000_000_000


class FinderError(Exception):
    """A problem to show the user as one line."""


# ---------- geography ----------

def latlon(grid):
    """Centre of a 4- or 6-character Maidenhead locator."""
    g = grid.strip().upper()
    if not re.fullmatch(r"[A-R]{2}\d\d([A-X]{2})?", g):
        raise ValueError(f"'{grid}' is not a valid grid square (use e.g. IO91 or IO91wm)")
    lon = (ord(g[0]) - 65) * 20 - 180 + int(g[2]) * 2
    lat = (ord(g[1]) - 65) * 10 - 90 + int(g[3])
    if len(g) == 4:
        return lat + 0.5, lon + 1.0
    return lat + (ord(g[5]) - 64.5) / 24, lon + (ord(g[4]) - 64.5) / 12


def km(a, b):
    p, l, q, m = map(math.radians, (*latlon(a), *latlon(b)))
    h = math.sin((q - p) / 2) ** 2 + math.cos(p) * math.cos(q) * math.sin((m - l) / 2) ** 2
    return 12742 * math.asin(math.sqrt(h))


def base_call(call):
    return re.sub(r"-\d+$", "", call)


def peers_of(call, grids, active):
    """Active nodes at other sites within PEER_KM, or the nearest few if sparse."""
    others = sorted((km(grids[call], grids[c]), c) for c in active
                    if c in grids and base_call(c) != base_call(call))
    others = [(d, c) for d, c in others if d > 0]
    near = [c for d, c in others if d <= PEER_KM]
    return near if len(near) >= MIN_PEERS else [c for _, c in others[:MIN_PEERS]]


# ---------- parsing ----------

NODE_RE = re.compile(
    r"(\S+)\s+(?:\d\S*m\s+)?([A-Ra-r]{2}\d\d(?:[A-Xa-x]{2})?)\s+\S+\s+"
    r"(?:NA|SA|EU|AF|AS|OC|AN)\s+\d+\s+\d+\s+(\d{10})\b.*?\b(\d{10})\b", re.S)


def parse_nodes(html):
    """Node feed -> {call: {grid, first_seen_days}}."""
    text = re.sub(r"<[^>]+>", " ", html)
    nodes = {m[1].upper(): {"grid": m[2].upper(), "first_seen_days": int(m[3]) // 86400}
             for m in NODE_RE.finditer(text)}
    if not nodes:
        raise FinderError("RBN node list was empty or has changed format")
    return nodes


def summarise(path):
    """Stream one daily archive into each spotter's hours and spot count by band, CW only."""
    out = {}
    with zipfile.ZipFile(path) as z:
        members = [m for m in z.infolist() if not m.is_dir()]
        if len(members) != 1 or members[0].file_size > MAX_CSV:
            raise FinderError(f"{Path(path).name}: unexpected archive contents")
        with z.open(members[0]) as raw:
            rows = csv.reader(io.TextIOWrapper(raw, "utf-8", errors="replace", newline=""))
            header = [h.strip().lower() for h in next(rows, [])]
            try:
                ic, ib, idt, im = (header.index(c) for c in ("callsign", "band", "date", "tx_mode"))
            except ValueError:
                raise FinderError(f"{Path(path).name}: columns have changed: {header}") from None
            width = len(header)
            for r in rows:
                if len(r) != width or r[im] != "CW":
                    continue            # "(n rows)" line, damaged row, or mode the filter blocks
                hh = r[idt][11:13]
                if not hh.isdigit() or int(hh) > 23:
                    continue
                rec = out.setdefault(r[ic].upper(), {"hours": {}, "spots": {}})
                band = r[ib]
                rec["hours"][band] = rec["hours"].get(band, 0) | 1 << int(hh)
                rec["spots"][band] = rec["spots"].get(band, 0) + 1
    if not out:
        raise FinderError(f"{Path(path).name}: no usable spots")
    return out


# ---------- saved data ----------

def _write_json(path, obj):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(obj), encoding="utf-8")
    tmp.replace(path)


def _read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def _current(day):
    """False for files saved before spots were counted by band."""
    return all(isinstance(r["spots"], dict) for r in day.values())


def _fetched_date(saved):
    """UTC date the node list was fetched; first_seen_days counts back from here."""
    return dt.datetime.fromtimestamp(saved.get("fetched", 0), dt.timezone.utc).date()


def load_grids(data=DATA, overrides=OVERRIDES):
    """Return ({call: grid}, {call: date first seen}); overrides, then RBN, then QRZ."""
    path = data / "nodes.json"
    saved = _read_json(path) if path.exists() else {"nodes": {}}
    nodes, fetched = saved["nodes"], _fetched_date(saved)
    qrz = data / "qrz_grids.json"
    grids = {c: g for c, g in _read_json(qrz).items() if g} if qrz.exists() else {}
    grids.update((c, n["grid"]) for c, n in nodes.items())
    if overrides.exists():
        with open(overrides, encoding="utf-8", newline="") as f:
            for r in csv.DictReader(f):
                latlon(r["grid"])
                grids[r["callsign"].upper()] = r["grid"].upper()
    return grids, {c: fetched - dt.timedelta(days=n["first_seen_days"]) for c, n in nodes.items()}


def grids_from_qrz(data=DATA, overrides=OVERRIDES):
    """Calls whose grid is the operator's QRZ address, not a declared receiver site."""
    path = data / "qrz_grids.json"
    if not path.exists():
        return set()
    nodes = _read_json(data / "nodes.json")["nodes"]
    manual = set()
    if overrides.exists():
        with open(overrides, encoding="utf-8", newline="") as f:
            manual = {r["callsign"].upper() for r in csv.DictReader(f)}
    return {c for c, g in _read_json(path).items() if g and c not in nodes and c not in manual}


def load_days(data=DATA, newest=None):
    """Summaries inside the window ending at the newest saved day."""
    files = sorted(data.glob("day_????????.json"))
    if not files:
        return {}
    last = dt.datetime.strptime(files[-1].stem[4:], "%Y%m%d").date()
    first = last - dt.timedelta(days=WINDOW_DAYS - 1)
    days = {f.stem[4:]: _read_json(f) for f in files if f.stem[4:] >= f"{first:%Y%m%d}"}
    return {d: v for d, v in days.items() if _current(v)}


def data_age(data=DATA, today=None):
    """Days since the newest saved day, or None if there is no data. Yesterday is as new as it gets."""
    files = sorted(data.glob("day_????????.json"))
    if not files or not (data / "nodes.json").exists():
        return None
    newest = dt.datetime.strptime(files[-1].stem[4:], "%Y%m%d").date()
    return ((today or dt.datetime.now(dt.timezone.utc).date()) - newest).days


def data_status(data=DATA):
    """One line on the saved data, for --status."""
    age = data_age(data)
    if age is None:
        return "none; run --update"
    days = sorted(f.stem[4:] for f in data.glob("day_????????.json"))
    qrz = data / "qrz_grids.json"
    n = sum(map(bool, _read_json(qrz).values())) if qrz.exists() else 0
    return (f"{len(days)} day(s), {days[0]} to {days[-1]}, {'older than' if age > STALE_DAYS else 'within'} "
            f"{STALE_DAYS} days; {len(_read_json(data / 'nodes.json')['nodes'])} skimmers known; {n} grids from QRZ")


# ---------- online update ----------

def _open(url, timeout):
    from urllib.request import Request, urlopen
    return urlopen(Request(url, headers={"User-Agent": "spot-filter/1.0"}), timeout=timeout)


def _download(url, dest, stop_at, opener, clock):
    size = 0
    with opener(url, 15) as r, open(dest, "wb") as f:
        while chunk := r.read(65536):
            size += len(chunk)
            if size > MAX_ZIP:
                raise FinderError("daily file is larger than expected")
            if clock() > stop_at:
                raise TimeoutError("time limit reached")
            f.write(chunk)
    if not zipfile.is_zipfile(dest):
        raise FinderError("RBN did not return a zip file")
    return size


def update(data=DATA, now=None, opener=_open, clock=time.monotonic, log=print):
    """Refresh node list (at most daily) and fetch missing days. Safe to re-run."""
    now = now or dt.datetime.now(dt.timezone.utc)
    stop_at = clock() + UPDATE_BUDGET_S
    data.mkdir(parents=True, exist_ok=True)
    path = data / "nodes.json"
    saved = _read_json(path) if path.exists() else {"fetched": 0, "nodes": {}}
    if now.timestamp() - saved.get("fetched", 0) >= NODE_REFRESH_S:
        try:
            with opener(NODES_URL, 15) as r:
                fresh = parse_nodes(r.read(5_000_000).decode("utf-8", "replace"))
            # Nodes missing from the fresh feed keep their join date: age them to this fetch.
            aged = (now.astimezone(dt.timezone.utc).date() - _fetched_date(saved)).days
            old = {c: {**n, "first_seen_days": n["first_seen_days"] + aged}
                   for c, n in saved["nodes"].items()}
            saved = {"fetched": now.timestamp(), "nodes": {**old, **fresh}}
            _write_json(path, saved)
            log(f"Node list: {len(fresh)} current, {len(saved['nodes'])} known")
        except (OSError, FinderError) as e:
            if not saved["nodes"]:
                raise FinderError(f"could not get the RBN node list: {e}") from e
            log(f"Node list not refreshed ({e}); using the saved copy")

    for f in data.glob("day_????????.json"):
        if not _current(_read_json(f)):
            f.unlink()                  # older format: fetch again
    wanted = [f"{now.date() - dt.timedelta(days=n):%Y%m%d}" for n in range(1, WINDOW_DAYS + 1)]
    todo = [d for d in wanted if not (data / f"day_{d}.json").exists()]
    if not todo:
        log("Daily files: already up to date")
    zip_path = data / "download.part"
    for n, day in enumerate(todo):
        if clock() > stop_at - 10:
            log(f"Time limit: {len(todo) - n} day(s) left; run --update again")
            break
        try:
            size = _download(DAY_URL.format(day), zip_path, stop_at, opener, clock)
            summary = summarise(zip_path)
            _write_json(data / f"day_{day}.json", summary)
            log(f"{day}: {size / 1e6:.1f} MB, {len(summary)} skimmers")
        except (OSError, FinderError, zipfile.BadZipFile) as e:
            log(f"{day}: skipped ({e})")
        finally:
            zip_path.unlink(missing_ok=True)
    for f in data.glob("day_????????.json"):
        if f.stem[4:] < wanted[-1] and len(list(data.glob("day_*.json"))) > WINDOW_DAYS:
            f.unlink()


def qrz_grids(username, password, data=DATA, overrides=OVERRIDES, opener=None, log=print):
    """Look up the operator's QRZ grid for each skimmer that has none. Saves grids only."""
    from urllib.parse import urlencode
    from urllib.request import Request, urlopen
    import xml.etree.ElementTree as ET
    opener = opener or urlopen

    def ask(**fields):
        # POST keeps the password out of the URL.
        req = Request(QRZ_URL, urlencode(fields).encode(), {"User-Agent": "spot-filter/1.0"})
        try:
            with opener(req, timeout=10) as r:
                root = ET.fromstring(r.read(1_000_000))
        except (OSError, ET.ParseError) as e:
            raise FinderError(f"QRZ lookup failed: {type(e).__name__}") from None
        return lambda tag: next((x.text or "" for x in root.iter()
                                 if x.tag.rsplit("}", 1)[-1] == tag), "")

    days = load_days(data)
    if not days:
        raise FinderError("no skimmer data yet; run spot_filt with --update")
    path = data / "qrz_grids.json"
    saved = _read_json(path) if path.exists() else {}
    known, _ = load_grids(data, overrides)
    # A portable call (DF4UE/EA8) is not at its operator's home, so leave it out.
    todo = sorted(c for c in {c for d in days.values() for c in d} - set(known) - set(saved)
                  if re.fullmatch(r"[A-Z0-9]*\d[A-Z0-9]*[A-Z](-\d+)?", c))
    if not todo:
        log("No skimmers need a QRZ grid")
        return
    login = ask(username=username, password=password, agent="spot-filter/1.0")
    key = login("Key")
    if not key:
        raise FinderError(f"QRZ login failed: {login('Error') or 'no session key'}")
    stop_at = time.monotonic() + UPDATE_BUDGET_S - 10
    try:
        for call in todo:
            if time.monotonic() > stop_at:
                log("Time limit reached; run --qrz-grid-lookup again")
                break
            reply = ask(s=key, callsign=base_call(call))
            error, grid = reply("Error"), reply("grid").upper()
            if error and not error.lower().startswith("not found"):
                raise FinderError(f"QRZ stopped the lookup: {error}")
            try:
                latlon(grid)
            except ValueError:
                grid = ""
            saved[call] = grid          # blank = looked up, none listed
            log(f"{call}: {grid or 'no grid on QRZ'}")
    finally:
        _write_json(path, saved)


# ---------- selection ----------

def reach(tier):
    """A tier's distance limit as shown to the user, e.g. '1,000 km (621 mi)'."""
    return f"{LIMIT_KM[tier]:,} km ({LIMIT_KM[tier] / KM_PER_MILE:.0f} mi)"


def rings():
    """The fill order as shown to the user, e.g. '100, 500, then 1,000 km'"""
    *first, last = (f"{r:,}" for r in RINGS_KM)
    return f"{', '.join(first)}, then {last} km"


def rank(g):
    """Nearest ring first; within each ring uptime (whole percent), spots per day, distance."""
    up = -1 if g["uptime"] is None else round(g["uptime"] * 100)
    return sum(g["km"] > r for r in RINGS_KM), -up, -g["spots"], g["km"]



def _union(masks):
    m = 0
    for x in masks:
        m |= x
    return m


def uptime(call, days, grids):
    """(hours up, hours expected). Expected = 2+ peers spotting on this node's bands."""
    covered = {b for d in days.values() for b in d.get(call, {}).get("hours", {})}
    active = {c for d in days.values() for c in d}
    peers = peers_of(call, grids, active)
    up = expected = 0
    for day in sorted(days):
        rec = days[day]
        mine = _union(rec.get(call, {}).get("hours", {}).values())
        seen = [_union(m for b, m in rec[p]["hours"].items() if b in covered)
                for p in peers if p in rec]
        for h in range(24):
            if sum(m >> h & 1 for m in seen) >= 2:
                expected += 1
                up += mine >> h & 1
    return up, expected


def find(grid, tier, bands, data=DATA, overrides=OVERRIDES, today=None):
    """Return (chosen, nearest, info). Raises FinderError if there is no data."""
    latlon(grid)
    days = load_days(data)
    if not days or not (data / "nodes.json").exists():
        raise FinderError("no skimmer data yet; run spot_filt with --update")
    grids, first_seen = load_grids(data, overrides)
    from_qrz = grids_from_qrz(data, overrides)
    latest = max(days)
    want = {f"{b}m" for b in bands}
    today = today or dt.datetime.now(dt.timezone.utc).date()
    latest_date = dt.datetime.strptime(latest, "%Y%m%d").date()

    located = sorted((km(grid, grids[c]), c) for c in days[latest] if c in grids)
    good = []
    for dist, call in located:
        if good and dist > LIMIT_KM["regional"]:
            break
        if not any(want & set(d.get(call, {}).get("hours", {})) for d in days.values()):
            continue
        # A node that joined RBN mid-window is scored from its first appearance.
        scope = days
        if call in first_seen and f"{first_seen[call]:%Y%m%d}" > min(days):
            begin = min(d for d in days if call in days[d])
            scope = {d: v for d, v in days.items() if d >= begin}
        up, expected = uptime(call, scope, grids)
        ratio = up / expected if expected else None
        if ratio is not None and ratio < MIN_UPTIME:
            continue
        spots = sum(n for d in scope.values()
                    for band, n in d.get(call, {}).get("spots", {}).items() if band in want)
        good.append({"call": call, "km": dist, "uptime": ratio, "spots": spots / len(scope),
                     "new": scope is not days, "qrz": call in from_qrz})
    chosen = sorted((g for g in good if g["km"] <= LIMIT_KM[tier]), key=rank)[:MAX_SPOTTERS]
    info = {"latest": latest, "days": len(days), "age": (today - latest_date).days,
            "grid": grid, "reach": reach(tier)}
    return chosen, good[0] if good else None, info


def table(chosen, info):
    """Human-readable list, best first."""
    lines = [f"Skimmers within {info['reach']} of {info['grid']}, {info['days']} day(s) to {info['latest']}, "
             f"filled from within {rings()}; each by uptime, spots, distance",
             f"{'Call':<10}{'Uptime':>7}{'Spots/day':>11}{'km':>6}{'mi':>6}  Range"]
    for g in chosen:
        up = "-" if g["uptime"] is None else f"{g['uptime']:.0%}"
        tier = "local" if g["km"] <= LIMIT_KM["local"] else "regional"
        lines.append(f"{g['call']:<10}{up:>7}{g['spots']:>11,.0f}{g['km']:>6.0f}{g['km'] / KM_PER_MILE:>6.0f}  {tier}"
                     + ("  new" if g["new"] else "") + ("  QRZ grid" if g["qrz"] else ""))
    return "\n".join(lines)
