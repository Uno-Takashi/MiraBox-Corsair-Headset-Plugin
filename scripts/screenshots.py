"""Render the documentation images into docs/images from the plugin's own drawing code.

    uv run python scripts/screenshots.py

- knob-states.png  control bar segments (2x): the volume and the battery in several states
- key-states.png   key faces (2x): the same, and the key presses
- icons.png        the plugin, category and action icons
"""

from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from corsair_headset.adapters import render  # noqa: E402
from corsair_headset.adapters.render import Picture  # noqa: E402

OUT = ROOT / "docs" / "images"
# (picture, caption under it)
STATES = [
    (Picture("HS80", 45, percent=76), "Reading"),
    (Picture("HS80", 47, percent=76), "Turned right"),
    (Picture("HS80", 45, muted=True, percent=76), "Muted (pressed)"),
    (Picture("HS80", 30, percent=9), "Low battery"),
    (Picture("HS80", 100, percent=42, charging=True), "Charging"),
    (Picture("Headset", 45, percent=76), 'Label "Headset"'),
]
MORE_KNOB = [
    (Picture("HS80", 45, percent=None, headset_off=True), "Headset off"),
    (Picture("HS80", None, percent=76, note="NO OUTPUT"), "No audio output"),
    (Picture("Headset", None), "No reading yet"),
]
MORE_KEY = [
    (Picture("HS80", 46, percent=76, caption="VOLUME UP"), "Volume up"),
    (Picture("HS80", 44, percent=76, caption="VOLUME DOWN"), "Volume down"),
    (Picture("HS80", 45, percent=None, headset_off=True), "Headset off"),
    (Picture("HS80", None, percent=76, note="NO OUTPUT"), "No audio output"),
    (Picture("Headset", None), "No reading yet"),
]
SCALE = 2
GAP = 24
CAPTION = 28
BACKGROUND = (24, 24, 28, 255)


def caption(d: ImageDraw.ImageDraw, x: float, y: float, width: float, text: str) -> None:
    font = ImageFont.load_default(size=13 * SCALE)
    tw = d.textlength(text, font=font)
    d.text((x + (width - tw) / 2, y), text, font=font, fill=(200, 200, 205, 255))


def sheet(draw, size: tuple[int, int], rows: list[list[tuple[Picture, str]]], name: str) -> None:
    w, h = size[0] * SCALE, size[1] * SCALE
    columns = max(len(r) for r in rows)
    row_height = h + CAPTION * SCALE
    img = Image.new("RGBA", (GAP + columns * (w + GAP), GAP + len(rows) * (row_height + GAP // 2)), BACKGROUND)
    d = ImageDraw.Draw(img)
    for j, row in enumerate(rows):
        y = GAP + j * (row_height + GAP // 2)
        for i, (picture, text) in enumerate(row):
            tile = draw(picture).resize((w, h), Image.LANCZOS)
            face = Image.new("RGBA", (w, h), (0, 0, 0, 255))  # the device's black screen
            face.alpha_composite(tile)
            x = GAP + i * (w + GAP)
            img.alpha_composite(face, (x, y))
            caption(d, x, y + h + 8, w, text)
    img.save(OUT / name, optimize=True)


def icons() -> None:
    folder = ROOT / "com.unotakashi.corsairheadset.sdPlugin" / "static" / "img"
    names = ["plugin.png", "category.png", "icon-knob.png", "icon-key.png"]
    tiles = [Image.open(folder / n).convert("RGBA") for n in names]
    img = Image.new("RGBA", (GAP + sum(t.width + GAP for t in tiles), GAP * 2 + 144), BACKGROUND)
    x = GAP
    for t in tiles:
        img.alpha_composite(t, (x, GAP + (144 - t.height) // 2))
        x += t.width + GAP
    img.save(OUT / "icons.png", optimize=True)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    sheet(render.draw_knob, render.KNOB_SIZE, [STATES, MORE_KNOB], "knob-states.png")
    sheet(render.draw_key, render.KEY_SIZE, [STATES, MORE_KEY], "key-states.png")
    icons()
    print(f"wrote docs images to {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
