"""Choose active RBN spotters near a grid square.

spot_filt and RBN call these stations skimmers; the app calls them spotters everywhere.

skimmer_finder.py and skimmer_grid_overrides.csv are unchanged copies from
https://github.com/jcarter-labs/spot_filt at commit SOURCE_COMMIT. Change ranking rules there
first, copy both files again, and update SOURCE_COMMIT and the checksums in
tests/test_spotters.py. This module adapts them to the app: it always passes the app's own data
folder, rewords messages that name command-line options, and returns lists the app can save.
"""
from __future__ import annotations

import datetime as dt
import json
import math
import re
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from ..config import valid_call
from . import skimmer_finder as finder
from .skimmer_finder import FinderError

SOURCE_COMMIT = "d48b430"
VALID_BANDS = (160, 80, 60, 40, 30, 20, 17, 15, 12, 10, 6)
DAMAGED = "the saved spotter data is damaged; press Update"
REMIND_DAYS = 10             # days after a download before the app asks for an update
LOCAL_KM = finder.LIMIT_KM["local"]
MAX_SPOTTERS = finder.MAX_SPOTTERS
finder.MAX_SPOTTERS = 10_000     # choose() cuts the list, after the user's own changes
_BAD_DATA = (ValueError, KeyError, TypeError, AttributeError)   # JSON that is not what we wrote


@dataclass
class Choice:
    """One search result. `local` and `regional` are never empty, so settings keep both."""
    grid: str
    bands: list[int]
    rows: list[dict]             # finder rows, best first: call, km, uptime, spots, new, qrz
    local: list[str]
    regional: list[str]
    notes: list[str] = field(default_factory=list)


def reword(text: str) -> str:
    """Finder messages name spot_filt's options and say skimmer; the window has a button."""
    text = re.sub(r"run (?:spot_filt with )?--update", "press Update", text)
    return text.replace("skimmer", "spotter").replace("Skimmer", "Spotter")


def check_grid(text: str) -> str:
    finder.latlon(text)
    g = text.strip()
    return g[:4].upper() + g[4:].lower()


def check_bands(text: str) -> list[int]:
    out = []
    for b in (b.strip() for b in text.split(",")):
        if not b.isdecimal() or int(b) not in VALID_BANDS:
            raise ValueError(f"'{b}' is not a valid band; use e.g. 40,20,15")
        out.append(int(b))
    return list(dict.fromkeys(out))


def _scored(call: str, km: float | None, days: dict, grids: dict, first_seen: dict, bands: list[int]) -> dict:
    """The finder's figures for one spotter, however far away it is; None where unknown."""
    row = {"call": call, "km": km, "uptime": None, "spots": None, "new": False, "qrz": False}
    seen = [d for d in days if call in days[d]]
    if km is None or not seen:
        return row
    # As in finder.find: one that joined mid-window is scored from its first appearance.
    new = call in first_seen and f"{first_seen[call]:%Y%m%d}" > min(days)
    scope = {d: v for d, v in days.items() if not new or d >= min(seen)}
    up, expected = finder.uptime(call, scope, grids)
    want = {f"{b}m" for b in bands}
    spots = sum(n for d in scope.values() for b, n in d.get(call, {}).get("spots", {}).items() if b in want)
    return {**row, "uptime": up / expected if expected else None, "spots": spots / len(scope), "new": new}


def describe(calls: list[str], grid: str, bands: list[int], data: Path) -> list[dict]:
    """Rows for spotters already in use. Never raises: without a grid square or usable data
    the figures are None, and the callsigns can still be shown."""
    try:
        days, (grids, first_seen) = finder.load_days(data), finder.load_grids(data)
        return [_scored(c, finder.km(grid, grids[c]) if grid and c in grids else None,
                        days, grids, first_seen, bands) for c in calls]
    except (OSError, FinderError, *_BAD_DATA):
        return [_scored(c, None, {}, {}, {}, bands) for c in calls]


def _rank(row: dict) -> tuple:
    known = row["km"] is not None and row["spots"] is not None
    return (0, *finder.rank(row)) if known else (1, row["call"])


