# Development

From the repository folder, create the environment, install the app with its test tools, and run
the tests:

```
py -3.13 -m venv .venv
.venv\Scripts\python.exe -m pip install -e ".[dev]"
.venv\Scripts\python.exe -m pytest
```

The tests use no network beyond this computer. The installed app runs from the same folder, so code
changes take effect at the next start.

## Folders

| Folder | Contents |
|---|---|
| `src/synthetic_panadapter/` | the app |
| `src/synthetic_panadapter/sim/` | offline simulators of the cluster, POTA and N1MM, with recorded data |
| `src/synthetic_panadapter/spotter_search/` | the spotter search, shared with spot_filt |
| `tests/` | the test suite |
| `scripts/` | the desktop icon script, and developer and live checks |
| `figures/` | pictures, including the reference for the layout check |
| [`docs/design/`](design/README.md) | the original idea and plan the app was built from |

## Modules

| Module | Does |
|---|---|
| `app.py` | main window and controls |
| `spotters_window.py`, `callsign_window.py` | the other windows |
| `cluster_client.py`, `cluster_parser.py`, `clusters.py` | cluster connection, spot lines, the six clusters |
| `pota_client.py` | POTA |
| `radio_client.py` | radio frequency and tuning, through N1MM |
| `filtering.py`, `fade.py` | merging reports, fading |
| `layout.py` | frequency scale and callsign placement |
| `config.py`, `settings.py` | command-line options, saved settings |
| `single_instance.py` | one copy at a time |

Tkinter draws the windows. The only dependency is `tzdata`, which Windows needs for time zones.
