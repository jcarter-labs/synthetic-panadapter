"""Initialization check: tools, libraries, repo root, remote, data sources.

Usage:  python scripts/init_check.py            # offline checks only
        python scripts/init_check.py --live     # also runs scripts/check_reachability.py (≤60 s)

Prints one PASS/FAIL line per check; exit code 0 only if all pass.
"""
from __future__ import annotations

import argparse
import importlib
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LIBRARIES = ("tkinter", "PIL", "pytest")


def _run(cmd: list[str]) -> tuple[int, str]:
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=20, cwd=ROOT)
    except (OSError, subprocess.TimeoutExpired) as e:
        return 1, repr(e)
    return p.returncode, (p.stdout + p.stderr).strip()


def checks(live: bool) -> list[tuple[str, bool, str]]:
    out: list[tuple[str, bool, str]] = []
    rc, top = _run(["git", "rev-parse", "--show-toplevel"])
    out.append(("repo root is this folder", rc == 0 and Path(top).resolve() == ROOT, top))
    for tool in (["git", "--version"],):
        rc, txt = _run(tool)
        out.append((tool[0], rc == 0, txt.splitlines()[0] if txt else ""))
    out.append(("python", sys.version_info[:2] >= (3, 13), sys.version.split()[0]))
    for lib in LIBRARIES:
        try:
            mod = importlib.import_module(lib)
            out.append((f"library {lib}", True, getattr(mod, "__version__", getattr(mod, "TkVersion", "ok"))))
        except ImportError as e:
            out.append((f"library {lib}", False, str(e)))
    rc, txt = _run(["git", "ls-remote", "--heads", "origin"])
    out.append(("origin reachable", rc == 0 and "refs/heads/main" in txt, "git ls-remote origin"))
    if live:
        rc, txt = _run([sys.executable, str(ROOT / "scripts" / "check_reachability.py")])
        for line in txt.splitlines():
            if line.startswith(("NC7J", "POTA")):
                out.append((line.split("  ")[0], " PASS " in line, line))
    return out


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Initialization check")
    p.add_argument("--live", action="store_true")
    a = p.parse_args(argv)
    rows = checks(a.live)
    for name, ok, detail in rows:
        print(f"{'PASS' if ok else 'FAIL'}  {name:32} {detail}")
    return 0 if all(ok for _, ok, _ in rows) else 1


if __name__ == "__main__":
    sys.exit(main())
