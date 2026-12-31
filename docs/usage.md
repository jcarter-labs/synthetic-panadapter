# How to use it

[Callsign](#callsign) · [Band map](#band-map) · [Cluster](#cluster) · [Spotters](#spotters) ·
[Radio](#radio) · [Saved settings](#saved-settings)

## Callsign

Clusters require a callsign for login. The app asks for yours on first start. The button at the top
right shows it; press the button to change it.

The app sets its own filter on the cluster every time it connects, so include an SSID, such as
`-2`, that no other program uses.

Only one copy runs at a time, because a cluster may refuse a second login with the same callsign.
Starting the app again brings the open window forward.

## Band map

- Type a center frequency and a bandwidth to choose the part of the band you see.
- **DX spotters** chooses whose reports you see: Local, Regional or Continental (NA).
- **Fade time** sets how long a callsign stays, from 5 to 15 minutes.
- Right click a callsign to copy it, for example for a QRZ lookup.
- The dots beside RBN and POTA are green when connected, amber while connecting and red when
  disconnected.

## Cluster

Press **Spotters…** and choose one of six clusters: NC7J, W4MYA and K3LR in North America, or
G3FCA-8, EA1DX and DL2ND-8 in Europe. The app switches after a second. The window marks the group
nearer your grid square, but you can use any of them. If a connection is lost, it says why, with the
last line the cluster sent, if any.

## Spotters

The app starts with spotters for the western US:

| Choice | Default spotters |
|---|---|
| Local | W6YX, AK6RI-1, N6TV |
| Regional | Local, plus K6FOD, WA7LNW, ND7K, K7CO, NG7M, N7VVX, N7TUG, KD7EFG, KW7MM, KW7MM-2 |
| Continental (NA) | Every North American spotter the cluster relays |

To find the ones near you, press **Spotters…**, enter your grid square and press **Update**. It
downloads a week of data from reversebeacon.net, which takes about a minute. Local becomes the
active spotters within 100 km, and Regional those within 1,000 km, 13 at most. If there are none
within 100 km, Local is the same list as Regional.

Every change in this window takes effect at once and is saved; **Undo** takes back the latest one.
You can also:

- see how many spots each spotter sent in the last 15 minutes, and when the last one came;
- remove a spotter, or add one by callsign; later searches respect both;
- save up to four grid squares, such as Home and Portable, and switch between them;
- copy the Local or Regional filter command for another program on an AR-Cluster 6 cluster;
- press **Update** whenever you like. The app never downloads this data by itself. Ten days after
  the last download, the button turns pale yellow and the main window's **Spotters…** button shows
  an amber dot.

Spotters are chosen by the same code as [spot_filt](https://github.com/jcarter-labs/spot_filt),
which you do not need to install.

The app asks the cluster for the spotters you list by name, plus all North American ones. A filter
naming 13 spotters near London was tested live on the three European clusters on 28 December 2026:
all 13 sent spots, the same on each cluster. NC7J relayed European spotters too in a test the day
before.

## Radio

The app works with your radio through N1MM Logger+ on the same computer. In N1MM, open
**Config > Configure Ports… > Broadcast Data**, tick **Radio** and enter `127.0.0.1:12062`.

- **Follow:** green arrows on both scales mark the radio's frequency, which also appears above the
  map. Hollow arrows mark the transmit frequency in split. If the radio is tuned off the map, one
  arrow shows which way.
- **Tune:** left click a callsign to go to that spot's frequency, or the empty map to go to the
  pointer, to the nearest 0.1 kHz. The pointer is a cross while a click will tune.

Tuning was tested with an Elecraft K4 in CW; split was not. To turn either off, untick **Show radio
frequency** or **Click to tune** in the **Spotters…** window. Clicks tune only while N1MM reports the
radio's frequency.

## Saved settings

The app saves your settings to `%APPDATA%\synthetic-panadapter\settings.json` and uses them at the
next start: the frequency, bandwidth, spotter choice and fade time; your callsign, cluster, grid
squares, bands and spotter lists; the radio choices; and where the windows were.

Changes to the callsign, the radio choices and everything in the Spotters window are saved at once,
the rest when you close the app. Delete the file to return to the defaults. If part of it is
damaged, only that part returns to its default.
