# Synthetic Panadapter — Masterplan

Generated from `specs/masterplan.md` (generator prompts). Inputs: `specs/idea.md`,
`figures/idea-clean.png`, `figures/screenshot.png`, `CLAUDE.md`,
`greenfield-rules.md`. Status tags: **[RULE]** fixed, **[DRAFT]** awaiting
review, **[OPEN]** awaiting user input.

## 1. Ground Rules

- **[RULE]** Build from this masterplan, `specs/idea.md` and `figures/screenshot.png`.
- **[RULE]** Initialize by checking tools, libraries, GitHub login, repo root,
  and that each data source's host and port is reachable; show pass/fail.
- **[RULE]** After each change, capture the app window's pixels at defaults,
  at opening size and resized; measure against the screen list in §2.2 with
  a committed script, never self-reported layout numbers. Show pass/fail.
- **[RULE]** After each working step: run all tests, show proof, commit, push.
  Keep going within a stage; stop only at stage end, before live server
  calls, on a failed test, after two failed fixes, or for a user decision.
- **[RULE]** When code and masterplan disagree, propose only major changes,
  one line each; update this file after approval.
- **[RULE] Deduplication is local, not at the cluster** (overrides idea.md
  "relies on the deduplication from the cluster"). Order:
  1. Drop spots whose spotter is not in the selected set, ignoring any
     cluster dupe marking.
  2. Merge reports of the same callsign within ±300 Hz heard by more than
     one selected spotter into one spot.
  A spotter outside the set must never block a later Local or Regional spot.
  How NC7J marks dupes and how to turn its dedup off are verified on a live
  connection before the dedup module is final.
- **[RULE]** Live calls (NC7J, POTA API) are user-approved each time,
  foreground, ≤60 s, from a committed script; never from a subagent. Offline
  tests use a simulator or recorded fixture. Cluster tests use the band most
  open for CM87 at test time (ARRL rule of thumb: 40/80 m night, 20 m
  daylight, 15/10 m midday only).
- **[RULE]** Operator callsign N6YU; cluster login `N6YU-8`.

### Initialization check (2026-12-07)
| Check | Result |
|---|---|
| Python 3.14.2 (`python`, `py`) | PASS |
| Tk 8.6 (tkinter) | PASS |
| git 2.54.0 | PASS |
| gh 2.98.0, logged in as `jcarter-labs`, scopes include `repo`, `workflow` | PASS (extra scopes `gist`, `read:org` present) |
| Repo root = project folder, remote `jcarter-labs/synthetic-panadapter` | PASS |
| `pip` on PATH | FAIL (use `python -m pip`) |
| `uv` | not installed (not required) |
| Pillow 12.1.0, requests 2.34.2 | PASS |
| NC7J host/port reachable | NOT RUN — live call, needs approval |
| POTA API reachable | NOT RUN — live call, needs approval |

## 2. Project Brief

### 2.1 Summary [DRAFT]
A Windows 11 desktop bandmap. A vertical linear frequency scale shows CW/RTTY
skimmer (RBN) spots heard by selected West-coast spotters via the NC7J
AR-Cluster on the left, and POTA activator spots from the POTA API on the
right. Each callsign has a leader line to its frequency; older spots fade;
clicking a callsign copies it to the clipboard.

### 2.2 Screen list (from `figures/screenshot.png`, 375 × 1417 px incl. title bar) [DRAFT]
Top to bottom:
1. Title bar "DX Spotter", app icon.
2. Header label "SYNTHETIC PANADAPTER", bold, grey, left.
3. Large center-frequency readout "14.050" (teal) with small "MHz".
4. Row, two equal columns: "Center (MHz)" entry `14.050` | "Bandwidth (kHz)" entry `50`.
5. Row, two equal columns: "DX spotters" dropdown `Regional` | "Fade time" spinbox `10 min`.
6. Legend row: green dot + "RBN" left, "kHz" centered, "POTA" + green dot right.
7. Bandmap panel (rounded border) filling the rest of the window:
   - Left axis: vertical line, labels every 10 kHz plus both ends
     (14075 … 14025), minor ticks every 5 kHz. Top = high frequency.
   - RBN callsigns right of the left axis; a dot on the axis at the spot
     frequency; leader line from dot to label; labels pushed apart when
     crowded (e.g. KI5O / KI5OEZ / K4FT / NN0D).
   - Right axis: unlabeled dash ticks; POTA callsigns right-aligned against
     it, teal, with dots on the axis and fanned leader lines.
   - Older spots drawn lighter (fade). Some dots are large and dark green
     (KW5CW left; N6SVA, AE0YM, W1AW/7, K5LG, KW5CW right) — meaning unknown, see §2.6.

Screenshot settings = proposed app defaults: center 14.050 MHz, bandwidth
50 kHz, spotters Regional, fade 10 min. Window opens at 375 × 1417 px or the
screen height, whichever is smaller. Tests cover defaults and a non-default
set (e.g. 7.030 MHz, 20 kHz, Local, 5 min).

### 2.3 Features — what the user does and sees [DRAFT]
| # | Feature | Testable behavior |
|---|---|---|
| F1 | RBN spots on linear scale | Spot at f kHz drawn at y = top + (f_hi − f)/BW × height, ±1 px |
| F2 | Leader lines, label de-overlap | No two labels overlap; each leader ends at its spot's y ±1 px |
| F3 | Spotter set | Local = W6YX, AK6RI-1, N6TV. Regional = Local + K6FOD, WA7LNW, ND7K, K7CO, NG7M, N7VVX, N7TUG, KD7EFG, KW7MM, KW7MM-2 |
| F4 | Local dedup (§1) | Same call within ±300 Hz from 2 selected spotters → 1 spot; out-of-set spotter never suppresses a later in-set spot |
| F5 | POTA spots on right scale | Each API spot within the span drawn on the right side |
| F6 | Fade | Fade time adjustable 5–15 min; opacity falls linearly from 100% at age 0 to a floor at the fade time; removed after fade time |
| F7 | Click to copy | Click on a callsign → exact callsign text on clipboard |
| F8 | Center / bandwidth entry | Center in MHz (1.8–54.0), bandwidth in kHz (default 50, range 10–500); invalid input rejected, previous value kept |
| F9 | Resizable window | Scale and labels reflow on resize; no clipped controls at min size |

### 2.4 Data sources [DRAFT]
| Source | Endpoint (from web search; verify live) | Offline test | Live check |
|---|---|---|---|
| NC7J AR-Cluster (telnet) | `dxc.nc7j.com:7373` (CW/RTTY skimmer + human); `:7374` FT-mode node | Local TCP simulator replaying recorded lines, incl. drop and reconnect | Connect as `N6YU-8`, send settings, read ≤60 s of spots |
| POTA API (HTTPS) | `GET https://api.pota.app/spot/activator`, poll 60 s, back off on HTTP 429 | Recorded JSON fixture via local HTTP stub | One GET, schema check |

- On every connect, send all cluster settings (filters, dedup off); never
  rely on settings stored from an earlier session.
- Reconnect: exponential backoff; simulator test drops the socket mid-line.

### 2.5 Ship this iteration — [OPEN]

### 2.6 Open questions
- Meaning of the large dark-green dots in the screenshot.
- NC7J dupe marking and the dedup-off command (live verification).
- Sources disagree on the hostname: one nc7j.com page says
  `dxc.ng7m.com:7373`.

## 3. Architecture — [OPEN]

## 4. Task Plan — [OPEN]

## Known limitations
- POTA API is undocumented; field names may change.
