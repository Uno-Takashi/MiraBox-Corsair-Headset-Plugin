"""The presenter: turns the application's `View` into a plain `Picture` view model, and that into an image URL."""

from __future__ import annotations

from collections.abc import Callable

from PIL import Image

from ...application.monitor import View
from ..render import Picture, data_url

LABELS = ("model", "headset")  # settings.label: the headset model ("HS80") or the word "Headset"
DEFAULT_LABEL = "model"


def label_text(view: View, setting: str | None) -> str:
    if (setting or DEFAULT_LABEL) == "model" and view.model:
        return view.model
    return "Headset"


def note(view: View) -> str:
    """Why there is no volume, in a few capitals ("" before the first reading)."""
    v = view.volume
    if v.shown is not None:
        return ""
    if not v.supported:
        return "NO VOLUME"
    if v.no_output:
        return "NO OUTPUT"
    return "AUDIO ERROR" if v.error else ""


def picture(view: View, label: str | None = None, caption: str = "") -> Picture:
    """The picture's content for this view, with the `label` setting and a key's caption."""
    return Picture(
        label=label_text(view, label),
        volume=view.level,
        muted=view.muted,
        percent=view.percent,
        charging=view.charging,
        headset_off=view.headset_off,
        note=note(view),
        caption=caption,
    )


def image_url(draw: Callable[[Picture], Image.Image], view: View, label: str | None = None, caption: str = "") -> str:
    """The data: URL of the picture, drawn by `draw` (the knob's or the key's)."""
    return data_url(draw(picture(view, label, caption)))
