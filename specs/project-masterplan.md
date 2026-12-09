# Masterplan — Synthetic Panadapter (DX Spotter)

Generated from `specs/masterplan.md` using `specs/idea.md`, `figures/screenshot.png`
and `CLAUDE.md`. RULE lines are copied verbatim; only the user changes them.
Status tags: **[draft]** awaits review, **[open]** needs a user answer or a live check.

## 1. Ground Rules — how we work

- **RULE:** Build from masterplan.md, idea.md and my screenshot; borrow language, tools, specs, or code from examples as I choose.
- **RULE:** Initialize by checking tools, libraries, GitHub login, that this folder is its own repo root, and each data source's host and port is reachable, on my platforms; show pass/fail.
- **RULE:** After each change, capture the app window's pixels at defaults, opening size and resized; measure against the screen list, never self-reported layout numbers. Show pass/fail.
- **RULE:** After each working step: run all tests, show proof, commit, push to GitHub. Keep going within a stage; stop only at stage end, before live server calls, on a failed test, after two failed fixes, or for my decision.
- **RULE:** When code and masterplan disagree, propose only major changes, one line each; update the masterplan after I approve.

### Approved rule additions (user, 2026-12-07)
- Window captures render the window's own client area (PrintWindow) and are compared in client-area coordinates.
- Short measuring runs while tuning layout (≤30 s, offline) may run in the main session; test runs stay in subagents.
- Tests share one Tk interpreter per run.

### Project inputs recorded from CLAUDE.md
- Operator N6YU; cluster login **N6YU-6** (user, 2026-12-07; CLAUDE.md updated to match).
- NC7J delays repeated logins ("Login temporarily delayed; retry in 360 seconds"): wait 30 s between logins; wait longer only when NC7J sends that message, for the N seconds it states (user, 2026-12-07).
- Live calls to NC7J and POTA: user gave explicit standing approval for this project (2026-12-07); still foreground, ≤60 s, committed script, never by a subagent.
- **Dedup is local, not at the cluster** (overrides "relies on the deduplication from the cluster" in idea.md):
  1. Drop spots whose spotter is not in the selected set, ignoring any cluster dupe marking.
  2. Merge reports of the same callsign within ±300 Hz from more than one selected spotter into one spot.
  A spotter outside the set must never block a later Local or Regional spot. NC7J's dupe marking and how to turn its dedup off are **[open]**: verify on a live connection.
- Live cluster tests run on the band most open for CM87 at test time (ARRL rules of thumb: 40/80 m at night, 20 m in daylight, 15/10 m only around midday local).

### Initialization check — 2026-12-07 (offline 10:46 PST, live 11:00 PST)
| Check | Result | Evidence |
|---|---|---|
| Repo root is this folder | PASS | `git rev-parse --show-toplevel` → `C:/Users/johnn/Projects/synthetic-panadapter` |
| Remote private, in sync | PASS | `gh repo view` → `PRIVATE`; HEAD = origin/main = `4e572dc` |
| GitHub login | PASS | `gh auth status` → logged in as `jcarter-labs` |
| PAT scopes = `repo`,`workflow` only | **FAIL** | scopes are `gist`, `read:org`, `repo`, `workflow` |
| git / gh | PASS | git 2.54.0, gh 2.98.0 |
| Python (venv) | PASS | `.venv` Python 3.13.15, only pip installed |
| Tkinter | PASS | Tk 8.6 |
| Libraries pillow, pytest | PASS | installed in `.venv`: Pillow 13.0.0, pytest |
| NC7J dxc.ng7m.com:7373 reachable | PASS | `scripts/check_reachability.py`: connected in 1.2 s, banner ends `login:` (no login sent) |
| api.pota.app:443 reachable | PASS | same script: HTTP 200, 70 spots; saved `tests/fixtures/pota_activator.json` |

## 2. Project Brief — what the app does  [draft]

**Summary.** A Windows 11 desktop bandmap (title "DX Spotter", heading "SYNTHETIC PANADAPTER"). It shows a vertical linear frequency scale. RBN CW skimmer spots from the NC7J AR-Cluster sit on the left and POTA activator spots from the POTA.app API sit on the right. Each callsign is joined to its frequency by a leader line, older spots fade out, and clicking a callsign copies it to the clipboard.

