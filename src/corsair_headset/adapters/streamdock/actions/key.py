"""The key: the headset's volume and battery on a key face; press to mute, to change the volume, or to read again.

UUID: com.unotakashi.corsairheadset.key
settings: {"press": "mute" | "up" | "down" | "refresh", "step": "1" | "2" | "5",
           "device": "" | a device id, "output": "" | "default" | an output id, "label": "model" | "headset"}

"mute" switches the mute on or off; "up" and "down" change the volume by `step` percent (put two keys side by
side for a pair); "refresh" reads the battery and the volume again.
"""

from __future__ import annotations

from ...render import draw_key
from .base import HeadsetAction

PRESS = ("mute", "up", "down", "refresh")
DEFAULT_PRESS = "mute"
CAPTIONS = {"up": "VOLUME UP", "down": "VOLUME DOWN"}


class KeyAction(HeadsetAction):
    draw = staticmethod(draw_key)

    def press(self, settings: dict | None = None) -> str:
        press = (settings or self.settings).get("press")
        return press if press in PRESS else DEFAULT_PRESS

    def caption(self) -> str:
        return CAPTIONS.get(self.press(), "")

    def on_key_up(self, payload: dict) -> None:
        press = self.press(payload.get("settings"))
        if press == "up":
            self.move(+1)
        elif press == "down":
            self.move(-1)
        elif press == "refresh":
            self.refresh()
        else:
            self.toggle_mute()
