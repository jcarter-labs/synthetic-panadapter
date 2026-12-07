# DX Spotter — Synthetic Panadapter

A graphical bandmap for Windows 11. It shows CW skimmer spots from the Reverse Beacon
Network (RBN), received through the NC7J AR-Cluster, on the left of a linear frequency
scale. It shows Parks on the Air (POTA) activators on the right. Each callsign is drawn
with a leader line to its frequency, older spots fade out, and a click copies a callsign
to the clipboard for your logger or QRZ.com.

<p align="center">
  <img src="figures/screenshot-actual.png" alt="DX Spotter showing RBN spots on the left and POTA spots on the right of a 14.025–14.075 MHz scale" width="360">
</p>

## Features

- **Linear frequency scale.** Set the center in MHz and the span in kHz (default
  14.050 MHz, 50 kHz). Tick labels pick a readable step automatically.
- **Two sources side by side.** RBN skimmer spots on the left, POTA activator spots on the
  right. Labels never overlap: crowded callsigns spread out and keep a leader line to
  their exact frequency.
- **Spotter selection.** Choose **Local**, **Regional** or **Continental (NA)** from the
  *DX spotters* menu. Switching takes effect at once, with no reconnect.
- **Local de-duplication.** Spots from spotters outside the selected set are dropped
  first. Reports of the same callsign within ±300 Hz from several selected spotters
  are then merged into one spot. A spotter outside the set can never hide a later
  Local or Regional spot.
- **Fading.** Spots fade from full colour to 35 % over the *Fade time* (5–15 min,
  default 10 min), then disappear. A new report of the same station restarts its fade.
- **Click to copy.** Click any callsign to put it on the clipboard.
- **Connection status.** The dots beside **RBN** and **POTA** are green when live,
  amber while connecting and red when there is no connection.
- **Resizable window.** The scale and labels reflow down to 300 × 600 pixels.
- **Self-healing connections.** If NC7J drops the connection, the app reconnects after
  30 s, or after the delay NC7J asks for, and sends every setting again. POTA is polled
  every 60 s.

## Requirements

- Windows 11
- Python 3.13 from python.org (includes Tkinter)
- Internet access to `dxc.ng7m.com:7373` (NC7J) and `https://api.pota.app`

## Install

```
git clone https://github.com/jcarter-labs/synthetic-panadapter.git
cd synthetic-panadapter
py -3.13 -m venv .venv
.venv\Scripts\python -m pip install -r scripts\requirements-dev.txt
```

The app itself uses only the Python standard library. The requirements file adds the
packages used by the development and layout-measurement tools.

## Run

```
.venv\Scripts\python -m scripts.panadapter --login YOURCALL-1
```

| Option | What it does |
|---|---|
| `--login CALL` | Cluster login. Use your own callsign (default `N6YU-6`). |
| `--local CALL[,CALL...]` | Replace the Local spotter list. |
| `--regional CALL[,CALL...]` | Replace the regional-only list. Regional is always Local plus these. |
| `--sim` | Run against built-in local simulators instead of NC7J and POTA. |

Example with your own skimmers:

```
.venv\Scripts\python -m scripts.panadapter --login YOURCALL-1 --local W6YX,N6TV --regional K6FOD,ND7K
```

## Spotter lists

| Choice | Spotters |
|---|---|
| Local | W6YX, AK6RI-1, N6TV |
| Regional | Local, plus K6FOD, WA7LNW, ND7K, K7CO, NG7M, N7VVX, N7TUG, KD7EFG, KW7MM, KW7MM-2 |
| Continental (NA) | Every North American spotter NC7J relays |

RBN skimmer spotters appear on the cluster as `CALL-#` (for example `AK6RI-1-#`); the
app matches them against the plain callsigns above.

## How it works

- **RBN via NC7J.** The app logs in to the NC7J AR-Cluster by telnet. On every connect it
  sends a DX filter for the Local and Regional spotters plus `SpotterCont=NA`. The filter
  never asks the node to remove duplicates, so every report arrives and the app does its
  own de-duplication.
- **POTA.** The app reads `https://api.pota.app/spot/activator` and keeps the newest spot
  per activator.
- **Responsive UI.** All network work runs in background threads; the window only reads
  a queue, so it never freezes while waiting for data.

## Project layout

```
figures/            screenshots and the idea figure
specs/              idea, masterplan and the measured screen list
scripts/
  panadapter/       the app (python -m scripts.panadapter)
  sim/              local NC7J and POTA simulators (--sim)
  *.py              live connection checks and window capture
  requirements-dev.txt
tools/              layout measurement and environment checks
tests/              automated tests and recorded fixtures
```

## Built with

Python 3.13 and Tkinter. Planned and built from `specs/masterplan.md`, `specs/idea.md`
and the reference screenshot in `figures/`.