### Screen list (from `figures/screenshot.png`, 375×1417 px including title bar)
| # | Element | Position (screenshot px, approx.) | Screenshot value |
|---|---|---|---|
| 1 | Title bar: feather icon + "DX Spotter", min/max/close | top, y 0–36 | — |
| 2 | Heading "SYNTHETIC PANADAPTER", bold, gray | x 10, y ≈58 | — |
| 3 | Large frequency readout, teal, + "MHz" | left, y ≈85–130 | `14.050` |
| 4 | "Center (MHz)" label + entry | left column, y 145–190 | `14.050` |
| 5 | "Bandwidth (kHz)" label + entry | right column, y 145–190 | `50` |
| 6 | "DX spotters" label + dropdown | left column, y 196–241 | `Regional` |
| 7 | "Fade time" label + spinbox | right column, y 196–241 | `10 min` |
| 8 | Status row: ● RBN (left), "kHz" (center), POTA ● (right) | y ≈261 | both dots green = live |
| 9 | Bandmap canvas, rounded border | x 12–362, y 276–1405 | 14025–14075 kHz |
| 10 | Left axis line, ticks every 5 kHz, labels every 10 kHz plus the end values | x ≈70 | 14025…14075 |
| 11 | RBN callsigns + leader lines from the axis, decluttered vertically | x ≈88 onward | e.g. W1AW/7, KW5CW |
| 12 | Right tick scale (no labels), POTA callsigns right-aligned + leader lines | x ≈355 | e.g. N6SVA, AE0YM |
| 13 | Faded spots shown in lighter gray/teal | both sides | KI5O, W1SCL |
| 14 | Large filled dots | both sides | connection status (user): green live, red no connection, amber trying |

Measured reference (authoritative for pass/fail): `specs/screen_list.json`, produced by `scripts/measure_layout.py`. Scale 21.975 px/kHz; ticks 14075→14025 kHz at y 292, 402, 622, 842, 1061, 1281, 1391; canvas interior x 12–362, y 276–1404; axis x 70; fields at y 162–191 and 214–241; status dots at x 16 and 358, y 260, 12 px. The approximate positions in the table are descriptive only.

**Defaults.** Proposed defaults are the screenshot values: center 14.050, BW 50, Regional, fade 10 min. Second tested setting: 7.030 MHz, 20 kHz, Local, 5 min.

### Features (user action → what they see; testable ranges)
1. **Center frequency:** type MHz (1.8–54.0) and press Enter. The readout and the scale recentre. Invalid input is rejected and the old value is kept.
2. **Bandwidth:** type kHz (5–500; default 50). The scale spans center ± BW/2.
3. **DX spotters:** Local = {W6YX, AK6RI-1, N6TV}. Regional = Local + {K6FOD, WA7LNW, ND7K, K7CO, NG7M, N7VVX, N7TUG, KD7EFG, KW7MM, KW7MM-2}. RBN skimmer suffix `-#` is stripped before matching. Changing the setting re-filters within 1 s. **Continental (NA)** (user, 2026-12-07): every North American spotter; the node filter adds `SpotterCont=NA` on every connect, so all three choices switch without reconnecting.
4. **RBN spots:** a DX spot in range from a selected spotter appears within 2 s of the cluster line. Dedup follows §1.
5. **POTA spots:** activator spots in range appear on the right within one poll (60 s).
6. **Fade:** fade time is adjustable from 5 to 15 min in 1-min steps. Opacity falls linearly from 100 % at age 0 to 35 % at the fade time, and the spot is removed after that. A repeat spot resets its age.
7. **Click-to-copy:** clicking any callsign puts exactly that text on the clipboard.
8. **Resizable window:** the scale and labels reflow and no label overlaps another at the minimum size (proposed 300×600).
9. **Status dots:** green = live (connected / last poll OK), red = no connection, amber = trying (connecting or retrying).
10. **Command-line spotter override:** `--local CALL[,CALL...]` replaces the Local list; `--regional CALL[,CALL...]` replaces the regional-only list. Regional is always Local ∪ regional-only. Calls are case-insensitive and validated; a bad call exits with a usage error. No flags gives the idea.md lists.

### Data sources
| Source | Access | Offline test | Reconnect test |
|---|---|---|---|
| NC7J AR-Cluster v6 (RBN) | telnet `dxc.ng7m.com:7373`, prompt `login:`, login N6YU-6; 30 s between logins (longer only if NC7J says so) | local simulator server replaying recorded lines | simulator drops the socket; the app reconnects after 30 s (or the delay NC7J states) and **re-sends every setting on each connect** |
| POTA.app | HTTPS GET `https://api.pota.app/spot/activator`; fields used: `activator`, `frequency` (kHz string), `mode`, `reference`, `spotter`, `spotTime` (UTC, no zone suffix), `comments`, `invalid` | recorded JSON fixture served locally | HTTP errors/timeouts → status red, retry next poll |

**USER INPUT (answered 2026-12-07):** all features ship this iteration (1–9, plus 10 added by the user).

**USER INPUT (answered 2026-12-08):** CW only. Both sources drop every spot whose mode is not CW (RTTY, FT8/FT4, SSB, USB, blank), in the app (`Spot.is_cw` in the cluster client and the POTA poller). No mode condition is sent to NC7J yet; that needs a live syntax check first.

**USER INPUT (answered 2026-12-08):** POTA spots stay while POTA lists them: they fade over the fade time, then hold at the 35 % floor until a successful poll no longer returns them. After a failed poll they expire like RBN spots.

## 3. Architecture — what it's built with  [draft]

**USER INPUT (answered 2026-12-07): Python 3.13 + Tkinter.** Recommended: **Python 3.13 + Tkinter** (standard library: Canvas for the map, ttk for the controls, clipboard built in) with `asyncio`/threads for I/O, `urllib` (stdlib) for POTA, `pytest` for tests, `Pillow` for window capture and measurement. Alternative: PySide6 (Qt), which gives smoother anti-aliased text but adds a ~70 MB dependency.

