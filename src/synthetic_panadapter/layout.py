"""Frequency scale geometry and collision-free label placement (pure functions)."""
from __future__ import annotations

import math
from dataclasses import dataclass

NICE_STEPS_KHZ = (0.5, 1, 2, 5, 10, 20, 50, 100, 200, 500)


@dataclass(frozen=True)
class Scale:
    center_khz: float
    bw_khz: float
    y_top: float       # pixel row of the top (highest) frequency
    y_bottom: float    # pixel row of the bottom (lowest) frequency

    @property
    def lo(self) -> float:
        return self.center_khz - self.bw_khz / 2

    @property
    def hi(self) -> float:
        return self.center_khz + self.bw_khz / 2

    @property
    def px_per_khz(self) -> float:
        return (self.y_bottom - self.y_top) / self.bw_khz

    def y(self, khz: float) -> float:
        return self.y_top + (self.hi - khz) * self.px_per_khz

    def khz(self, y: float) -> float:
        return self.hi - (y - self.y_top) / self.px_per_khz

    def contains(self, khz: float) -> bool:
        return self.lo - 1e-9 <= khz <= self.hi + 1e-9


def tick_step(px_per_khz: float, min_label_px: float = 150.0) -> float:
    """Smallest nice labelled step whose spacing is at least `min_label_px`."""
    for s in NICE_STEPS_KHZ:
        if s * px_per_khz >= min_label_px:
            return s
    return NICE_STEPS_KHZ[-1]


def ticks(scale: Scale, min_label_px: float = 150.0, min_end_gap_px: float = 40.0):
    """Return (major, minor) tick frequencies. Majors are labelled multiples of the step,
    plus both span ends unless an end is within `min_end_gap_px` of a major.
    Minors sit halfway between majors."""
    step = tick_step(scale.px_per_khz, min_label_px)
    first = math.ceil(scale.lo / step - 1e-9) * step
    majors = []
    f = first
    while f <= scale.hi + 1e-9:
        majors.append(round(f, 3))
        f += step
    for end in (scale.lo, scale.hi):
        if all(abs(scale.y(end) - scale.y(m)) >= min_end_gap_px for m in majors):
            majors.append(round(end, 3))
    majors = sorted(set(majors), reverse=True)
    half = step / 2
    minors = []
    f = math.ceil(scale.lo / half - 1e-9) * half
    while f <= scale.hi + 1e-9:
        if all(abs(f - m) > 1e-6 for m in majors):
            minors.append(round(f, 3))
        f += half
    return majors, sorted(minors, reverse=True)


def place_labels(targets: list[float], height: float, top: float, bottom: float,
                 priority: list[float] | None = None) -> list[float | None]:
    """1-D label placement: label i wants its center at targets[i]. Returns centers with
    spacing >= height, order preserved, inside [top + h/2, bottom - h/2], each cluster
    centered on its targets' mean (minimum total displacement for a rigid block).
    If they cannot all fit, the lowest-priority labels are dropped (None)."""
    n = len(targets)
    if n == 0:
        return []
    capacity = max(0, int((bottom - top) // height))
    keep = list(range(n))
    if n > capacity:
        pr = priority or [0.0] * n
        keep = sorted(sorted(range(n), key=lambda i: pr[i], reverse=True)[:capacity])
    order = sorted(keep, key=lambda i: targets[i])
    lo, hi = top + height / 2, bottom - height / 2
    # clusters: [sum_of_targets_minus_offsets, count, member indices]
    clusters: list[list] = []
    for i in order:
        clusters.append([targets[i], 1, [i]])
        while len(clusters) > 1:
            a, b = clusters[-2], clusters[-1]
            a_start = _start(a, lo, hi, height)
            b_start = _start(b, lo, hi, height)
            if a_start + a[1] * height <= b_start + 1e-9:
                break
            # merge b into a: targets of b are offset by a's count
            merged_sum = a[0] + b[0] - sum(range(a[1], a[1] + b[1])) * height + sum(range(b[1])) * height
            clusters[-2:] = [[merged_sum, a[1] + b[1], a[2] + b[2]]]
    out: list[float | None] = [None] * n
    for c in clusters:
        start = _start(c, lo, hi, height)
        for k, i in enumerate(c[2]):
            out[i] = start + k * height
    return out


def _start(c, lo: float, hi: float, height: float) -> float:
    """Center of the first label of a rigid cluster, clamped into [lo, hi]."""
    s, n = c[0], c[1]
    start = s / n          # s = Σ (target_k − k·height): mean of offset targets
    return min(max(start, lo), hi - (n - 1) * height)
