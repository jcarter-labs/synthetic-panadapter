# Command line

You need no options for normal use: the app remembers your settings. An option given here replaces
the saved value.

## Typical commands

Start the app:

```
synthetic-panadapter
```

Try it on the built-in simulators, with no network and no callsign:

```
synthetic-panadapter --sim
```

Log in with a particular callsign:

```
synthetic-panadapter --login YOURCALL-2
```

Name your own spotters, without the search in the **Spotters…** window:

```
synthetic-panadapter --local CALL1,CALL2 --regional CALL3,CALL4
```

RBN spotters appear on the cluster as `CALL-#`, for example `AK6RI-1-#`. Leave out the `-#`.

## `synthetic-panadapter --help`

```
usage: synthetic-panadapter [-h] [--local CALL[,CALL...]]
                            [--regional CALL[,CALL...]] [--login LOGIN]
                            [--sim]

DX Spotter bandmap

options:
  -h, --help            show this help message and exit
  --local CALL[,CALL...]
                        replace the Local spotter list
  --regional CALL[,CALL...]
                        replace the regional-only spotter list (Regional =
                        Local + these)
  --login LOGIN         your callsign for the cluster login (asked for on
                        first start if left out)
  --sim                 use local simulators instead of the cluster and POTA
```
