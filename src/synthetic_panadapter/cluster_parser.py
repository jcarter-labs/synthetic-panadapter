"""AR-Cluster v6 telnet lines → Spots, plus the settings sent on every connect.

Spot line format, as recorded from NC7J (tests/fixtures/nc7j_session_*.txt):
  DX de K1RA-4-#:  21034.2  N6CHU        CW 31 dB 24 WPM CQ             1938Z
  DX de KM3T-3-2-#: 7033.6  N3RD         CW 36 dB 25 WPM CQ             1939Z
Dupes are NOT marked in the line text: NC7J flags them internally (SkimDupe) and only
a filter containing "NOT SkimDupe" removes them. Our filter never does, so every
report arrives and dedup is done locally (synthetic_panadapter.filtering).
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone

from .spots import Spot

_DX = re.compile(r"^DX de (?P<spotter>[^\s:]+):\s*(?P<khz>\d+(?:\.\d+)?)\s+(?P<call>\S+)\s*(?P<comment>.*?)\s*(?P<hhmm>\d{4})Z\s*$")
_MODE = re.compile(r"^(?P<mode>[A-Z0-9]+)\s+(?P<db>-?\d+) dB\s+(?P<wpm>\d+) (?:WPM|BPS)\s*(?P<kind>.*)$")


def spot_time(hhmm: str, now: datetime) -> datetime:
    """HHMM (UTC) from a spot line → aware datetime on the closest day to `now`."""
    t = now.astimezone(timezone.utc).replace(hour=int(hhmm[:2]), minute=int(hhmm[2:]), second=0, microsecond=0)
    if t - now > timedelta(hours=12):
        t -= timedelta(days=1)
    elif now - t > timedelta(hours=12):
        t += timedelta(days=1)
    return t


def parse_line(line: str, now: datetime | None = None) -> Spot | None:
    """Parse one cluster line; None for anything that is not a DX spot."""
    m = _DX.match(line.strip())
    if not m:
        return None
    now = now or datetime.now(timezone.utc)
    comment = m["comment"].strip()
    mode, extra = "", {}
    mm = _MODE.match(comment)
    if mm:
        mode = mm["mode"]
        extra = {"db": int(mm["db"]), "wpm": int(mm["wpm"]), "kind": mm["kind"].strip()}
    return Spot(
        call=m["call"].upper(),
        khz=float(m["khz"]),
        spotter=m["spotter"].upper(),
        time=spot_time(m["hhmm"], now),
        source="rbn",
        mode=mode,
        comment=comment,
        extra=extra,
    )


def is_prompt(line: str) -> bool:
    """Node prompt, e.g. 'N6YU-6 de NC7J 07-Dec 1938Z arc6>'."""
    return line.rstrip().endswith("arc6>")


CONTINENT = "NA"


def spotter_filter_command(spotters: list[str], continent: str | None = CONTINENT) -> str:
    """Filter sent on every connect: reports from our spotters (skimmer '-#' or plain), plus
    every spotter on `continent` so "Continental (NA)" needs no reconnect.
    Deliberately has no 'NOT SkimDupe' term, so the node's dupes still reach us.
    NC7J's stored default for this login hides all skimmer spots, so this must always be sent."""
    terms = []
    for c in spotters:
        terms += [f"Spotter={c.upper()}-#", f"Spotter={c.upper()}"]
    if continent:
        terms.append(f"SpotterCont={continent}")
    return "set dx filter " + " OR ".join(terms)


def connect_commands(spotters: list[str]) -> list[str]:
    """Every server setting, sent after each login; nothing relies on earlier sessions."""
    return [
        "set dx mode filter",
        "set dx output on",
        "set dx extension",          # no comment extensions: keeps the line format fixed
        spotter_filter_command(spotters),
    ]
