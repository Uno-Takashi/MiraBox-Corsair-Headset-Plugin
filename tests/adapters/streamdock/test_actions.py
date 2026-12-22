"""The knob and key controllers (adapters/streamdock/actions), dispatched through the plugin runtime, on the whole
stack: monitor registry -> HID gateway -> simulated receivers, and the simulated audio system."""

import json

import pytest

from corsair_headset.adapters.hid.gateway import HidGateway
from corsair_headset.adapters.simulator import SimulatedBus, multi_audio, multi_bus, single_audio
from corsair_headset.adapters.streamdock.actions import action_factory
from corsair_headset.adapters.streamdock.runtime.plugin import Plugin
from corsair_headset.application.monitor import MonitorRegistry, View
from corsair_headset.domain.errors import AudioUnavailable

KNOB = "com.unotakashi.corsairheadset.knob"
KEY = "com.unotakashi.corsairheadset.key"
HS_OUT = "{0.0.0.00000000}.{sim-hs80-1}"


class FakeWS:
    def __init__(self):
        self.sent = []

    def send(self, message):
        self.sent.append(json.loads(message))

    def of(self, context, event):
        return [m for m in self.sent if m.get("context") == context and m["event"] == event]

    def images(self, context):
        return [m["payload"]["image"] for m in self.of(context, "setImage")]


class FakeTimer:
    def __init__(self):
        self.intervals = {}

    def set_interval(self, key, delay, callback):
        self.intervals[key] = (delay, callback)

    def clear_interval(self, key):
        self.intervals.pop(key, None)


class Rig:
    def __init__(self, bus, audio):
        self.bus, self.audio = bus, audio
        self.jobs = []
        self.registry = MonitorRegistry(HidGateway(bus), audio, run_in_background=self.jobs.append)
        self.plugin = Plugin(0, "plugin-uuid", "registerPlugin", action_factory(self.registry), connect=False)
        self.ws = FakeWS()
        self.plugin.ws = self.ws
        self.plugin.timer = FakeTimer()

    def run(self):
        while self.jobs:
            self.jobs.pop(0)()

    def send(self, event, action, context, **payload):
        self.plugin.handle({"event": event, "action": action, "context": context, "payload": payload})
        self.run()

    def appear(self, action, context, controller="Knob", **settings):
        self.send("willAppear", action, context, settings=settings, controller=controller)
        return self.plugin.actions[context]

    def level(self, output=HS_OUT):
        return self.audio.read_volume(output)


@pytest.fixture
def rig():
    return Rig(SimulatedBus.single(), single_audio())


def test_the_knob_appears_and_reads(rig):
    knob = rig.appear(KNOB, "k")
    assert rig.ws.of("k", "setTitle")[0]["payload"]["title"] == ""
    assert len(rig.ws.images("k")) >= 2  # before and after the readings
    assert {k.split(":")[0] for k in rig.plugin.timer.intervals} == {
        "corsair-headset-battery",
        "corsair-headset-volume",
    }
    view = knob.subscription.view()
    assert view.percent == 76 and view.level == 45 and view.model == "HS80"


def test_turning_the_knob_changes_the_volume_by_the_step(rig):
    rig.appear(KNOB, "k")
    rig.send("dialRotate", KNOB, "k", ticks=1)
    assert rig.level().level == 46
    rig.send("dialRotate", KNOB, "k", ticks=-3)
    assert rig.level().level == 40
    rig.send("dialRotate", KNOB, "k", ticks=0)
    assert rig.level().level == 40
    rig.send("didReceiveSettings", KNOB, "k", settings={"step": "5"})
    rig.send("dialRotate", KNOB, "k", ticks=1)
    assert rig.level().level == 45
    assert not rig.ws.of("k", "showAlert")


def test_pressing_the_knob_mutes(rig):
    rig.appear(KNOB, "k")
    images = len(rig.ws.images("k"))
    rig.send("dialUp", KNOB, "k")
    assert rig.level().muted and len(rig.ws.images("k")) > images
    rig.send("dialUp", KNOB, "k")
    assert not rig.level().muted


def test_key_presses(rig):
    rig.appear(KEY, "m", "Keypad")
    rig.send("keyUp", KEY, "m", settings={})
    assert rig.level().muted
    up = rig.appear(KEY, "u", "Keypad", press="up", step="5")
    rig.send("keyUp", KEY, "u", settings={"press": "up", "step": "5"})
    assert rig.level().level == 50
    rig.appear(KEY, "d", "Keypad", press="down", step="1")
    rig.send("keyUp", KEY, "d", settings={"press": "down", "step": "1"})
    assert rig.level().level == 49
    reads = rig.audio.reads
    rig.appear(KEY, "r", "Keypad", press="refresh")
    rig.send("keyUp", KEY, "r", settings={"press": "refresh"})
    assert rig.audio.reads > reads
    assert up.caption() == "VOLUME UP" and rig.plugin.actions["m"].caption() == ""
    assert rig.ws.images("u")[-1] != rig.ws.images("m")[-1]


