# Synthetic Panadapter

Companion to the article "A synthetic panadapter built with agentic AI" (RadCom, February
2027, pp 24–27); its write-up is in [radcom-ai](https://github.com/jcarter-labs/radcom-ai).

Synthetic Panadapter is a Python desktop app for Windows 11 that shows live
CW activity from a DX cluster (NC7J unless you choose another) and Parks on the Air (POTA) on one band map. It needs
Python 3.13 from python.org (which includes Tkinter). In PowerShell, install it once with
pipx, which puts the command on your PATH so it runs from any folder:

```
py -3.13 -m pip install --user pipx
py -3.13 -m pipx ensurepath
```

Open a new terminal, then download the code and install the app from its folder. Without
Git, use the green Code button on the GitHub page, choose Download ZIP, unzip it, and `cd`
into the unzipped folder instead of running the first two lines:

```
git clone https://github.com/jcarter-labs/synthetic-panadapter
cd synthetic-panadapter
pipx install -e . --python 3.13
```

Then start it from anywhere:

```
synthetic-panadapter
```

On first start it asks for your callsign. The install is editable: code changes take effect without reinstalling. `python -m
synthetic_panadapter` also works inside the development environment below.

For a desktop icon, run this from the `synthetic-panadapter` folder:

```
powershell -ExecutionPolicy Bypass -File scripts\create_shortcut.ps1
```

Double-click **Synthetic Panadapter** on the desktop to start the app without a console
window. If you move the folder, repeat the `pipx install` command with `--force` added, then
run the script again.

When you close the window the app saves the center frequency, bandwidth, DX spotters
choice, fade time, callsign, cluster, spotter lists and window size and position to
`%APPDATA%\synthetic-panadapter\settings.json`, and opens with them next time.
`--login`, `--local` and `--regional` override the saved values. Delete the file to return
to the defaults; a damaged or partly invalid file falls back to the defaults for the bad
fields. A window saved on a monitor that is no longer connected opens at the same size in
the default position.

The button at the top right shows the callsign the app logs in with; press it to change it. The
app sets its own filter on the cluster every time it connects, so include an SSID, such as
`-2`, that no other program uses. `--login YOURCALL` does the same from the command line.

Only one copy runs at a time: starting it again brings the open window forward. Two copies would
log in with the same callsign, and the cluster may refuse one. (`--sim` can run beside it.)

If a cluster is down, press **Spotters…** and choose another of the six; the app switches after a
second. The window says why a connection was lost, with the last line the cluster sent, if any. It
marks the group nearer your grid square, but you can use any of them.

To see your radio's frequency on the band map, run N1MM Logger+ on the same computer. In N1MM,
open **Config > Configure Ports… > Broadcast Data**, tick **Radio** and enter `127.0.0.1:12062`.
Green arrows on both scales then follow the radio, and its frequency appears above the map. Untick
**Show radio frequency** in the **Spotters…** window to turn it off.

While N1MM reports the radio, a left click tunes it: on a callsign to that spot's frequency, on
the empty map to the pointer, to the nearest 0.1 kHz. The click goes to N1MM, which tunes the
radio. Untick **Click to tune** in the **Spotters…** window to prevent this.

Add
`--local CALL,...` or `--regional CALL,...` to replace the spotter lists, or `--sim` to run
the real window on the built-in simulators with no network.

Outside the western US, name your own spotters:

```
synthetic-panadapter --local CALL1,CALL2 --regional CALL3,CALL4
```

Or let the app choose them. Press **Spotters…**, enter your grid square and press **Update** (it
downloads a week of data from reversebeacon.net, about a minute). Local becomes the active
spotters within 100 km and Regional those within 1,000 km, 13 at most. Every change in this window
takes effect at once and is saved; **Undo** takes back the latest one. You can also:

- see how many spots each spotter sent in the last 15 minutes, and when the last one came;
- remove a spotter, or add one by callsign; later searches respect both;
- save up to four grid squares, such as Home and Portable, and switch between them;
- copy the Local or Regional filter command for another program on an AR-Cluster 6 cluster;
- press **Update** whenever you like. It turns pale yellow, and the main window's **Spotters…**
  button shows an amber dot, 10 days after the last download. The app never downloads this data
  by itself.

Spotters are chosen by the same code as [spot_filt](https://github.com/jcarter-labs/spot_filt),
which does not need to be installed.

The app requests the spotters you list by name, plus all North American ones. Spotters
outside North America have not been tested live.

<p align="center">
  <img src="figures/screenshot-actual.png" alt="Synthetic Panadapter showing live RBN spots on the left and POTA spots on the right of a 14.020–14.080 MHz scale" width="360">
</p>

**RadCom readers:** the February 2027 article mentions a cluster selector; it is in the
**Spotters…** window. The window is newer than printed Figure 2, and duplicate
spots are removed by the app, not the cluster.

The app is the `synthetic_panadapter` package in `src/`. It separates the window and controls (`app.py`), the
NC7J client and line parser (`cluster_client.py`, `cluster_parser.py`), the POTA client
(`pota_client.py`), local de-duplication (`filtering.py`), spot fading (`fade.py`), the
frequency scale and label placement (`layout.py`), the command-line options (`config.py`)
and the spotter search (`spotter_search/`, `spotters_window.py`). Tkinter provides the window and draws the
band map on a canvas; the cluster uses a standard-library socket and POTA uses `urllib`. The only dependency is `tzdata`,
which Windows needs for time zones. The offline simulators and their recorded data are in
`src/synthetic_panadapter/sim/`.

## Key features

- CW only: live CW spots from the cluster on the left and CW POTA activators on the right.
  RTTY, FT8/FT4, SSB and spots with no mode are dropped.
- Local, Regional and Continental (NA) spotter choices in the *DX spotters* menu.
  Regional includes all Local spotters; Continental accepts any North American spotter.
  Switching is instant, with no reconnect.
- Adjustable center frequency and bandwidth, starting at 14.050 MHz with a 50 kHz span.
  Invalid entries are rejected and the previous value is kept.
- One DX label per station: reports from spotters outside the chosen set are dropped
  first, then reports of the same callsign within 300 Hz are merged in the app. NC7J's
  own duplicate suppression is left off, so a spotter outside the set can never hide a
  later Local or Regional spot.
- Column heads RBN and POTA, each with a status dot: green connected, amber connecting,
  red disconnected.
- Adjustable 5–15 minute spot fading, never below 35% before a spot expires. A new
  report of the same station restarts its fade.
  POTA spots stay at 35% for as long as POTA still lists the activation.
- Callsign labels that never overlap: crowded stations spread out and keep a leader line
  anchored to their exact frequency. Frequency labels fall on round values.
- Opens tall and narrow (375 × 1380) and resizes down to 300 × 600, with the scale and
  labels reflowing to fit.
- Right-click any callsign to copy it to the clipboard for logging or lookup.
- Sends BYE to log off NC7J when you close the window.
- Self-healing feeds: if NC7J drops the connection the app reconnects after 30 seconds, or
  after the delay NC7J asks for, and sends every setting again. POTA is polled every
  60 seconds; a failed poll shows red and retries.
- Network work runs in background threads, so the window never freezes waiting for data.
- Tolerates a PC clock that runs fast (future spot times count as fresh) and skips POTA
  rows with unreadable frequencies or times.

## Spotter lists

| Choice | Default spotters |
|---|---|
| Local | W6YX, AK6RI-1, N6TV |
| Regional | Local, plus K6FOD, WA7LNW, ND7K, K7CO, NG7M, N7VVX, N7TUG, KD7EFG, KW7MM, KW7MM-2 |
| Continental (NA) | Every North American spotter NC7J relays |

RBN spotters appear on the cluster as `CALL-#` (for example `AK6RI-1-#`); the app matches
them against the plain callsigns above.

## Development

From the repository folder, create the environment, install the app with its test tools, and
run the tests:

```
py -3.13 -m venv .venv
.venv\Scripts\python.exe -m pip install -e ".[dev]"
.venv\Scripts\python.exe -m pytest
```

`scripts/` holds developer and live-check scripts that are not installed with the app;
`tests/` holds the test suite.

## License

MIT. See `LICENSE`.
