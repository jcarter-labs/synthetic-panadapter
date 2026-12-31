"""Defaults and command-line options (spotter lists, login, data-source endpoints)."""
from __future__ import annotations

import argparse
import re
from dataclasses import dataclass, field

LOCAL_DEFAULT = ["W6YX", "AK6RI-1", "N6TV"]
REGIONAL_ONLY_DEFAULT = ["K6FOD", "WA7LNW", "ND7K", "K7CO", "NG7M", "N7VVX", "N7TUG",
                         "KD7EFG", "KW7MM", "KW7MM-2"]
BANDS_DEFAULT = [40, 20, 15]
SIM_LOGIN = "N0CALL"      # placeholder for --sim runs; never saved
MISSING_LOGIN = "give your callsign: --login YOURCALL"
CONTINENTAL = "Continental (NA)"
SELECTIONS = ("Local", "Regional", CONTINENTAL)

# Callsign with optional /portable parts and an optional -SSID (e.g. AK6RI-1, KW7MM-2).
_CALL = re.compile(r"(?:[A-Z0-9]{1,4}/)?[A-Z0-9]{1,3}[0-9][A-Z0-9]{0,4}[A-Z](?:/[A-Z0-9]{1,4})?(?:-\d{1,2})?")


def valid_call(c: str) -> bool:
    # fullmatch: '$' would accept a trailing line break, which ends a cluster command early
    return bool(_CALL.fullmatch(c.upper()))


def _call_list(text: str) -> list[str]:
    calls = [c.strip().upper() for c in text.split(",") if c.strip()]
    if not calls:
        raise argparse.ArgumentTypeError("empty callsign list")
    bad = [c for c in calls if not valid_call(c)]
    if bad:
        raise argparse.ArgumentTypeError(f"not a callsign: {', '.join(bad)}")
    return list(dict.fromkeys(calls))


@dataclass
class Config:
    local: list[str] = field(default_factory=lambda: list(LOCAL_DEFAULT))
    regional_only: list[str] = field(default_factory=lambda: list(REGIONAL_ONLY_DEFAULT))
    login: str = ""          # no default: a reader's copy must not log in as someone else
    cluster: str = "NC7J"    # a name in clusters.CLUSTERS
    sim: bool = False
    grid: str = ""           # last grid square and bands applied in the Spotters window
    bands: list[int] = field(default_factory=lambda: list(BANDS_DEFAULT))
    added: list[str] = field(default_factory=list)      # spotters the user added by hand
    removed: list[str] = field(default_factory=list)    # spotters the user removed by hand
    locations: dict[str, str] = field(default_factory=dict)   # name -> grid square
    radio: bool = True       # show the radio's frequency from N1MM
    radio_port: int = 12062  # UDP port of N1MM's radio broadcast, on this computer
    click_tune: bool = True  # a left click on the map tunes the radio through N1MM
    tune_port: int = 13064   # UDP port where N1MM takes commands (fixed by N1MM, not saved)
    given: set[str] = field(default_factory=set)   # options set on the command line

    @property
    def regional(self) -> list[str]:
        """Regional is always Local plus the regional-only list."""
        return list(dict.fromkeys(self.local + self.regional_only))

    def spotters(self, selection: str) -> set[str] | None:
        """Selected spotter set; None = every spotter the node sends (Continental (NA):
        the node filter already limits reports to our spotters plus SpotterCont=NA)."""
        if selection == CONTINENTAL:
            return None
        return set(self.local if selection == "Local" else self.regional)


def resolve_login(cfg: Config) -> Config:
    """Call after saved settings are applied. No login and no --sim: stop with a message;
    --sim alone gets a placeholder that is never saved."""
    if not cfg.login:
        if not cfg.sim:
            raise SystemExit(f"synthetic-panadapter: {MISSING_LOGIN}")
        cfg.login = SIM_LOGIN
    return cfg


def parse_args(argv: list[str] | None = None) -> Config:
    p = argparse.ArgumentParser(prog="synthetic-panadapter", description="DX Spotter bandmap")
    p.add_argument("--local", type=_call_list, metavar="CALL[,CALL...]",
                   help="replace the Local spotter list")
    p.add_argument("--regional", type=_call_list, metavar="CALL[,CALL...]",
                   help="replace the regional-only spotter list (Regional = Local + these)")
    p.add_argument("--login", type=lambda s: _call_list(s)[0], default=None,
                   help="your callsign for the cluster login (asked for on first start if left out)")
    p.add_argument("--sim", action="store_true", help="use local simulators instead of the cluster and POTA")
    a = p.parse_args(argv)
    cfg = Config(login=a.login or "", sim=a.sim)
    if a.login:
        cfg.given.add("login")
    if a.local:
        cfg.local = a.local
        cfg.given.add("local")
    if a.regional:
        cfg.regional_only = a.regional
        cfg.given.add("regional_only")
    return cfg
