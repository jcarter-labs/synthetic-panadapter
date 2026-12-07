import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from check_reachability import pota_field_summary  # noqa: E402


def test_pota_field_summary_unions_fields():
    spots = [
        {"activator": "N6SVA", "frequency": "14074.0"},
        {"activator": "AE0YM", "spotTime": "2026-12-07T18:00:00"},
    ]
    assert pota_field_summary(spots) == (2, ["activator", "frequency", "spotTime"])


def test_pota_field_summary_empty():
    assert pota_field_summary([]) == (0, [])
