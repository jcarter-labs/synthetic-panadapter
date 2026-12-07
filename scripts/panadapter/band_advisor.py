"""Most open band for grid CM87 by local time (ARRL rules of thumb).

Daylight favours 20 m, the hours around midday open 15/10 m, nights favour 40/80 m.
Hours are CM87 local clock time (America/Los_Angeles). Pure function, no network.
"""
from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo

CM87_TZ = ZoneInfo("America/Los_Angeles")

# (start_hour inclusive, end_hour exclusive, band_m, CW test center kHz)
_TABLE = [
    (0, 5, 80, 3530.0),
    (5, 7, 40, 7030.0),
    (7, 10, 20, 14030.0),
    (10, 14, 15, 21030.0),
    (14, 17, 20, 14030.0),
    (17, 20, 40, 7030.0),
    (20, 24, 80, 3530.0),
]


def most_open_band(when: datetime | None = None) -> tuple[int, float]:
    """Return (band in metres, CW test center frequency in kHz) for CM87 at `when`."""
    local = (when or datetime.now(CM87_TZ)).astimezone(CM87_TZ)
    h = local.hour
    for start, end, band, khz in _TABLE:
        if start <= h < end:
            return band, khz
    raise AssertionError("table covers 0-24 h")
