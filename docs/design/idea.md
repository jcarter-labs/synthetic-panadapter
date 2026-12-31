# Idea

Transcribed from `figures/idea-clean.png`.

My app is a graphical bandmap like N1MM. It uses local spotters from an RBN AR6 cluster to display locally received DE spots from anywhere DX on a linear frequency scale, indicating each spot's callsign with a leader line to the frequency, and relies on the deduplication from the cluster.

It also displays POTA.app spots, obtained through its API, on the right-hand frequency scale.

It should have controls like those in the screenshot, and the window should be resizable. There should be an adjustable fading time so that spots captured 5–15 minutes ago should be faded over time.

You should be able to click a callsign, which copies it to the clipboard so it can be pasted into a logger or QRZ.com for callsign lookup.

It should be built on Windows for Windows 11. I should be able to set the center frequency in MHz and the bandwidth in kHz, with a default of 50 kHz.

The cluster that you should use is NC7J. The local spotters are W6YX, AK6RI-1, and N6TV; the regional spotters are K6FOD, WA7LNW, ND7K, K7CO, NG7M, N7VVX, N7TUG, KD7EFG, KW7MM, KW7MM-2, and the local spotters list. Spotter location selection should be as shown in the screenshot.