def choose(grid: str, bands: list[int], data: Path, removed=(), added=()) -> Choice:
    """Search once at the Regional distance; Local is the part within the Local distance.
    `removed` are never chosen; `added` always are, and count toward MAX_SPOTTERS.
    Raises FinderError, with a message for the user, if there is nothing to use."""
    try:
        found, nearest, info = finder.find(grid, "regional", bands, data)
    except FinderError as e:
        raise FinderError(reword(str(e))) from e
    except FileNotFoundError as e:      # an update replaced a file during the search
        raise FinderError("the spotter data is being updated; try again") from e
    except _BAD_DATA as e:
        raise FinderError(DAMAGED) from e
    usable = [g for g in found if valid_call(g["call"])]
    rows = [g for g in usable if g["call"] not in removed and g["call"] not in added]
    if not rows and not any(g["call"] in added for g in usable):
        near = f"; the nearest is {nearest['call']} at {nearest['km']:,.0f} km" if nearest else ""
        raise FinderError(f"no active spotters within {info['reach']} of {grid} on those bands{near}")
    notes = []
    if len(usable) < len(found):
        # One callsign the app rejects would discard the whole saved list at the next start.
        bad = ", ".join(g["call"] for g in found if not valid_call(g["call"]))
        notes.append(f"Left out, not a usable callsign: {bad}.")
    rows = sorted(describe(list(added), grid, bands, data) + rows[:MAX_SPOTTERS - len(added)], key=_rank)
    regional = [g["call"] for g in rows]
    local = [g["call"] for g in rows if g["km"] is not None and g["km"] <= LOCAL_KM]
    return Choice(grid, bands, rows, local or list(regional), regional, notes)


# ---------- saved data and updates ----------

@dataclass(frozen=True)
class Freshness:
    last: dt.date | None         # local date of the last download; None: no usable data
    left: int                    # days until the app asks for an update; 0 or less: due
    missing: int                 # finished UTC days not saved yet

    @property
    def due(self) -> bool:
        return self.last is not None and self.left <= 0


def missing_days(data: Path) -> int:
    today = dt.datetime.now(dt.timezone.utc).date()
    return sum(not (data / f"day_{today - dt.timedelta(days=n):%Y%m%d}.json").exists()
               for n in range(1, finder.WINDOW_DAYS + 1))


def freshness(data: Path) -> Freshness:
    try:
        times = [f.stat().st_mtime for f in data.glob("day_????????.json")]
    except OSError:
        times = []
    if not times or not (data / "nodes.json").exists():
        return Freshness(None, 0, finder.WINDOW_DAYS)
    last = dt.datetime.fromtimestamp(max(times)).date()
    return Freshness(last, REMIND_DAYS - (dt.date.today() - last).days, missing_days(data))


def _damaged(path: Path) -> bool:
    try:
        saved = json.loads(path.read_text(encoding="utf-8"))
        if path.name == "nodes.json":
            for n in saved["nodes"].values():
                finder.latlon(n["grid"])
                n["first_seen_days"] + 0
            saved["fetched"] + 0
        else:
            finder._current(saved)
            for r in saved.values():
                r["hours"].items()
        return False
    except _BAD_DATA:
        return True


def _drop_damaged(data: Path) -> None:
    """The finder reads every saved file and would otherwise fail on a damaged one each time."""
    for path in [*data.glob("day_????????.json"), data / "nodes.json"]:
        if path.exists() and _damaged(path):
            path.unlink()


@dataclass(frozen=True)
class Updated:
    got: int                     # days downloaded
    failed: int                  # days still missing, not counting one RBN has not published
    unpublished: bool = False
    cancelled: bool = False


def update(data: Path, progress: Callable[[int, int], None], cancel: threading.Event, **kw) -> Updated:
    """Download missing days (up to about a minute). Finished days are kept if it is cancelled
    or fails partway. `progress` gets (days tried, days to try)."""
    _drop_damaged(data)
    total, tried, unpublished = missing_days(data), 0, False
    progress(0, total)

    def log(message: str) -> None:
        nonlocal tried, unpublished
        if re.match(r"\d{8}: ", message):
            tried += 1
            progress(tried, total)
            # The newest day has ended (UTC) but its file appears only some time later.
            unpublished |= tried == 1 and "HTTP Error 404" in message

    try:
        # The finder stops when its clock passes the time limit, so cancelling moves the clock.
        finder.update(data, log=log, clock=lambda: math.inf if cancel.is_set() else time.monotonic(), **kw)
    except FinderError as e:
        if not cancel.is_set():
            raise FinderError(reword(str(e))) from e
    left = missing_days(data)
    return Updated(total - left, left - unpublished, unpublished, cancel.is_set())