def test_an_alert_when_there_is_nothing_to_change():
    audio = single_audio()
    audio.devices = audio.devices[:1]  # only the speakers: no headset output
    rig = Rig(SimulatedBus.single(), audio)
    rig.appear(KNOB, "k")
    rig.send("dialRotate", KNOB, "k", ticks=1)
    rig.send("dialUp", KNOB, "k")
    assert len(rig.ws.of("k", "showAlert")) == 2


def test_an_alert_when_the_change_fails(rig):
    rig.appear(KNOB, "k")
    rig.audio.fail = AudioUnavailable("device invalidated")
    rig.send("dialRotate", KNOB, "k", ticks=1)
    assert len(rig.ws.of("k", "showAlert")) == 1


def test_settings_that_change_the_device_or_the_output_follow_another_monitor():
    rig = Rig(multi_bus(), multi_audio())
    knob = rig.appear(KNOB, "k")
    first = knob.subscription
    assert knob.subscription.view().level == 45  # the receiver's headset output
    devices = rig.registry.gateway.discover()
    cable = devices[2]
    rig.send("didReceiveSettings", KNOB, "k", settings={"device": cable.id})
    assert first.closed and knob.subscription is not first
    view = knob.subscription.view()
    assert view.battery.device.id == cable.id and view.charging
    rig.send("didReceiveSettings", KNOB, "k", settings={"device": cable.id, "output": "default"})
    assert knob.subscription.view().volume.endpoint.name == "Speakers (Realtek(R) Audio)"
    sub = knob.subscription
    images = len(rig.ws.images("k"))
    rig.send("didReceiveSettings", KNOB, "k", settings={"device": cable.id, "output": "default", "label": "headset"})
    assert knob.subscription is sub and len(rig.ws.images("k")) == images + 1  # redrawn with the new label


def test_the_headset_off_on_a_second_receiver():
    rig = Rig(multi_bus(), multi_audio())
    second = rig.registry.gateway.discover()[1]
    key = rig.appear(KEY, "y", "Keypad", device=second.id)
    assert key.subscription.view().headset_off


def test_leaving_stops_the_polling(rig):
    rig.appear(KNOB, "k")
    rig.appear(KEY, "y", "Keypad")
    rig.send("willDisappear", KNOB, "k")
    assert rig.plugin.timer.intervals  # the key still shows
    rig.send("deleteAction", KEY, "y")
    assert rig.plugin.timer.intervals == {} and rig.plugin.actions == {}


def test_the_property_inspector_lists(rig):
    rig.appear(KNOB, "k")
    rig.send("sendToPlugin", KNOB, "k", request="listDevices")
    rig.send("sendToPlugin", KNOB, "k", request="listOutputs")
    rig.send("sendToPlugin", KNOB, "k", request="nothing")
    devices, outputs = [m["payload"] for m in rig.ws.of("k", "sendToPropertyInspector")]
    assert devices == {"devices": [{"id": "0a6b-sSIM0A6B0001", "name": "HS80 (receiver)"}]}
    assert outputs["error"] is None
    assert [(o["name"], o["default"], o["headset"]) for o in outputs["outputs"]] == [
        ("Speakers (Realtek(R) Audio)", False, False),
        ("Headset Earphone (CORSAIR HS80 RGB Wireless Gaming Headset)", True, True),
    ]


def test_the_outputs_list_says_why_it_is_empty(rig):
    rig.audio.unsupported = True
    rig.appear(KNOB, "k")
    rig.send("sendToPlugin", KNOB, "k", request="listOutputs")
    payload = rig.ws.of("k", "sendToPropertyInspector")[0]["payload"]
    assert payload["outputs"] == [] and "no volume control" in payload["error"]


def test_the_same_picture_is_not_sent_twice(rig):
    knob = rig.appear(KNOB, "k")
    count = len(rig.ws.images("k"))
    knob.show(knob.subscription.view())
    assert len(rig.ws.images("k")) == count


def test_an_older_view_delivered_late_does_not_replace_the_picture(rig):
    """Views arrive on several threads; the picture is always drawn from the latest one."""
    knob = rig.appear(KNOB, "k")
    latest = rig.ws.images("k")[-1]
    knob.show(View())  # an old view ("nothing read yet") that a slow thread delivers last
    assert rig.ws.images("k")[-1] == latest


def test_pictures_are_drawn_one_at_a_time(rig):
    import threading

    knob = rig.appear(KNOB, "k")
    inside, overlaps = [], []
    original = knob.set_image

    def set_image(url):
        if inside:
            overlaps.append(url)
        inside.append(url)
        threading.Event().wait(0.01)
        inside.pop()
        original(url)

    knob.set_image = set_image
    knob._image = None
    threads = [threading.Thread(target=knob.show, args=(View(),)) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert overlaps == []


def test_calls_before_the_action_appeared(rig):
    knob = rig.plugin._create_action(KNOB, "x", {}, rig.plugin)
    knob.move(1)
    knob.toggle_mute()
    knob.refresh()
    knob.on_will_disappear()
    assert len(rig.ws.of("x", "showAlert")) == 2


def test_an_unknown_action_is_not_created(rig):
    assert rig.plugin._create_action("com.unotakashi.corsairheadset.nope", "x", {}, rig.plugin) is None
