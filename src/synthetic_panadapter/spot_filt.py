"""Receiver lists from spot_filt (https://github.com/jcarter-labs/spot_filt), used by --spot-filt.

Runs the installed `spot_filt` command once per tier and takes only the callsigns from the
filter it prints; the app keeps sending its own filter to the cluster. Contract: stdout is one
line holding "Spotter=[CALL-#,...]"; stderr has a "Skimmers within ..." heading only when the
list was chosen for the user's grid square. spot_filt uses its saved data here, not the network.
"""
from __future__ import annotations

import re
import shutil
import subprocess

from .config import Config, valid_call

COMMAND = "spot_filt"
TIMEOUT_S = 30
_SPOTTERS = re.compile(r"\bSpotter=\[([^\]]+)\]")
_STALE = re.compile(r"^Warning: (skimmer data is .*)$", re.M)


class SpotFiltError(Exception):
    """A problem to show the user as one line."""


class NoneInRange(SpotFiltError):
    """spot_filt found no active skimmer within the tier's distance."""


def parse_spotters(text: str) -> list[str]:
    """Callsigns in a cluster filter, without the '-#' that marks a skimmer."""
    m = _SPOTTERS.search(text)
    calls = [c.strip().upper().removesuffix("-#") for c in m[1].split(",")] if m else []
    calls = list(dict.fromkeys(c for c in calls if valid_call(c)))
    if not calls:
        raise SpotFiltError("no receivers in its output")
    return calls


def fetch(tier: str, exe: str) -> tuple[list[str], str | None]:
    """(callsigns, warning about old data or None) for tier 'local' or 'regional'."""
    try:
        # Empty input, not the null device: Windows reports that as a terminal, and
        # spot_filt would then ask its setup questions.
        r = subprocess.run([exe, "--spotters", tier, "--cluster", "ar6"], input="",
                           capture_output=True, text=True, errors="replace", timeout=TIMEOUT_S,
                           creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except subprocess.TimeoutExpired:
        raise SpotFiltError(f"no answer within {TIMEOUT_S} s") from None
    except OSError as e:
        raise SpotFiltError(f"could not start it: {e}") from None
    if r.returncode:
        last = (r.stderr.strip().splitlines() or [f"exit code {r.returncode}"])[-1]
        kind = NoneInRange if "no active skimmers within" in last else SpotFiltError
        raise kind(last.removeprefix("Error: "))
    if "Skimmers within " not in r.stderr:      # its built-in California list
        raise SpotFiltError("it has no grid square yet; run: spot_filt --setup")
    stale = _STALE.search(r.stderr)
    return parse_spotters(r.stdout), stale[1] if stale else None


def update_config(cfg: Config) -> list[str]:
    """Replace both receiver lists, or neither. Returns messages for the user."""
    try:
        exe = shutil.which(COMMAND)
        if not exe:
            raise SpotFiltError("command not found on PATH")
        regional, warning = fetch("regional", exe)
        notes = []
        try:
            local, _ = fetch("local", exe)
        except NoneInRange as e:
            local = regional
            notes.append(f"{e}; Local uses the Regional receivers")
    except SpotFiltError as e:
        return [f"spot_filt: {e}. Receiver lists not changed."]
    # The whole regional list, not only the extra calls: settings drop an empty list.
    cfg.local, cfg.regional_only = local, regional
    if warning:
        notes.append(warning)
    return [f"spot_filt: {n}" for n in notes] + [
        f"Local receivers: {', '.join(cfg.local)}", f"Regional receivers: {', '.join(cfg.regional)}"]
