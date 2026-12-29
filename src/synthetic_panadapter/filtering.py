"""Local dedup of RBN reports (CLAUDE.md order; overrides idea.md's cluster dedup).

1. Drop reports whose spotter is not in the selected set. Cluster dupe marking is ignored
   (NC7J does not mark dupes in the line text anyway).
2. Merge reports of the same callsign within ±300 Hz into one spot, however many
   selected spotters heard it.
Outsiders are dropped before merging, so a spotter outside the set can never block
a later Local or Regional report. All reports are kept (until expiry), so changing
Local ↔ Regional re-filters instantly without reconnecting.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from .spots import Spot

MERGE_KHZ = 0.300
_EPS = 1e-6


@dataclass
class MergedSpot:
    call: str
    khz: float               # frequency of the newest report
    time: datetime           # newest report time (drives fading)
    spotters: tuple[str, ...]  # base calls, first-heard order
    reports: int
    source: str = "rbn"


class SpotStore:
    def __init__(self, keep: timedelta = timedelta(minutes=15)):
        self.keep = keep
        self._reports: list[Spot] = []

    def add(self, spot: Spot) -> None:
        self._reports.append(spot)

    def prune(self, now: datetime) -> None:
        cutoff = now - self.keep
        self._reports = [r for r in self._reports if r.time >= cutoff]

    def __len__(self) -> int:
        return len(self._reports)

    def activity(self, now: datetime) -> dict[str, tuple[int, datetime]]:
        """Spotter base call -> (reports held, newest report time), within the keep period."""
        out: dict[str, tuple[int, datetime]] = {}
        for r in self._reports:
            if r.time >= now - self.keep:
                n, last = out.get(r.spotter_base, (0, r.time))
                out[r.spotter_base] = (n + 1, max(last, r.time))
        return out

    def view(self, selected: set[str] | None, now: datetime | None = None,
             khz_range: tuple[float, float] | None = None) -> list[MergedSpot]:
        """Merged spots for the selected spotter set (base calls, e.g. 'W6YX', 'AK6RI-1');
        None selects every stored report. `khz_range` limits work to the visible span
        (padded by the merge window so edge merges are unchanged)."""
        if now is not None:
            self.prune(now)
        reps = self._reports
        if khz_range is not None:
            lo, hi = khz_range[0] - MERGE_KHZ, khz_range[1] + MERGE_KHZ
            reps = [r for r in reps if lo <= r.khz <= hi]
        if selected is not None:
            sel = {s.upper() for s in selected}
            reps = [r for r in reps if r.spotter_base in sel]               # step 1
        return merge(reps)                                                  # step 2


def merge(reports: list[Spot]) -> list[MergedSpot]:
    """Merge same-call reports whose frequency is within ±300 Hz of the group's newest report.
    Reports are processed in time order; output is sorted by frequency."""
    groups: list[MergedSpot] = []
    for r in sorted(reports, key=lambda s: s.time):
        base = r.spotter_base
        for g in groups:
            if g.call == r.call and abs(g.khz - r.khz) <= MERGE_KHZ + _EPS:
                g.khz, g.time = r.khz, max(g.time, r.time)
                if base not in g.spotters:
                    g.spotters = g.spotters + (base,)
                g.reports += 1
                break
        else:
            groups.append(MergedSpot(r.call, r.khz, r.time, (base,), 1, r.source))
    return sorted(groups, key=lambda g: g.khz)
