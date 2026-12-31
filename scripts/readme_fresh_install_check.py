"""Live check: follow the README install in an empty folder (foreground, 60 s budget).

Usage: python scripts/readme_fresh_install_check.py pipx|dev

Clones the public repo (GitHub) and installs from PyPI, so it is a live third-party call:
run it only with the user's approval. `pipx` mode uses a throwaway PIPX_HOME and
PIPX_BIN_DIR so the real pipx install is untouched; it then checks that the first start
(which asks for a callsign) and --sim each stay up for 5 s. Close the app first: a second
copy only brings the open one forward. `dev` mode creates .venv,
installs ".[dev]" and runs pytest.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

REPO = "https://github.com/jcarter-labs/synthetic-panadapter"
BUDGET_S = 60.0


class Budget:
    def __init__(self) -> None:
        self.t0 = time.monotonic()

    def left(self) -> float:
        return BUDGET_S - (time.monotonic() - self.t0)

    def run(self, cmd: list[str], **kw) -> subprocess.CompletedProcess:
        if self.left() <= 0:
            raise SystemExit("FAIL: 60 s budget used up")
        print("$", " ".join(cmd), flush=True)
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=self.left(), **kw)
        except subprocess.TimeoutExpired:
            raise SystemExit(f"FAIL: timed out (60 s budget): {' '.join(cmd)}")
        print(f"  exit {r.returncode}", flush=True)
        return r


def check(ok: bool, what: str) -> None:
    print(("PASS " if ok else "FAIL ") + what, flush=True)
    if not ok:
        raise SystemExit(1)


def stays_open(cmd: list[str], seconds: float = 5.0, **kw) -> bool:
    p = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **kw)
    try:
        p.wait(seconds)
        return False
    except subprocess.TimeoutExpired:
        return True
    finally:
        p.kill()
        p.wait()


def main(mode: str) -> int:
    b = Budget()
    work = Path(tempfile.mkdtemp(prefix="readme_check_"))
    try:
        r = b.run(["git", "clone", "--depth", "1", REPO, str(work / "synthetic-panadapter")])
        check(r.returncode == 0, "git clone")
        repo = work / "synthetic-panadapter"
        if mode == "pipx":
            env = dict(os.environ, PIPX_HOME=str(work / "pipx"), PIPX_BIN_DIR=str(work / "bin"))
            r = b.run(["py", "-3.13", "-m", "pipx", "install", "-e", str(repo), "--python", "3.13"],
                      cwd=repo, env=env)
            check(r.returncode == 0, "pipx install -e . --python 3.13")
            exe = work / "bin" / "synthetic-panadapter.exe"
            check(exe.exists(), "command shim exists")
            appdata = work / "appdata"
            appdata.mkdir()
            env2 = dict(os.environ, APPDATA=str(appdata))
            check(stays_open([str(exe)], cwd=work, env=env2),
                  "first start still running after 5 s (if not, is the app already open?)")
            check(stays_open([str(exe), "--sim"], cwd=work, env=env2), "--sim still running after 5 s")
        else:
            r = b.run(["py", "-3.13", "-m", "venv", ".venv"], cwd=repo)
            check(r.returncode == 0, "venv created")
            py = str(repo / ".venv" / "Scripts" / "python.exe")
            r = b.run([py, "-m", "pip", "install", "-e", ".[dev]"], cwd=repo)
            check(r.returncode == 0, 'pip install -e ".[dev]"')
            r = b.run([py, "-m", "pytest", "-q"], cwd=repo)
            print(r.stdout.strip().splitlines()[-1] if r.stdout.strip() else r.stderr[-300:])
            check(r.returncode == 0, "pytest")
        print(f"done in {BUDGET_S - b.left():.0f} s")
        return 0
    finally:
        shutil.rmtree(work, ignore_errors=True)


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in ("pipx", "dev"):
        sys.exit("usage: readme_fresh_install_check.py pipx|dev")
    sys.exit(main(sys.argv[1]))
