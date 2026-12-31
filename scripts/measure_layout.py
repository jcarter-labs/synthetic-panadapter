"""Measure the bandmap window's layout from pixels and compare it with the screen list.

Usage:
  python scripts/measure_layout.py figures/screenshot.png            # measure an image
  python scripts/measure_layout.py --window "DX Spotter"              # capture a live window
  python scripts/measure_layout.py IMAGE --compare docs/design/screen_list.json [--tol 3]

Everything is measured from pixels; nothing is read from the app.
Coordinates are client-area pixels: the title bar and window border are stripped first.
"""
from __future__ import annotations

import argparse
import json
import sys
from dataclasses import dataclass
from pathlib import Path

from PIL import Image

# Palette from figures/screenshot.png
BG = (243, 246, 250)
CANVAS = (255, 255, 255)
AXIS = (180, 190, 204)
ENTRY_BORDER = (200, 210, 223)
TEAL = (10, 118, 110)
STATUS_GREEN = (30, 158, 74)


def _near(c, t, d):
    return abs(c[0] - t[0]) <= d and abs(c[1] - t[1]) <= d and abs(c[2] - t[2]) <= d


def _dark(c, limit=720):
    return c[0] + c[1] + c[2] < limit


@dataclass
class Blob:
    x0: int
    y0: int
    x1: int
    y1: int
    n: int

    @property
    def cx(self) -> float:
        return (self.x0 + self.x1) / 2

    @property
    def cy(self) -> float:
        return (self.y0 + self.y1) / 2


def blobs(mask: set[tuple[int, int]]) -> list[Blob]:
    """4-connected components of a pixel set."""
    seen: set[tuple[int, int]] = set()
    out = []
    for p in mask:
        if p in seen:
            continue
        stack = [p]
        seen.add(p)
        xs, ys = [], []
        while stack:
            x, y = stack.pop()
            xs.append(x)
            ys.append(y)
            for q in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                if q in mask and q not in seen:
                    seen.add(q)
                    stack.append(q)
        out.append(Blob(min(xs), min(ys), max(xs), max(ys), len(xs)))
    return sorted(out, key=lambda b: (b.y0, b.x0))


def _runs(flags: list[bool], min_len: int) -> list[tuple[int, int]]:
    """(start, end_inclusive) of True runs at least min_len long."""
    out, start = [], None
    for i, f in enumerate(flags + [False]):
        if f and start is None:
            start = i
        elif not f and start is not None:
            if i - start >= min_len:
                out.append((start, i - 1))
            start = None
    return out


