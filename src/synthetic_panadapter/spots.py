"""Spot record shared by the RBN (cluster) and POTA sources."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime


@dataclass(frozen=True)
class Spot:
    call: str            # spotted station, upper case
    khz: float           # frequency in kHz
    spotter: str         # reporting station as sent (RBN skimmers end in "-#")
    time: datetime       # spot time, timezone-aware UTC
    source: str          # "rbn" or "pota"
    mode: str = ""
    comment: str = ""
    extra: dict = field(default_factory=dict, compare=False, hash=False)

    @property
    def is_cw(self) -> bool:
        """True only for CW spots; the bandmap shows CW only (RTTY, FT8/FT4, SSB and
        spots with no mode are dropped)."""
        return self.mode.strip().upper() == "CW"

    @property
    def spotter_base(self) -> str:
        """Spotter call with an RBN '-#' suffix removed (W6YX-# → W6YX)."""
        s = self.spotter.upper()
        return s[:-2] if s.endswith("-#") else s
