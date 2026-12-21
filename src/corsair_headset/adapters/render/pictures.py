"""The pictures the plugin shows, in white only, like MiraBox Stream Dock's own knobs (Mic, Brightness).

- knob: one segment of the N4 Pro control bar, 176 x 112 (transparent)
- key: a key face, 144 x 144 (black)

Both show a label (the headset model or "Headset"), the battery (gauge and percent, a bolt while charging,
"OFF" while the headset does not answer), a speaker and the volume in large type ("45" and "%") with a bar
under it; muted: the speaker crossed out and "Muted". Drawn at 4x and scaled down for smooth edges, with the
same fonts and proportions as the Pulsar mouse plugin. Text uses Pillow's built-in font, so no system font is
needed.

The input is a plain view model (`Picture`): strings and numbers, no domain objects.
"""

from __future__ import annotations

import base64
import io
from dataclasses import dataclass

from PIL import Image, ImageDraw, ImageFont

S = 4  # supersampling
WHITE = (255, 255, 255, 255)
DIM = (255, 255, 255, 70)
TRACK = (255, 255, 255, 45)  # the empty part of the volume bar
MUTED = (255, 255, 255, 120)  # the level while muted
KNOB_SIZE = (176, 112)
KEY_SIZE = (144, 144)
KEY_BACKGROUND = (0, 0, 0, 255)


@dataclass(frozen=True)
class Picture:
    """What one knob segment or key face shows."""

    label: str  # top left: the headset model or "Headset"
    volume: int | None  # percent in large type; None = no reading ("--")
    muted: bool = False  # the crossed speaker and "Muted"
    percent: int | None = None  # battery; None = not known ("--")
    charging: bool = False  # a bolt before the battery
    headset_off: bool = False  # the receiver answers, the headset does not: "OFF" instead of the percent
    note: str = ""  # beside "--" when there is no volume: "NO OUTPUT", "NO VOLUME"
    caption: str = ""  # under the volume on a key: what a press does ("VOLUME UP")


def _font(size: float) -> ImageFont.FreeTypeFont:
    return ImageFont.load_default(size=size * S)


class _Canvas:
    def __init__(self, size: tuple[int, int], background=(0, 0, 0, 0)):
        self.size = size
        self.img = Image.new("RGBA", (size[0] * S, size[1] * S), background)
        self.d = ImageDraw.Draw(self.img)

    def width_of(self, text: str, size: float) -> float:
        return self.d.textlength(text, font=_font(size)) / S

    def text(self, x: float, y: float, text: str, size: float, fill=WHITE) -> None:
        self.d.text((x * S, y * S), text, font=_font(size), fill=fill)

    def centered_text(self, y: float, text: str, size: float, fill=WHITE) -> None:
        self.text((self.size[0] - self.width_of(text, size)) / 2, y, text, size, fill)

    def fitted_text(self, x: float, y: float, text: str, size: float, max_width: float) -> None:
        """Text shrunk (down to 60 %) until it fits `max_width`, then cut with an ellipsis."""
        s = size
        while s > size * 0.6 and self.width_of(text, s) > max_width:
            s -= 0.5
        while len(text) > 1 and self.width_of(text, s) > max_width:
            text = text[:-2] + "…"
        self.text(x, y + (size - s) * 0.6, text, s)

    def battery(
        self, right: float, top: float, percent: int | None, charging: bool, off: bool, size: float = 15
    ) -> float:
        """ "[gauge] 64%" (or "OFF", or "--") ending at `right`; returns where it starts (x)."""
        text = "OFF" if off else "--" if percent is None else f"{percent}%"
        tw = self.width_of(text, size)
        self.text(right - tw, top, text, size)
        gx1 = right - tw - 6
        gx0 = gx1 - 24
        gy0, gy1 = top + 3, top + 14
        d = self.d
        outline = DIM if off else WHITE
        d.rounded_rectangle([gx0 * S, gy0 * S, gx1 * S, gy1 * S], radius=2.5 * S, outline=outline, width=round(1.8 * S))
        d.rectangle([(gx1 + 1) * S, (gy0 + 3.5) * S, (gx1 + 3) * S, (gy1 - 3.5) * S], fill=outline)  # terminal
        inner = (gx0 + 2.5, gy0 + 2.5, gx1 - 2.5, gy1 - 2.5)
        if off:
            pass  # an empty gauge
        elif percent is None:
            d.rectangle([v * S for v in inner], fill=DIM)
        elif percent > 0:
            span = (inner[2] - inner[0]) * max(0.08, min(percent, 100) / 100)  # a sliver stays visible at 1 %
            d.rectangle([inner[0] * S, inner[1] * S, (inner[0] + span) * S, inner[3] * S], fill=WHITE)
        start = gx0
        if charging and percent is not None and not off:
            bx = gx0 - 11
            bolt = [
                (bx + 6, top + 1),
                (bx + 1, top + 9.5),
                (bx + 5, top + 9.5),
                (bx + 3, top + 17),
                (bx + 9, top + 7.5),
                (bx + 5, top + 7.5),
                (bx + 7, top + 1),
            ]
            d.polygon([v * S for pt in bolt for v in pt], fill=WHITE)
            start = bx
        return start

    def speaker(self, x: float, y: float, h: float, level: int | None, muted: bool) -> float:
        """A speaker `h` tall at (x, y) with sound waves by level (or crossed out when muted); returns its width."""
        d = self.d
        fill = WHITE if level is not None else DIM
        k = h / 24
        body = [(x, y + 8 * k), (x + 5 * k, y + 8 * k), (x + 12 * k, y + 2 * k)]
        body += [(x + 12 * k, y + 22 * k), (x + 5 * k, y + 16 * k), (x, y + 16 * k)]
        d.polygon([v * S for pt in body for v in pt], fill=fill)
        stroke = max(1.6, 2.2 * k)
        cx, cy = x + 12 * k, y + 12 * k
        if muted:
            for (x0, y0), (x1, y1) in (((16, 7), (26, 17)), ((26, 7), (16, 17))):
                d.line(
                    [(x + x0 * k) * S, (y + y0 * k) * S, (x + x1 * k) * S, (y + y1 * k) * S],
                    fill=fill,
                    width=round(stroke * S),
                )
            return 26 * k
        waves = 0 if not level else 1 if level < 34 else 2 if level < 67 else 3
        for i in range(3):
            r = (5 + i * 5) * k
            box = [(cx - r) * S, (cy - r) * S, (cx + r) * S, (cy + r) * S]
            d.arc(box, -50, 50, fill=fill if i < waves else DIM, width=round(stroke * S))
        return 28 * k

    def bar(self, x0: float, y0: float, x1: float, y1: float, level: int | None, muted: bool) -> None:
        """The volume bar: a dim track, filled to the level (grey while muted)."""
        h = y1 - y0
        self.d.rounded_rectangle([x0 * S, y0 * S, x1 * S, y1 * S], radius=h / 2 * S, fill=TRACK)
        if level:
            span = max(h, (x1 - x0) * min(level, 100) / 100)
            self.d.rounded_rectangle(
                [x0 * S, y0 * S, (x0 + span) * S, y1 * S], radius=h / 2 * S, fill=MUTED if muted else WHITE
            )

    def done(self) -> Image.Image:
        return self.img.resize(self.size, Image.LANCZOS)


