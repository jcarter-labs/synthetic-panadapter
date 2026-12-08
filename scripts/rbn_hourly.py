"""Count one RBN spotter's spots per hour from the RBN daily archive.

  python scripts/rbn_hourly.py --date 20261207 --spotter N6TV --band 20m --dir <empty folder>
  python scripts/rbn_hourly.py --zip <already downloaded YYYYMMDD.zip> --spotter N6TV

Live call (third-party server): approved each time, foreground, <=60 s. Downloads
https://data.reversebeacon.net/rbn_history/YYYYMMDD.zip into --dir (keep it outside the
project), reads the CSV inside as data only, and prints counts per UTC hour with the
CM87 local (Pacific) hour beside it.
"""
from __future__ import annotations

import argparse
import csv
import io
import sys
import time
import urllib.request
import zipfile
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

URL = "https://data.reversebeacon.net/rbn_history/{date}.zip"
PACIFIC = ZoneInfo("America/Los_Angeles")


def download(date: str, folder: Path, timeout: float = 55.0) -> Path:
    """Fetch one day's archive; stop with TimeoutError if it takes longer than `timeout`."""
    folder.mkdir(parents=True, exist_ok=True)
    dest = folder / f"{date}.zip"
    t0 = time.monotonic()
    req = urllib.request.Request(URL.format(date=date), headers={"User-Agent": "rbn-hourly/1.0"})
    with urllib.request.urlopen(req, timeout=20) as r, open(dest, "wb") as f:
        while chunk := r.read(1 << 20):
            f.write(chunk)
            if time.monotonic() - t0 > timeout:
                raise TimeoutError(f"download passed {timeout:.0f} s; partial file {dest}")
    return dest


def spotter_matches(field: str, spotter: str) -> bool:
    """RBN archive spotter field, with or without a '-#' or SSID-style suffix."""
    f, s = field.strip().upper(), spotter.upper()
    return f == s or f == s + "-#"


def hourly_counts(rows, spotter: str, band: str = "20m", mode: str = "CW") -> Counter:
    """Counter of UTC hour -> spots by `spotter` on `band` in `mode`.
    Rows are dicts with the archive's columns: callsign (the spotter), band, tx_mode
    (CW, RTTY, FT8 ...), date. The archive's `mode` column is the spot type (CQ, BEACON,
    DX ...), not the transmission mode."""
    out: Counter = Counter()
    for r in rows:
        if not spotter_matches(r.get("callsign", ""), spotter):
            continue
        if (r.get("band") or "").strip().lower() != band.lower():
            continue
        if mode and (r.get("tx_mode") or "").strip().upper() != mode.upper():
            continue
        try:
            t = datetime.strptime(r["date"].strip()[:19], "%Y-%m-%d %H:%M:%S")
        except (KeyError, ValueError):
            continue
        out[t.hour] += 1
    return out


def rows_from_zip(path: Path):
    with zipfile.ZipFile(path) as z:
        name = next(n for n in z.namelist() if n.lower().endswith(".csv"))
        with z.open(name) as f:
            yield from csv.DictReader(io.TextIOWrapper(f, encoding="utf-8", errors="replace"))


def table(counts: Counter, day: str) -> str:
    d = datetime.strptime(day, "%Y%m%d").replace(tzinfo=timezone.utc)
    lines = ["UTC   PST   spots"]
    peak = max(counts.values(), default=0)
    for h in range(24):
        local = d.replace(hour=h).astimezone(PACIFIC).hour
        n = counts.get(h, 0)
        bar = "#" * round(40 * n / peak) if peak else ""
        lines.append(f"{h:02d}z  {local:02d}h  {n:5d} {bar}")
    lines.append(f"total {sum(counts.values())}")
    return "\n".join(lines)


def main(argv=None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--date", help="YYYYMMDD (UTC day) to download")
    p.add_argument("--dir", type=Path, help="empty folder for the download, outside the project")
    p.add_argument("--zip", type=Path, help="use an already downloaded archive instead")
    p.add_argument("--spotter", default="N6TV")
    p.add_argument("--band", default="20m")
    p.add_argument("--mode", default="CW")
    a = p.parse_args(argv)
    if a.zip:
        path, day = a.zip, a.zip.stem
    elif a.date and a.dir:
        t0 = time.monotonic()
        path, day = download(a.date, a.dir), a.date
        print(f"downloaded {path} ({path.stat().st_size / 1e6:.1f} MB) in {time.monotonic() - t0:.1f} s")
    else:
        p.error("give --zip, or --date and --dir")
    counts = hourly_counts(rows_from_zip(path), a.spotter, a.band, a.mode)
    print(f"{a.spotter} {a.band} {a.mode} spots on {day} (UTC day)")
    print(table(counts, day))
    return 0


if __name__ == "__main__":
    sys.exit(main())