**Platform (Windows 11) needs.** Python 3.13 venv (`python -V`), Tk 8.6 (`import tkinter`), `pip install pytest pillow` (`pytest --version`), git and gh (already PASS).

- **RULE:** Keep the app responsive, never stuck waiting on data or input.

**Modules** (each testable alone; app modules live in `src/synthetic_panadapter/`):
- `spots.py`: the Spot dataclass (call, kHz, spotter, time, source).
- `cluster_parser.py`: AR-Cluster `DX de` line → Spot, plus dupe-mark detection.
- `cluster_client.py`: telnet thread. Login, settings sent on every connect, reconnect with backoff, queue to the UI.
- `pota_client.py`: 60 s poller → Spots, plus the status signal.
- `filtering.py`: spotter-set filter, then ±300 Hz multi-spotter merge.
- `fade.py`: age → opacity and expiry.
- `layout.py`: kHz ↔ px mapping, label declutter, leader-line geometry.
- `band_advisor.py`: CM87 local time → most open band, used for live tests.
- `app.py`: Tk window and controls; drains queues with `after()`.
- `src/synthetic_panadapter/sim/`: fake AR-Cluster telnet server and local POTA fixture server.
- `scripts/measure_layout.py`: captures the window and compares it with the screen list.
- `scripts/live_check.py`: the approved ≤60 s live check.

- **RULE:** Keep a short known-limitations list in the masterplan; update it as we go.

**Known limitations**
- NC7J findings (live, 2026-12-07): the stored default filter for N6YU-6 is `Not Skimmer AND SpotterCont = NA`, which hides all RBN spots, so the app sends its own filter on every connect. Dupes are flagged inside the node (`SkimDupe`) and are dropped only by a filter containing `NOT SkimDupe`. The spot line has no dupe marker. The app's filter has no such term, so every report arrives. Skimmer spotters appear as `CALL-#`, e.g. `AK6RI-1-#`, `K1RA-4-#`.
- Creating a new Tk interpreter per test intermittently failed (`tk.tcl`/`tcl_findLibrary`); tests now share one session root (`tests/conftest.py`).
- Window captures use PrintWindow on the client area; screen grabs picked up other windows and dimming. The screen list is in client coordinates (title bar and border stripped).
- The screenshot's large dark-green dots on some spot rows are not drawn; per the user, large dots are connection status, shown as the status-row dots.
- The offline RBN simulator replays the recorded session, which has no 20 m reports, so offline captures show POTA spots only.
- How NC7J marks dupes and how to disable its dedup are unverified.
- POTA has no official schema doc; field names come from one live response (2026-12-07) and community clients.
- PAT has extra scopes.

## 4. Task Plan — in what order  [draft]

1. **[done 2026-12-07]** **Environment.** Install deps; write the init-check script; write `tools/measure_layout.py` and run it on `figures/screenshot.png`. *Test:* pytest on the measurer with the screenshot as a fixture. *Done when* the init check is all PASS (live rows after approval) and the measurer reproduces the screen-list positions within ±3 px.
2. **[done 2026-12-07]** **Data connections.** Parser and client against the simulator, then the POTA client against the fixture. Then one approved live check on the CM87 most-open band (≤60 s, foreground, committed `scripts/live_check.py`), recording NC7J dupe marks and POTA fields as fixtures. Then a bare window listing live spots. *Test:* simulator disconnect → reconnect plus settings re-sent (assert on the commands received). *Done when* the bare window shows simulator spots and the live check passes.
3. **[done 2026-12-07]** **Core logic.** filtering, fade, layout, band_advisor. *Test:* table-driven pytest (out-of-set spotter never blocks a later in-set spot; merge at ±300 Hz but not ±301 Hz; opacity at 0, ½ and 1× fade; no label overlap). *Done when* all pass.
4. **[done 2026-12-07]** **Features.** Controls, click-to-copy, status dots, resize. *Test:* Tk-driven tests (set entry → scale range; click → `clipboard_get()`). *Done when* all 10 features pass at both settings.
5. **[done 2026-12-07]** **UI match.** Fonts, colors and spacing to the screenshot. *Test:* `measure_layout.py` on the real window at default size, opening size and resized. *Done when* every screen-list row is PASS.

6. **Saved settings.** Save controls, login, receiver lists and window geometry to `%APPDATA%\synthetic-panadapter\settings.json` on close; reload on start; command-line options win. *Test:* `tests/test_settings.py` (invalid fields dropped, corrupt file, round trip, off-screen window, save failure still closes). *Done when* the app reopens with the settings it closed with.

- **RULE:** Test outside data with real servers before building screens that need it: one approved check per stage, under 60 seconds, foreground, committed script.
- **RULE:** Get a simple version running early, then add and test features one at a time.

**Final step.** Review what went wrong and propose masterplan updates for approval.
