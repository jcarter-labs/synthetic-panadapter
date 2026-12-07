"""Live reachability check for the app's two data sources (init check).

Usage:  python scripts/check_reachability.py [--nc7j] [--pota] [--save-pota PATH]

- NC7J: TCP connect to dxc.ng7m.com:7373, read the banner for up to 8 s,
  close WITHOUT logging in. NC7J delays repeated logins (360 s), so leave
  several minutes between live connections.
- POTA: one HTTPS GET of https://api.pota.app/spot/activator; prints the
  JSON field names and spot count; optionally saves the response as a fixture.

Whole run is bounded well under 60 s. Exit code 0 only if every chosen check passes.
"""
from __future__ import annotations

import argparse
import json
import socket
import sys
import time
import urllib.request

NC7J_HOST, NC7J_PORT = "dxc.ng7m.com", 7373
POTA_URL = "https://api.pota.app/spot/activator"


def pota_field_summary(spots: list[dict]) -> tuple[int, list[str]]:
    """Return (spot count, sorted union of field names) for a POTA spot list."""
    fields: set[str] = set()
    for s in spots:
        fields.update(s.keys())
    return len(spots), sorted(fields)


def check_nc7j(timeout: float = 8.0) -> bool:
    t0 = time.monotonic()
    try:
        with socket.create_connection((NC7J_HOST, NC7J_PORT), timeout=timeout) as s:
            s.settimeout(1.0)
            banner = b""
            while time.monotonic() - t0 < timeout and len(banner) < 4096:
                try:
                    chunk = s.recv(1024)
                except socket.timeout:
                    if banner:
                        break
                    continue
                if not chunk:
                    break
                banner += chunk
    except OSError as e:
        print(f"NC7J {NC7J_HOST}:{NC7J_PORT}  FAIL  {e!r}")
        return False
    text = banner.decode("ascii", "replace").strip()
    print(f"NC7J {NC7J_HOST}:{NC7J_PORT}  PASS  connected in {time.monotonic()-t0:.1f}s")
    print("  banner:", text[-300:].replace("\r", "").replace("\n", " | ") or "(none)")
    return True


def check_pota(save: str | None, timeout: float = 15.0) -> bool:
    try:
        with urllib.request.urlopen(POTA_URL, timeout=timeout) as r:
            body = r.read()
            status = r.status
        spots = json.loads(body)
    except (OSError, ValueError) as e:
        print(f"POTA {POTA_URL}  FAIL  {e!r}")
        return False
    count, fields = pota_field_summary(spots)
    print(f"POTA {POTA_URL}  PASS  HTTP {status}, {count} spots")
    print("  fields:", ", ".join(fields))
    if spots:
        sample = {k: spots[0].get(k) for k in ("activator", "frequency", "mode", "reference", "spotTime", "spotter")}
        print("  sample:", json.dumps(sample))
    if save:
        with open(save, "wb") as f:
            f.write(body)
        print("  saved:", save)
    return True


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--nc7j", action="store_true")
    p.add_argument("--pota", action="store_true")
    p.add_argument("--save-pota")
    a = p.parse_args(argv)
    if not (a.nc7j or a.pota):
        a.nc7j = a.pota = True
    ok = True
    if a.nc7j:
        ok &= check_nc7j()
    if a.pota:
        ok &= check_pota(a.save_pota)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
