"""The knob: the headset's volume and battery in the control bar; turn to change the volume, press to mute.

UUID: com.unotakashi.corsairheadset.knob
settings: {"device": "" | a device id, "output": "" | "default" | an output id, "step": "1" | "2" | "5",
           "label": "model" | "headset"}

Turning right raises the volume by `step` percent per tick (on multiples of the step), left lowers it; it stops
at 0 and 100 %. Pressing switches the mute on or off. Both change the system's volume of the output, never the
headset itself.
"""

from __future__ import annotations

from ...render import draw_knob
from .base import HeadsetAction


class KnobAction(HeadsetAction):
    draw = staticmethod(draw_knob)

    def on_dial_rotate(self, payload: dict) -> None:
        ticks = int(payload.get("ticks") or 0)
        if ticks:
            self.move(ticks)

    def on_dial_up(self, payload: dict) -> None:  # pressed and released
        self.toggle_mute()
