"""Saved settings: control values, spotter lists, login, cluster, spotter search, locations and window geometry.

Stored as JSON at %APPDATA%\\synthetic-panadapter\\settings.json (~/.config elsewhere), written
when the window closes and when the callsign, cluster or spotters change. Every field is checked on load; a missing,
unreadable or invalid field falls back to its default, so a damaged file never stops the app. Delete the file to
return to the defaults.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

from .clusters import CLUSTERS
from .config import SELECTIONS, Config, valid_call
from .fade import FADE_MAX, FADE_MIN
from .spotter_search import check_bands, check_grid

APP_DIR = "synthetic-panadapter"
CENTER_MHZ_RANGE = (1.8, 54.0)
BW_KHZ_RANGE = (5.0, 500.0)
FADE_RANGE = (FADE_MIN, FADE_MAX)
MAX_LOCATIONS = 4
MAX_NAME = 10
CLI_KEYS = ("login", "local", "regional_only")   # saved, but a command-line option wins


def settings_path() -> Path:
    base = os.environ.get("APPDATA") or str(Path.home() / ".config")
    return Path(base) / APP_DIR / "settings.json"


def _num(v, lo, hi, kind=float):
    if isinstance(v, bool) or not isinstance(v, (int, float)):
        return None
    v = kind(v)
    return v if lo <= v <= hi else None


def _calls(v) -> list[str] | None:
    if not isinstance(v, list) or not v or not all(isinstance(c, str) and valid_call(c) for c in v):
        return None
    return list(dict.fromkeys(c.upper() for c in v))


def _grid(v) -> str | None:
    try:
        return check_grid(v) if isinstance(v, str) else None
    except ValueError:
        return None


def _bands(v) -> list[int] | None:
    if not isinstance(v, list):
        return None
    try:
        return check_bands(",".join(map(str, v)))
    except ValueError:
        return None


def _locations(v) -> dict | None:
    if not isinstance(v, dict):
        return None
    out = {n: _grid(g) for n, g in v.items() if n.strip() and len(n) <= MAX_NAME and n.isprintable()}
    return dict([(n, g) for n, g in out.items() if g][:MAX_LOCATIONS])


def _geometry(v) -> dict | None:
    if not isinstance(v, dict):
        return None
    out = {k: v.get(k) for k in ("w", "h", "x", "y")}
    if not all(isinstance(n, int) and not isinstance(n, bool) for n in out.values()):
        return None
    return out if out["w"] > 0 and out["h"] > 0 else None


def clean(raw) -> dict:
    """Valid fields of a loaded settings dict; anything else is dropped."""
    if not isinstance(raw, dict):
        return {}
    checks = {
        "center_mhz": lambda v: _num(v, *CENTER_MHZ_RANGE),
        "bw_khz": lambda v: _num(v, *BW_KHZ_RANGE),
        "fade_min": lambda v: _num(v, *FADE_RANGE, kind=int) if isinstance(v, int) else None,
        "spotters": lambda v: v if v in SELECTIONS else None,
        "login": lambda v: v.upper() if isinstance(v, str) and valid_call(v) else None,
        "cluster": lambda v: v if isinstance(v, str) and v in CLUSTERS else None,
        "local": _calls,
        "regional_only": _calls,
        "grid": _grid,
        "bands": _bands,
        "added": _calls,
        "removed": _calls,
        "locations": _locations,
        "radio": lambda v: v if isinstance(v, bool) else None,
        "click_tune": lambda v: v if isinstance(v, bool) else None,
        "radio_port": lambda v: _num(v, 1024, 65535, kind=int) if isinstance(v, int) else None,
        "window": _geometry,
        "spotters_window": _geometry,
    }
    out = {}
    for key, check in checks.items():
        if key in raw:
            v = check(raw[key])
            if v is not None:
                out[key] = v
    return out


def apply_to_config(cfg: Config, saved: dict) -> Config:
    """Saved login, cluster, spotter lists and search, except where the command line gave them."""
    for key in (*CLI_KEYS, "cluster", "grid", "bands", "added", "removed", "locations", "radio", "radio_port",
                "click_tune"):
        if key in saved and key not in cfg.given:
            setattr(cfg, key, saved[key])
    return cfg


def load(path: Path) -> dict:
    try:
        return clean(json.loads(path.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return {}


def save(path: Path, values: dict) -> None:
    """Write atomically: a crash mid-write leaves the previous file intact."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(values, indent=2), encoding="utf-8")
    os.replace(tmp, path)


def place_window(geom: dict, screen: tuple[int, int, int, int], min_size: tuple[int, int]) -> str:
    """Tk geometry string for saved geometry. Size is held to at least min_size and at most
    the screen; the position is dropped when the window's title bar would not be reachable
    on the screen area (x0, y0, width, height), e.g. after a monitor was removed."""
    x0, y0, sw, sh = screen
    w = min(max(geom["w"], min_size[0]), sw)
    h = min(max(geom["h"], min_size[1]), sh)
    x, y = geom["x"], geom["y"]
    on_screen = x0 - w + 100 <= x <= x0 + sw - 100 and y0 <= y <= y0 + sh - 40
    return f"{w}x{h}+{x}+{y}" if on_screen else f"{w}x{h}"
