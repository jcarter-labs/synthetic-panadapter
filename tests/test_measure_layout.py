import json
import sys
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from scripts.measure_layout import client_box, compare, expected_at_size, expected_ticks, measure

ROOT = Path(__file__).resolve().parents[1]
SHOT = ROOT / "figures" / "screenshot.png"


@pytest.fixture(scope="module")
def shot_metrics():
    return measure(Image.open(SHOT))


def test_screenshot_scale_matches_hand_read_ticks(shot_metrics):
    # Tick rows read by zooming the screenshot (window y 292 … 1391), minus its 37-px title bar.
    assert shot_metrics["left_ticks"] == [255, 365, 585, 805, 1024, 1244, 1354]
    assert shot_metrics["px_per_khz"] == pytest.approx(21.975, abs=0.01)
    assert shot_metrics["span_khz"] == pytest.approx(50.0, abs=0.1)  # 50 kHz default bandwidth


def test_screenshot_canvas_and_fields(shot_metrics):
    # Canvas white interior, from raw pixel dumps: x 12..362, window y 276..1404 (client 239..1367).
    assert (shot_metrics["width"], shot_metrics["height"]) == (375, 1380)
    assert shot_metrics["canvas"] == [12, 239, 362, 1367]
    assert shot_metrics["axis_x"] == 70
    assert len(shot_metrics["fields"]) == 4  # center, bandwidth, spotters, fade
    assert [d[0] for d in shot_metrics["status_dots"]] == [16, 358]  # RBN left, POTA right


def test_screen_list_reproduces(shot_metrics):
    ref = json.loads((ROOT / "docs" / "design" / "screen_list.json").read_text(encoding="utf-8"))
    rows = compare(shot_metrics, ref)
    assert rows and all(ok for *_, ok in rows)


def test_compare_tolerance():
    ref = {"axis_x": 70, "canvas": [12, 276, 362, 1404], "px_per_khz": 22.0}
    assert all(ok for *_, ok in compare({"axis_x": 73, "canvas": [12, 276, 362, 1404], "px_per_khz": 22.2}, ref))
    rows = compare({"axis_x": 74, "canvas": [12, 276], "px_per_khz": 22.3}, ref)
    assert [ok for *_, ok in rows] == [False, False, False]


def test_measure_synthetic_image():
    """A drawn image with a known axis and ticks is measured exactly."""
    im = Image.new("RGB", (300, 800), (243, 246, 250))
    d = ImageDraw.Draw(im)
    d.rectangle([10, 100, 290, 780], fill=(255, 255, 255))
    d.rectangle([60, 120, 62, 760], fill=(180, 190, 204))
    for y in (120, 200, 360, 520, 680, 760):  # 5,10,10,10,10,5 kHz at 16 px/kHz
        d.rectangle([52, y, 58, y], fill=(133, 149, 170))
    m = measure(im)
    assert m["canvas"] == [10, 100, 290, 780]
    assert m["axis_x"] == 61
    assert m["left_ticks"] == [120, 200, 360, 520, 680, 760]
    assert m["px_per_khz"] == pytest.approx(16.0)


@pytest.mark.skipif(sys.platform != "win32", reason="window capture is Windows-only")
def test_capture_real_tk_window(tk_root):
    import tkinter as tk

    from scripts.measure_layout import capture_window

    root = tk.Toplevel(tk_root)
    root.title("measure-layout-capture-test")
    root.geometry("320x240+100+100")
    tk.Frame(root, bg="#ff0000", width=320, height=240).pack()
    root.update()
    root.after(300, root.quit)
    root.mainloop()
    try:
        im = capture_window("measure-layout-capture-test").convert("RGB")
    finally:
        root.destroy()
    w, h = im.size
    assert w >= 320 and h >= 240  # client area plus frame, at any DPI ≥ 100 %
    red = sum(1 for x in range(0, w, 4) for y in range(0, h, 4) if im.getpixel((x, y)) == (255, 0, 0))
    assert red > 0.5 * (w // 4) * (h // 4)


def test_measure_with_too_few_ticks_has_no_scale():
    im = Image.new("RGB", (300, 800), (243, 246, 250))
    d = ImageDraw.Draw(im)
    d.rectangle([10, 100, 290, 780], fill=(255, 255, 255))
    d.rectangle([60, 120, 62, 760], fill=(180, 190, 204))
    for y in (120, 760):
        d.rectangle([52, y, 58, y], fill=(133, 149, 170))
    m = measure(im)
    assert m["left_ticks"] == [120, 760] and "px_per_khz" not in m


def test_client_box_strips_title_bar_and_border():
    im = Image.new("RGB", (377, 1413), (90, 95, 103))               # 1-px dark border
    d = ImageDraw.Draw(im)
    d.rectangle([1, 1, 375, 30], fill=(243, 243, 243))             # title bar
    d.rectangle([1, 31, 375, 1411], fill=(243, 246, 250))          # client
    assert client_box(im) == (1, 31, 375, 1411)


def test_expected_at_size_is_identity_at_reference(shot_metrics):
    ref = json.loads((ROOT / "docs" / "design" / "screen_list.json").read_text(encoding="utf-8"))
    exp = expected_at_size(ref, ref["width"], ref["height"])
    assert all(ok for *_, ok in compare(shot_metrics, exp))


def test_expected_at_size_resized():
    ref = json.loads((ROOT / "docs" / "design" / "screen_list.json").read_text(encoding="utf-8"))
    e = expected_at_size(ref, 320, 800)
    assert e["canvas"] == [12, 239, 307, 787]
    assert e["status_dots"][1][0] == 303
    assert e["fields"][1] == [164.5, 125, 309, 154]
    # 519 px for 50 kHz = 10.38 px/kHz → 20 kHz step: 14060, 14040 plus both ends
    assert e["left_ticks"] == [255, 411, 618, 774]


def test_expected_ticks_reproduce_screenshot():
    got = expected_ticks(255, 1354, 50, 14050)
    assert got == pytest.approx([255, 365, 585, 805, 1024, 1244, 1354], abs=1)
