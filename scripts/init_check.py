"""Initialization check: tools, libraries, GitHub login, repo root, data sources.

Usage:  python scripts/init_check.py            # offline checks only
        python scripts/init_check.py --live     # also runs scripts/check_reachability.py (≤60 s)

Prints one PASS/FAIL line per check; exit code 0 only if all pass.
Never prints token values.
"""
from __future__ import annotations

import argparse
import importlib
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ALLOWED_SCOPES = {"repo", "workflow"}
LIBRARIES = ("tkinter", "PIL", "pytest")


def parse_scopes(gh_status: str) -> set[str] | None:
    """Extract token scopes from `gh auth status` output; None if absent."""
    m = re.search(r"Token scopes:\s*(.*)", gh_status)
    if not m:
        return None
    return set(re.findall(r"'([^']+)'", m.group(1)))


def token_check(gh_status: str) -> tuple[bool, str]:
    """Fine-grained PAT (github_pat_…, no scopes line) passes: its repo limit is set on
    GitHub's token page. A classic token must have exactly repo + workflow."""
    if re.search(r"Token:\s*github_pat_", gh_status) and "Token scopes:" not in gh_status:
        return True, "fine-grained token (repo access set on GitHub token page)"
    return scope_check(parse_scopes(gh_status))


def scope_check(scopes: set[str] | None) -> tuple[bool, str]:
    if scopes is None:
        return False, "no scopes reported"
    extra = scopes - ALLOWED_SCOPES
    missing = ALLOWED_SCOPES - scopes
    if extra or missing:
        return False, f"extra={sorted(extra)} missing={sorted(missing)}"
    return True, "repo, workflow"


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
    for tool in (["git", "--version"], ["gh", "--version"]):
        rc, txt = _run(tool)
        out.append((tool[0], rc == 0, txt.splitlines()[0] if txt else ""))
    out.append(("python", sys.version_info[:2] >= (3, 13), sys.version.split()[0]))
    for lib in LIBRARIES:
        try:
            mod = importlib.import_module(lib)
            out.append((f"library {lib}", True, getattr(mod, "__version__", getattr(mod, "TkVersion", "ok"))))
        except ImportError as e:
            out.append((f"library {lib}", False, str(e)))
    rc, txt = _run(["gh", "auth", "status"])
    login = re.search(r"Logged in to github\.com account (\S+)", txt)
    out.append(("GitHub login", rc == 0 and bool(login), login.group(1) if login else "not logged in"))
    ok, detail = token_check(txt)
    out.append(("GitHub token limited", ok, detail))
    rc, txt = _run(["git", "ls-remote", "--heads", "origin"])
    out.append(("token can reach this repo", rc == 0 and "refs/heads/main" in txt, "git ls-remote origin"))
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
