"""What the knob and the key share: following a device and an output, presenting the view, the menus' lists."""

from __future__ import annotations

import threading
from collections.abc import Callable

from PIL import Image

from ....application.monitor import MonitorRegistry, Subscription, View
from ....application.use_cases import DeviceSummary, OutputSummary
from ....domain.volume import parse_step
from ...render import Picture
from ..presenter import image_url
from ..runtime.action import Action


class HeadsetAction(Action):
    """A controller for one placed action: Stream Dock events in, monitor calls out, pictures back.

    settings: {"device": "" (the first device found) | a device id,
               "output": "" (the headset's output, found automatically) | "default" | an output id,
               "label": "model" | "headset", "step": "1" | "2" | "5", ...}
    Subclasses choose the picture (`draw`) and its caption.
    """

    draw: Callable[[Picture], Image.Image]

    def __init__(self, action: str, context: str, settings: dict, plugin, registry: MonitorRegistry):
        super().__init__(action, context, settings, plugin)
        self.registry = registry
        self.subscription: Subscription | None = None
        self._image: str | None = None
        self._view = View()
        self._show_lock = threading.Lock()  # views arrive on the pollers' and the writer's threads

    @property
    def device_setting(self) -> str:
        return str(self.settings.get("device") or "")

    @property
    def output_setting(self) -> str:
        return str(self.settings.get("output") or "")

    @property
    def step(self) -> int:
        return parse_step(self.settings.get("step"))

    def caption(self) -> str:
        """A line under the volume (a key's press)."""
        return ""

    def _follow(self) -> None:
        sub = self.registry.subscription(self.context, self.device_setting, self.output_setting, self.show)
        self.subscription = sub
        sub.start(self.plugin.timer)

    def _leave(self) -> None:
        if self.subscription is not None:
            self.subscription.close()
            self.subscription = None

    def on_appeared(self) -> None:
        self.set_title("")  # the picture carries everything
        self._follow()

    def on_will_disappear(self) -> None:
        self._leave()

    def on_delete_action(self, data: dict) -> None:
        self._leave()

    def on_did_receive_settings(self, settings: dict) -> None:
        old = (self.device_setting, self.output_setting)
        super().on_did_receive_settings(settings)
        if (self.device_setting, self.output_setting) != old:
            self._leave()
            self._view = View()
            self._follow()
        else:
            self.show(self._view)

    def on_send_to_plugin(self, payload: dict) -> None:
        """The property inspector's requests.

        {"request": "listDevices"} -> {"devices": [{id, name}]}
        {"request": "listOutputs"} -> {"outputs": [{id, name, default, headset}], "error": null | "why"}
        """
        request = payload.get("request")
        if request == "listDevices":
            self.registry.list_devices(self._send_devices)
        elif request == "listOutputs":
            self.registry.list_outputs(self.device_setting, self._send_outputs)

    def _send_devices(self, devices: list[DeviceSummary]) -> None:
        self.send_to_property_inspector({"devices": [{"id": d.id, "name": d.name} for d in devices]})

    def _send_outputs(self, outputs: list[OutputSummary], error: str | None) -> None:
        listed = [{"id": o.id, "name": o.name, "default": o.is_default, "headset": o.headset} for o in outputs]
        self.send_to_property_inspector({"outputs": listed, "error": error})

    def show(self, view: View) -> None:
        """Draw and send the picture, one at a time, always from the latest view (a view handed in by a slower
        thread may already be older than the subscription's)."""
        with self._show_lock:
            sub = self.subscription
            view = sub.view() if sub is not None else view
            self._view = view
            url = image_url(type(self).draw, view, self.settings.get("label"), self.caption())
            if url != self._image:  # only send what changed
                self.set_image(url)
                self._image = url

    def _result(self, ok: bool) -> None:
        if not ok:
            self.show_alert()

    def move(self, ticks: int) -> None:
        """Turn the volume; ⚠ on this action when there is no output to change."""
        sub = self.subscription
        if sub is None or not sub.volume.move(ticks, self.step, on_result=self._result):
            self.show_alert()

    def toggle_mute(self) -> None:
        sub = self.subscription
        if sub is None or not sub.volume.toggle_mute(on_result=self._result):
            self.show_alert()

    def refresh(self) -> None:
        if self.subscription is not None:
            self.subscription.refresh()
