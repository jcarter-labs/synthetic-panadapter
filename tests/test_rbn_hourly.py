"""RBN archive hourly counter, on a small in-memory archive (no network)."""
import zipfile

from scripts.rbn_hourly import hourly_counts, rows_from_zip, table

HEADER = "callsign,de_pfx,de_cont,freq,band,dx,dx_pfx,dx_cont,mode,db,date,speed,tx_mode\n"
ROWS = [
    "N6TV,K,NA,14025.1,20m,K1A,K,NA,CQ,20,2026-12-07 18:01:02,25,CW",
    "N6TV-#,K,NA,14030.0,20m,K1B,K,NA,CQ,12,2026-12-07 18:59:59,22,CW",
    "N6TV,K,NA,14074.0,20m,K1C,K,NA,CQ,-5,2026-12-07 18:10:00,0,FT8",     # not CW
    "N6TV,K,NA,7025.0,40m,K1D,K,NA,CQ,15,2026-12-07 03:00:00,20,CW",      # not 20m
    "W6YX,K,NA,14025.0,20m,K1E,K,NA,CQ,30,2026-12-07 18:00:00,25,CW",     # other spotter
    "N6TVX,K,NA,14025.0,20m,K1F,K,NA,CQ,30,2026-12-07 18:00:00,25,CW",    # not N6TV
    "N6TV,K,NA,14100.0,20m,4X6TU,4X,AS,BEACON,9,2026-12-07 18:30:00,22,CW",   # beacon: still CW
    "N6TV,K,NA,14040.0,20m,K1G,K,NA,CQ,9,2026-12-07 23:30:00,18,CW",
    "N6TV,K,NA,14040.0,20m,K1H,K,NA,CQ,9,bad date,18,CW",                 # skipped
]


def test_hourly_counts_from_zip(tmp_path):
    z = tmp_path / "20261207.zip"
    with zipfile.ZipFile(z, "w") as f:
        f.writestr("20261207.csv", HEADER + "\n".join(ROWS) + "\n")
    counts = hourly_counts(rows_from_zip(z), "N6TV")
    assert dict(counts) == {18: 3, 23: 1}


def test_table_shows_pacific_hour():
    out = table(hourly_counts([], "N6TV"), "20261207").splitlines()
    assert out[0] == "UTC   PST   spots"
    assert out[1].startswith("00z  16h")      # 00z on 7 Dec is 16:00 PST on 6 Dec
    assert out[-1] == "total 0"
