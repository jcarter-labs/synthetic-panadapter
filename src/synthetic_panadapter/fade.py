"""Spot fading: opacity falls linearly with age; the spot disappears after the fade time.

Fade time is adjustable 5–15 min (1-min steps). Opacity is 1.0 at age 0 and FLOOR at
age == fade time; older spots are removed (None). A repeat report resets the age.
"""
from __future__ import annotations

from datetime import datetime

FADE_MIN, FADE_MAX, FADE_DEFAULT = 5, 15, 10
FLOOR = 0.35


def clamp_fade(minutes: int | float) -> int:
    return int(min(FADE_MAX, max(FADE_MIN, round(minutes))))


def opacity(spot_time: datetime, now: datetime, fade_min: int | float) -> float | None:
    age = (now - spot_time).total_seconds()
    span = clamp_fade(fade_min) * 60.0
    if age > span:
        return None
    age = max(age, 0.0)          # clock skew: future spots are fresh
    return 1.0 - (1.0 - FLOOR) * age / span


def held_opacity(spot_time: datetime, now: datetime, fade_min: int | float) -> float:
    """Opacity for a spot whose source still lists it (POTA): it fades like any spot,
    then stays at FLOOR instead of disappearing. The source decides when it goes."""
    a = opacity(spot_time, now, fade_min)
    return FLOOR if a is None else a


def blend(fg: str, bg: str, alpha: float) -> str:
    """Tk has no per-item alpha: mix #rrggbb `fg` toward `bg` by `alpha` (1 = fg)."""
    f = [int(fg[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(bg[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(b[k] + (f[k] - b[k]) * alpha):02x}" for k in range(3))
