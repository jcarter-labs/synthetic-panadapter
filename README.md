# Synthetic Panadapter

A Windows 11 band map of live CW activity: stations heard by the Reverse Beacon Network (RBN)
near you, beside Parks on the Air (POTA) activators, on one frequency scale.

![Two windows side by side. Left: a 20 m band map, 14,020 to 14,070 kHz, with green arrows at the radio's frequency, 14,048.30 kHz. Right: the Spotters window, listing nearby RBN spotters with distance, uptime and spots per day.](figures/app-windows.png)

*Left: the band map. RBN spots join the left scale and POTA activators the right; paler calls are
older, and the green arrows mark your radio's frequency. Right: the Spotters window, where you
choose the cluster and the spotters.*

## What it does for you

- **Shows what can be heard near you.** Spots come from RBN receivers around your grid square, not
  from the whole world.
- **Puts RBN and POTA on one scale**, so you can see a park activator beside the rest of the band.
- **Shows age at a glance.** Callsigns fade over 5 to 15 minutes.
- **Stays readable when the band is crowded.** Callsigns spread out, each joined to its exact
  frequency.
- **Tunes your radio.** Left click a callsign to go there; right click to copy it for a lookup.

## Added since the RadCom article was written

- **Run it from anywhere** with one command, `synthetic-panadapter`, or a desktop icon.
- **Spotter search and editor:** find the active spotters near any grid square, then add or remove
  them by callsign.
- **Two-way CAT control through N1MM Logger+:** the map follows your radio, and a click tunes it.

## Get started

You need Windows 11, Python 3.13 and a callsign. [Install it](docs/install.md), then run:

```
synthetic-panadapter
```

To try it with no network or callsign, run `synthetic-panadapter --sim`.

## Documentation

- [Install](docs/install.md): Python, pipx, the desktop icon, updating
- [How to use it](docs/usage.md): callsign, clusters, spotters, radio control, saved settings
- [Command line](docs/command-line.md): typical commands and the `--help` text
- [Key features](docs/features.md): exactly how spots are chosen, merged, faded and drawn
- [Development](docs/development.md): code layout and tests

## RadCom readers

This app accompanies "A synthetic panadapter built with agentic AI" (RadCom, February 2027,
pp 24–27); the write-up is in [radcom-ai](https://github.com/jcarter-labs/radcom-ai). The cluster
selector the article mentions is in the **Spotters…** window. The app's window is newer than printed
Figure 2, and the app, not the cluster, removes duplicate spots.

## License

MIT. See [LICENSE](LICENSE).
