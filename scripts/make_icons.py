#!/usr/bin/env python
"""Regenerate the PWA icons in static/ (a magnifier over a sun and hills)."""

from pathlib import Path

from PIL import Image, ImageDraw

STATIC = Path(__file__).resolve().parent.parent / "static"
TEAL, SAND, WHITE = "#0f766e", "#fbbf24", "#ffffff"


def icon(size: int) -> Image.Image:
    scale = 4
    s = size * scale
    img = Image.new("RGB", (s, s), TEAL)
    d = ImageDraw.Draw(img)
    cx, cy, r = s * 0.44, s * 0.44, s * 0.24
    stroke = int(s * 0.07)
    d.line([(cx + r * 0.7, cy + r * 0.7), (s * 0.80, s * 0.80)], fill=WHITE, width=stroke)
    d.ellipse(
        [s * 0.80 - stroke / 2, s * 0.80 - stroke / 2, s * 0.80 + stroke / 2, s * 0.80 + stroke / 2],
        fill=WHITE,
    )
    d.ellipse([cx - r, cy - r, cx + r, cy + r], fill="#134e4a", outline=WHITE, width=stroke)
    d.ellipse([cx + r * 0.05, cy - r * 0.55, cx + r * 0.50, cy - r * 0.10], fill=SAND)
    d.polygon(
        [(cx - r * 0.62, cy + r * 0.45), (cx - r * 0.15, cy - r * 0.2), (cx + r * 0.25, cy + r * 0.45)],
        fill=WHITE,
    )
    d.polygon(
        [(cx - r * 0.05, cy + r * 0.45), (cx + r * 0.3, cy + r * 0.05), (cx + r * 0.62, cy + r * 0.45)],
        fill="#99f6e4",
    )
    return img.resize((size, size), Image.LANCZOS)


if __name__ == "__main__":
    STATIC.mkdir(exist_ok=True)
    for size in (192, 512):
        icon(size).save(STATIC / f"icon-{size}.png")
    print("icons written to", STATIC)
