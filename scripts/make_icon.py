"""Draw the app icon: a frequency axis with RBN spots on the right, one highlighted.

  .venv/Scripts/python.exe scripts/make_icon.py [output.ico]

Each size is drawn separately so that lines stay visible at 16 px.
"""
import sys
from pathlib import Path

from PIL import Image, ImageDraw

OUT = Path(__file__).resolve().parents[1] / "src" / "synthetic_panadapter" / "app.ico"
SIZES = (16, 24, 32, 48, 64, 128, 256)
SS = 8                                          # supersampling factor
BG, AXIS, SPOT, HOT = "#0a4f4a", "#dfe8ef", "#8fd6c8", "#5be07a"
# (y, bar end x), as fractions of the icon size; fewer spots on the small sizes
SPOTS_LARGE = ((0.22, 0.70, SPOT), (0.41, 0.86, HOT), (0.60, 0.62, SPOT), (0.79, 0.76, SPOT))
SPOTS_SMALL = ((0.26, 0.74, SPOT), (0.50, 0.88, HOT), (0.74, 0.66, SPOT))


def draw(size: int) -> Image.Image:
    n = size * SS
    im = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    small = size < 48
    d.rounded_rectangle((0, 0, n - 1, n - 1), radius=n * 0.18, fill=BG)
    axis_x, half = n * 0.26, n * (0.045 if small else 0.025)
    d.rectangle((axis_x - half, n * 0.10, axis_x + half, n * 0.90), fill=AXIS)
    bar = n * (0.065 if small else 0.045)
    dot = n * (0.10 if small else 0.065)
    for y, x_end, color in SPOTS_SMALL if small else SPOTS_LARGE:
        d.rounded_rectangle((n * 0.42, y * n - bar, x_end * n, y * n + bar), radius=bar, fill=color)
        d.ellipse((axis_x - dot, y * n - dot, axis_x + dot, y * n + dot), fill=color)
    return im.resize((size, size), Image.LANCZOS)


def main(out: Path = OUT) -> None:
    images = [draw(s) for s in SIZES]
    images[-1].save(out, format="ICO", sizes=[(s, s) for s in SIZES], append_images=images[:-1])
    print(f"wrote {out}")


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else OUT)
