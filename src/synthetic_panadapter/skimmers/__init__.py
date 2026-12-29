"""Choose active RBN skimmers near a grid square.

skimmer_finder.py and skimmer_grid_overrides.csv are unchanged copies from
https://github.com/jcarter-labs/spot_filt at commit SOURCE_COMMIT. Change ranking rules there
first, copy both files again, and update SOURCE_COMMIT and the checksums in
tests/test_skimmers.py. This module adapts them to the app: it always passes the app's own data
folder, rewords messages that name command-line options, and returns lists the app can save.
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from ..config import valid_call
from . import skimmer_finder as finder
from .skimmer_finder import FinderError

SOURCE_COMMIT = "d48b430"
VALID_BANDS = (160, 80, 60, 40, 30, 20, 17, 15, 12, 10, 6)
DAMAGED = "the saved skimmer data is damaged; press Update data"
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
    """Finder messages name spot_filt's options; the window has a button instead."""
    return re.sub(r"run (?:spot_filt with )?--update", "press Update data", text)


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


def choose(grid: str, bands: list[int], data: Path) -> Choice:
    """Search once at the Regional distance; Local is the part within the Local distance.
    Raises FinderError, with a message for the user, if there is nothing to use."""
    try:
        found, nearest, info = finder.find(grid, "regional", bands, data)
    except FinderError as e:
        raise FinderError(reword(str(e))) from e
    except _BAD_DATA as e:
        raise FinderError(DAMAGED) from e
    rows = [g for g in found if valid_call(g["call"])]
    if not rows:
        near = f"; the nearest is {nearest['call']} at {nearest['km']:,.0f} km" if nearest else ""
        raise FinderError(f"no active skimmers within {info['reach']} of {grid} on those bands{near}")
    notes = []
    if info["age"] > finder.STALE_DAYS:
        notes.append(f"Skimmer data is {info['age']} days old; press Update data.")
    if len(rows) < len(found):
        # One callsign the app rejects would discard the whole saved list at the next start.
        bad = ", ".join(g["call"] for g in found if not valid_call(g["call"]))
        notes.append(f"Left out, not a usable callsign: {bad}.")
    regional = [g["call"] for g in rows]
    local = [g["call"] for g in rows if g["km"] <= finder.LIMIT_KM["local"]]
    if not local:
        notes.append(f"No skimmers within {finder.reach('local')}; Local will use the Regional list.")
        local = list(regional)
    return Choice(grid, bands, rows, local, regional, notes)


def status(data: Path) -> str:
    try:
        return reword(finder.data_status(data))
    except (OSError, *_BAD_DATA):
        return "damaged; press Update data"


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


def update(data: Path, log: Callable[[str], None], **kw) -> None:
    """Download missing days (up to about a minute). Damaged files are removed first: the
    finder reads every saved file and would otherwise fail on them each time."""
    for path in [*data.glob("day_????????.json"), data / "nodes.json"]:
        if path.exists() and _damaged(path):
            path.unlink()
            log(f"{path.name}: damaged, downloading again")
    try:
        finder.update(data, log=lambda m: log(reword(m)), **kw)
    except FinderError as e:
        raise FinderError(reword(str(e))) from e
