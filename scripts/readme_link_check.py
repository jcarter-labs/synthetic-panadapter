"""Live check: every link and image in README.md resolves (foreground, 60 s budget).

Usage: python scripts/readme_link_check.py

Remote links are fetched (GET, 10 s each), so this is a live third-party call: run it only
with the user's approval. Relative paths are checked on disk and cost no network.
"""
from __future__ import annotations

import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BUDGET_S = 60.0
_PATTERNS = (r"\]\(([^)\s]+)\)", r"(?<![(\"'])\bhttps?://[^\s)`\"'<>]+", r'src="([^"]+)"')


def extract_links(text: str) -> list[str]:
    """Unique link targets in README order: markdown links, bare URLs and img src values."""
    found: list[tuple[int, str]] = []
    for pat in _PATTERNS:
        for m in re.finditer(pat, text):
            found.append((m.start(), (m.group(1) if m.groups() else m.group(0)).rstrip(".,;:")))
    seen, out = set(), []
    for _, link in sorted(found):
        if link not in seen:
            seen.add(link)
            out.append(link)
    return out


def check_remote(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": "readme-link-check"})
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return f"{r.status}"
    except urllib.error.HTTPError as e:
        return f"{e.code}"
    except (urllib.error.URLError, TimeoutError) as e:
        return f"error: {e}"


def main() -> int:
    t0 = time.monotonic()
    bad = 0
    for link in extract_links((ROOT / "README.md").read_text(encoding="utf-8")):
        if link.startswith(("http://", "https://")):
            if time.monotonic() - t0 > BUDGET_S:
                print(f"SKIP {link} (60 s budget used up)")
                bad += 1
                continue
            res = check_remote(link)
            ok = res.startswith("2")
        else:
            ok = (ROOT / link.split("#")[0]).exists()
            res = "exists" if ok else "missing"
        print(("PASS " if ok else "FAIL ") + f"{res:8} {link}")
        bad += not ok
    print(f"{bad} problem(s), {time.monotonic() - t0:.0f} s")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
