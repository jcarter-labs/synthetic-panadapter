# Key features

## Which spots you see

- CW only. RTTY, FT8/FT4, SSB and spots with no mode are dropped.
- **DX spotters** switches between Local, Regional and Continental (NA) at once, without
  reconnecting. Regional includes all Local spotters.
- Reports of the same callsign within 300 Hz are merged into one label. The app does this itself,
  after dropping spotters outside your choice, so one of those can never hide a Local or Regional
  report.
- An RBN spot fades over 5 to 15 minutes, never below 35% before it expires. A new report of the
  same station restarts its fade. A POTA spot stays at 35% for as long as POTA lists the activation.

## How they are drawn

- Callsigns never overlap. Crowded stations spread out, each with a line to its exact frequency.
- Frequency labels fall on round values.
- The window opens tall and narrow (375 × 1380) and shrinks to 300 × 600; the scale and callsigns
  adjust to fit.
- The center frequency and bandwidth start at 14.050 MHz and 50 kHz. An invalid entry is rejected
  and the previous value kept.

## Your radio and your spotters

- The map shows your radio's frequency from N1MM Logger+, and a left click tunes it.
- The Spotters window finds active RBN receivers near a grid square and shows how recently each was
  heard.
- There are six clusters to choose from in North America and Europe.

## When something goes wrong

- If the cluster drops the connection, the app reconnects after 30 seconds, or after the delay the
  cluster asks for, and sets everything up again.
- POTA is checked every 60 seconds. A failed check shows a red dot, and the app tries again.
- The window stays responsive while it waits for the network.
- A PC clock that runs fast does not hide spots, and unreadable POTA entries are skipped.
- The app logs off the cluster when you close it.
