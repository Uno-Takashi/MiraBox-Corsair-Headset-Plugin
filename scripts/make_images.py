"""Draw the plugin's static images into com.unotakashi.corsairheadset.sdPlugin/static/img.

    uv run python scripts/make_images.py

- plugin.png      144 x 144  plugin icon: a headset painted with a cyan -> violet -> pink gradient
- category.png     56 x 56   category icon in the action list (white line)
- icon-knob.png    72 x 72   action icons in the action list (white line)
- icon-key.png     72 x 72
- knob.png        176 x 112  what a knob shows before the first reading (adapters/render)
- key.png         144 x 144  what a key shows before the first reading
"""

from __future__ import annotations

import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from corsair_headset.adapters import render  # noqa: E402

OUT = ROOT / "com.unotakashi.corsairheadset.sdPlugin" / "static" / "img"
S = 4
WHITE = (255, 255, 255, 255)


def headset_outline(size: int, box: tuple[float, float, float, float], width: float, color=WHITE) -> Image.Image:
    """A headset (head band, two ear cups, a microphone boom) in `box` of a size x size picture, on transparent."""
    img = Image.new("RGBA", (size * S, size * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    line = round(width * S)
    cup_w, cup_top = w * 0.26, y0 + h * 0.5
    band = [(x0 + cup_w / 2) * S, y0 * S, (x1 - cup_w / 2) * S, (y0 + h * 1.0) * S]
    d.arc(band, start=180, end=360, fill=color, width=line)
    for cx in (x0, x1 - cup_w):
        d.rounded_rectangle(
            [cx * S, cup_top * S, (cx + cup_w) * S, (y1 - h * 0.08) * S],
            radius=cup_w * 0.42 * S,
            outline=color,
            width=line,
        )
    # the microphone boom from the left cup towards the mouth
    mx, my = x0 + cup_w / 2, y1 - h * 0.08
    boom = [(mx - w * 0.05) * S, (my - h * 0.3) * S, (mx + w * 0.55) * S, (y1 + h * 0.02) * S]
    d.arc(boom, start=110, end=170, fill=color, width=round(width * 0.85 * S))
    tip_x, tip_y, r = mx + w * 0.3, y1 - h * 0.005, width * 1.05
    d.arc(boom, start=90, end=112, fill=color, width=round(width * 0.85 * S))
    d.ellipse([(tip_x - r) * S, (tip_y - r) * S, (tip_x + r) * S, (tip_y + r) * S], fill=color)
    return img


def gradient(size: int, stops) -> Image.Image:
    """A diagonal gradient through `stops`, top-left to bottom-right."""
    ramp = Image.linear_gradient("L").rotate(45, resample=Image.BICUBIC, expand=True)
    k = ramp.width
    ramp = ramp.crop((k // 4, k // 4, k - k // 4, k - k // 4)).resize((size, size), Image.BICUBIC)
    n = len(stops) - 1

    def color(v: int):
        t = v / 255 * n
        i = min(int(t), n - 1)
        f = t - i
        return tuple(round(a + (b - a) * f) for a, b in zip(stops[i], stops[i + 1], strict=True))

    table = [color(v) for v in range(256)]
    bands = [ramp.point([c[i] for c in table]) for i in range(3)]
    return Image.merge("RGB", bands).convert("RGBA")


def plugin_icon() -> Image.Image:
    size = 144
    bg = Image.new("RGBA", (size * S, size * S), (12, 10, 26, 255))
    glow = Image.new("L", bg.size, 0)
    ImageDraw.Draw(glow).ellipse([22 * S, 18 * S, 122 * S, 118 * S], fill=90)
    violet = Image.new("RGBA", bg.size, (150, 90, 255, 0))
    violet.putalpha(glow.filter(ImageFilter.GaussianBlur(30 * S)))
    bg.alpha_composite(violet)
    art = headset_outline(size, (28, 26, 116, 112), 7)
    paint = gradient(size * S, [(0, 234, 255), (150, 90, 255), (255, 46, 196)])
    paint.putalpha(art.getchannel("A"))
    halo = paint.convert("RGBa").filter(ImageFilter.GaussianBlur(6 * S)).convert("RGBA")
    bg.alpha_composite(halo)
    bg.alpha_composite(paint)
    return bg.resize((size, size), Image.LANCZOS)


def white_icon(size: int, key_frame: bool) -> Image.Image:
    if key_frame:  # a key: the headset inside a rounded square
        img = headset_outline(size, (size * 0.25, size * 0.24, size * 0.75, size * 0.72), size / 20)
        d = ImageDraw.Draw(img)
        m = size * 0.1
        d.rounded_rectangle(
            [m * S, m * S, (size - m) * S, (size - m) * S],
            radius=size * 0.18 * S,
            outline=WHITE,
            width=round(size / 22 * S),
        )
    else:  # a knob: the headset with a dial arc beside it
        img = headset_outline(size, (size * 0.06, size * 0.24, size * 0.52, size * 0.74), size / 20)
        d = ImageDraw.Draw(img)
        c, r = size * 0.77, size * 0.15
        d.arc(
            [(c - r) * S, (size / 2 - r) * S, (c + r) * S, (size / 2 + r) * S],
            140,
            400,
            fill=WHITE,
            width=round(size / 20 * S),
        )
        d.line([c * S, (size / 2) * S, c * S, (size / 2 - r) * S], fill=WHITE, width=round(size / 20 * S))
    return img.resize((size, size), Image.LANCZOS)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    images = {
        "plugin.png": plugin_icon(),
        "category.png": headset_outline(56, (8, 9, 48, 47), 3.4).resize((56, 56), Image.LANCZOS),
        "icon-knob.png": white_icon(72, key_frame=False),
        "icon-key.png": white_icon(72, key_frame=True),
        "knob.png": render.draw_knob(render.Picture("Headset", None)),
        "key.png": render.draw_key(render.Picture("Headset", None)),
    }
    for name, img in images.items():
        img.save(OUT / name, optimize=True)
    print(f"wrote {len(images)} images to {OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