def _number_width(c: _Canvas, p: Picture, big: float, small: float) -> float:
    if p.volume is None:
        return c.width_of("--", big)
    return c.width_of(str(p.volume), big) + 3 + c.width_of("%", small)


def _number(c: _Canvas, x: float, y: float, p: Picture, big: float, small: float) -> None:
    """ "45" large and "%" small after it, or "--"."""
    if p.volume is None:
        c.text(x, y, "--", big)
        return
    number = str(p.volume)
    c.text(x, y, number, big)
    c.text(x + c.width_of(number, big) + 3, y + (big - small) * 0.9, "%", small)


def draw_knob(p: Picture) -> Image.Image:
    """A control bar segment: label and battery on top, the speaker and the volume large, the bar under them."""
    c = _Canvas(KNOB_SIZE)
    battery_start = c.battery(158, 22, p.percent, p.charging, p.headset_off)
    c.fitted_text(18, 22, p.label, 15, max_width=battery_start - 18 - 8)
    width = c.speaker(18, 47, 24, p.volume, p.muted and p.volume is not None)
    x = 18 + width + 8
    if p.volume is not None and p.muted:
        c.text(x, 49, "Muted", 22)
    else:
        _number(c, x, 44, p, 30, 13)
        if p.volume is None and p.note:
            c.text(x + c.width_of("--", 30) + 8, 54, p.note, 12)
    c.bar(22, 89, 154, 95, p.volume, p.muted)
    return c.done()


def draw_key(p: Picture) -> Image.Image:
    """A key face: label and battery on top, the speaker and the volume large in the middle, the bar at the bottom."""
    c = _Canvas(KEY_SIZE, KEY_BACKGROUND)
    battery_start = c.battery(134, 12, p.percent, p.charging, p.headset_off, size=14)
    c.fitted_text(12, 12, p.label, 14, max_width=battery_start - 12 - 6)
    muted = p.muted and p.volume is not None
    big = 40.0  # "100%" fits beside the speaker at this size
    text_width = c.width_of("Muted", 26) if muted else _number_width(c, p, big, big * 0.45)
    icon_h = 30
    group = icon_h * 28 / 24 + 8 + text_width
    x = (KEY_SIZE[0] - group) / 2
    icon_w = c.speaker(x, 48, icon_h, p.volume, muted)
    if muted:
        c.text(x + icon_w + 8, 50, "Muted", 26)
    else:
        _number(c, x + icon_w + 8, 42, p, big, big * 0.45)
    under = p.caption or (p.note if p.volume is None else "")
    if under:
        c.centered_text(94, under, 12)
    c.bar(18, 118, 126, 125, p.volume, p.muted)
    return c.done()


def data_url(img: Image.Image) -> str:
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")