def client_box(im: Image.Image) -> tuple[int, int, int, int]:
    """(x0, y0, x1, y1) of the client area: strips the title bar (243,243,243 on Win11)
    and any 1-px window border, so screenshots from different frames compare equally."""
    im = im.convert("RGB")
    W, H = im.size
    px = im.load()
    xs = [W // 3, W // 2, (2 * W) // 3]
    y0 = next((y for y in range(H // 4) if sum(_near(px[x, y], BG, 1) for x in xs) >= 2), 0)
    row = y0 + 3
    x0 = next((x for x in range(W) if _near(px[x, row], BG, 1)), 0)
    x1 = next((x for x in range(W - 1, -1, -1) if _near(px[x, row], BG, 1)), W - 1)
    # bottom: the middle column (window corners are rounded on Windows 11)
    y1 = next((y for y in range(H - 1, y0, -1) if _near(px[W // 2, y], BG, 1)), H - 1)
    return x0, y0, x1, y1


def measure(im: Image.Image) -> dict:
    """Return the layout metrics of a window image, in client-area coordinates."""
    im = im.convert("RGB")
    x0, y0, x1, y1 = client_box(im)
    im = im.crop((x0, y0, x1 + 1, y1 + 1))
    W, H = im.size
    px = im.load()
    m: dict = {"width": W, "height": H}

    # Canvas: the longest vertical run of white in the middle column gives the rows;
    # first/last white pixel on its middle row gives the columns.
    mid = W // 2
    vr = _runs([_near(px[mid, y], CANVAS, 4) or not _near(px[mid, y], BG, 6) for y in range(H)], 200)
    vy0, vy1 = max(vr, key=lambda r: r[1] - r[0])
    ymid = (vy0 + vy1) // 2
    wx = [x for x in range(W) if _near(px[x, ymid], CANVAS, 2)]
    cx0, cx1 = wx[0], wx[-1]
    # rows: white run of the middle column (corners are rounded, so not the edge column)
    wy = [y for y in range(vy0, vy1 + 1) if _near(px[mid, y], CANVAS, 2)]
    cy0, cy1 = wy[0], wy[-1]
    m["canvas"] = [cx0, cy0, cx1, cy1]

    # Axis: column inside the left third of the canvas with the most axis-colored pixels.
    best = max(
        range(cx0, cx0 + (cx1 - cx0) // 3),
        key=lambda x: sum(_near(px[x, y], AXIS, 6) for y in range(cy0, cy1)),
    )
    axis_cols = [x for x in range(best - 3, best + 4)
                 if sum(_near(px[x, y], AXIS, 6) for y in range(cy0, cy1)) > (cy1 - cy0) // 2]
    ax = round(sum(axis_cols) / len(axis_cols))
    ay = [y for y in range(cy0, cy1 + 1) if _near(px[ax, y], AXIS, 6) or _dark(px[ax, y], 600)]
    m["axis_x"] = ax
    m["axis_y"] = [min(ay), max(ay)]

    # Left ticks: dark runs just left of the axis (labelled ticks).
    tl = [y for y in range(m["axis_y"][0], m["axis_y"][1] + 1) if sum(_dark(px[x, y]) for x in range(ax - 9, ax - 2)) >= 6]
    m["left_ticks"] = [round((a + b) / 2) for a, b in _runs([y in tl for y in range(H)], 1)]
    t = m["left_ticks"]
    inner = t[1:-1]
    if len(inner) >= 2:
        # inner ticks are every 10 kHz; spacing → px per kHz
        step = (inner[-1] - inner[0]) / (len(inner) - 1)
        m["px_per_khz"] = round(step / 10, 3)
        m["span_khz"] = round((t[-1] - t[0]) / (step / 10), 2)

    # Entry/combobox/spinbox frames above the canvas: long horizontal border runs.
    frames = []
    for y in range(cy0):
        for a, b in _runs([_near(px[x, y], ENTRY_BORDER, 8) or _near(px[x, y], TEAL, 30) for x in range(W)], 120):
            frames.append((y, a, b))
    rects = []
    used = set()
    for i, (y, a, b) in enumerate(frames):
        if i in used:
            continue
        for j in range(i + 1, len(frames)):
            y2, a2, b2 = frames[j]
            if j not in used and abs(a2 - a) <= 2 and abs(b2 - b) <= 2 and 20 <= y2 - y <= 40:
                rects.append([a, y, b, y2])
                used.update({i, j})
                break
    m["fields"] = sorted(rects, key=lambda r: (r[1], r[0]))

    # Status dots: green blobs between the last field and the canvas.
    top = max((r[3] for r in rects), default=0)
    g = {(x, y) for y in range(top + 1, cy0) for x in range(W) if _near(px[x, y], STATUS_GREEN, 40)}
    dots = [b for b in blobs(g)
            if b.x1 - b.x0 >= 8 and abs((b.x1 - b.x0) - (b.y1 - b.y0)) <= 2
            and b.n >= 0.6 * (b.x1 - b.x0 + 1) * (b.y1 - b.y0 + 1)]
    m["status_dots"] = [[round(b.cx), round(b.cy), b.x1 - b.x0 + 1] for b in dots]

    # Readout: teal pixels between the heading and the first field.
    f0 = rects[0][1] if rects else cy0
    # Left of "MHz" only: smoothed button text further right can match TEAL by chance.
    tp = [(x, y) for y in range(f0 - 80, f0 - 20) for x in range(min(W, 168)) if _near(px[x, y], TEAL, 40)]
    if tp:
        m["readout"] = [min(p[0] for p in tp), min(p[1] for p in tp), max(p[0] for p in tp), max(p[1] for p in tp)]
    return m


def compare(got: dict, ref: dict, tol: int = 3) -> list[tuple[str, object, object, bool]]:
    """Flatten both metric dicts and compare numbers within ±tol px (px_per_khz within 1%)."""
    rows = []

    def walk(key, r, g):
        if isinstance(r, list):
            if not isinstance(g, list) or len(g) != len(r):
                rows.append((key, r, g, False))
                return
            for i, (ri, gi) in enumerate(zip(r, g)):
                walk(f"{key}[{i}]", ri, gi)
        elif isinstance(r, (int, float)):
            if g is None:
                rows.append((key, r, g, False))
            elif key in ("px_per_khz", "span_khz"):
                rows.append((key, r, g, abs(g - r) <= abs(r) * 0.01))
            else:
                rows.append((key, r, g, abs(g - r) <= tol))

    for k, r in ref.items():
        if k.startswith("_"):
            continue
        walk(k, r, got.get(k))
    return rows


NICE_STEPS_KHZ = (0.5, 1, 2, 5, 10, 20, 50, 100, 200, 500)


def expected_ticks(y_first: float, y_last: float, span_khz: float, center_khz: float,
                   min_label_px: float = 150.0, min_end_gap_px: float = 40.0) -> list[int]:
    """Labelled tick rows by the masterplan rule: smallest nice step spaced >= 150 px,
    plus both span ends unless within 40 px of a stepped tick. Top (high kHz) first."""
    ppk = (y_last - y_first) / span_khz
    hi = center_khz + span_khz / 2
    step = next((s for s in NICE_STEPS_KHZ if s * ppk >= min_label_px), NICE_STEPS_KHZ[-1])
    lo = hi - span_khz
    k = -(-lo // step) * step
    ys = []
    while k <= hi + 1e-9:
        ys.append(y_first + (hi - k) * ppk)
        k += step
    for end in (y_first, y_last):
        if all(abs(end - y) >= min_end_gap_px for y in ys):
            ys.append(end)
    return sorted(round(y) for y in set(ys))


def expected_at_size(ref: dict, w: int, h: int) -> dict:
    """Screen-list values for a client area of w x h, derived from the reference by the
    layout's resize rules: margins fixed, columns split at w/2, scale stretches to height.
    At the reference size it returns the reference values."""
    W, H = ref["width"], ref["height"]
    dx, dy = w - W, h - H
    (l1, r1), (l2, r2) = ref["fields"][0:2], ref["fields"][2:4]

    def col(f, left):
        # left column: x0 fixed, x1 moves with w/2; right column: x0 moves with w/2, x1 with w
        return [f[0], f[1], f[2] + dx / 2, f[3]] if left else [f[0] + dx / 2, f[1], f[2] + dx, f[3]]

    first, last = ref["left_ticks"][0], ref["left_ticks"][-1] + dy
    return {
        "width": w, "height": h,
        "canvas": [ref["canvas"][0], ref["canvas"][1], ref["canvas"][2] + dx, ref["canvas"][3] + dy],
        "axis_x": ref["axis_x"],
        "axis_y": [ref["axis_y"][0], ref["axis_y"][1] + dy],
        "left_ticks": expected_ticks(first, last, 50.0, 14050.0),
        "fields": [col(l1, True), col(r1, False), col(l2, True), col(r2, False)],
        "status_dots": [ref["status_dots"][0], [ref["status_dots"][1][0] + dx, *ref["status_dots"][1][1:]]],
        "readout": ref["readout"],
    }


def capture_window(title: str) -> Image.Image:
    """Render a top-level window's client area to an image with PrintWindow (Windows).
    Uses the window's own pixels, so other windows, screen dimming or monitor position
    cannot leak into the capture (screen grabs did, 2026-12-07)."""
    import ctypes
    from ctypes import wintypes

    user32, gdi32 = ctypes.windll.user32, ctypes.windll.gdi32
    hwnd = user32.FindWindowW(None, title)
    if not hwnd:
        raise RuntimeError(f"window not found: {title!r}")
    rc = wintypes.RECT()
    user32.GetClientRect(hwnd, ctypes.byref(rc))
    w, h = rc.right - rc.left, rc.bottom - rc.top
    hdc_win = user32.GetDC(hwnd)
    hdc = gdi32.CreateCompatibleDC(hdc_win)
    bmp = gdi32.CreateCompatibleBitmap(hdc_win, w, h)
    old = gdi32.SelectObject(hdc, bmp)
    try:
        PW_CLIENTONLY = 1   # PW_RENDERFULLCONTENT (2) resampled borders by ~0.5 px; GDI path is exact
        if not user32.PrintWindow(hwnd, hdc, PW_CLIENTONLY):
            raise RuntimeError("PrintWindow failed")

        class BITMAPINFOHEADER(ctypes.Structure):
            _fields_ = [("biSize", wintypes.DWORD), ("biWidth", wintypes.LONG), ("biHeight", wintypes.LONG),
                        ("biPlanes", wintypes.WORD), ("biBitCount", wintypes.WORD),
                        ("biCompression", wintypes.DWORD), ("biSizeImage", wintypes.DWORD),
                        ("biXPelsPerMeter", wintypes.LONG), ("biYPelsPerMeter", wintypes.LONG),
                        ("biClrUsed", wintypes.DWORD), ("biClrImportant", wintypes.DWORD)]

        bih = BITMAPINFOHEADER(ctypes.sizeof(BITMAPINFOHEADER), w, -h, 1, 32, 0, 0, 0, 0, 0, 0)
        buf = ctypes.create_string_buffer(w * h * 4)
        gdi32.GetDIBits(hdc, bmp, 0, h, buf, ctypes.byref(bih), 0)
        return Image.frombuffer("RGB", (w, h), buf, "raw", "BGRX", 0, 1).copy()
    finally:
        gdi32.SelectObject(hdc, old)
        gdi32.DeleteObject(bmp)
        gdi32.DeleteDC(hdc)
        user32.ReleaseDC(hwnd, hdc_win)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description="Measure window layout from pixels.")
    p.add_argument("image", nargs="?")
    p.add_argument("--window")
    p.add_argument("--save")
    p.add_argument("--compare")
    p.add_argument("--tol", type=int, default=3)
    a = p.parse_args(argv)
    im = capture_window(a.window) if a.window else Image.open(a.image)
    if a.save:
        im.save(a.save)
    got = measure(im)
    if not a.compare:
        print(json.dumps(got, indent=1))
        return 0
    ref = json.loads(Path(a.compare).read_text(encoding="utf-8"))
    rows = compare(got, ref, a.tol)
    for k, r, g, ok in rows:
        print(f"{'PASS' if ok else 'FAIL'}  {k:22} ref={r}  got={g}")
    fails = sum(not ok for *_, ok in rows)
    print(f"{len(rows) - fails}/{len(rows)} PASS")
    return 0 if fails == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
