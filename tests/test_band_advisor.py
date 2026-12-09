from datetime import datetime, timezone

import pytest

from synthetic_panadapter.band_advisor import CM87_TZ, most_open_band


@pytest.mark.parametrize(
    "hour,band",
    [(0, 80), (4, 80), (5, 40), (6, 40), (7, 20), (9, 20), (10, 15), (13, 15),
     (14, 20), (16, 20), (17, 40), (19, 40), (20, 80), (23, 80)],
)
def test_local_hour_to_band(hour, band):
    assert most_open_band(datetime(2026, 12, 7, hour, 30, tzinfo=CM87_TZ))[0] == band


def test_utc_input_converted_to_cm87_local():
    # 19:30 UTC on 2026-12-07 is 11:30 PST → midday → 15 m
    assert most_open_band(datetime(2026, 12, 7, 19, 30, tzinfo=timezone.utc)) == (15, 21030.0)
