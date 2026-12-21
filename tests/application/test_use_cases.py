"""The use cases and the library's `Headset`, on the in-memory fakes."""

import pytest

from corsair_headset.application import use_cases
from corsair_headset.application.headset import Headset
from corsair_headset.domain.audio import DEFAULT, Endpoint, Volume
from corsair_headset.domain.battery import OFF, Battery
from corsair_headset.domain.errors import (
    AudioUnavailable,
    BadReply,
    DeviceNotFound,
    InvalidValue,
    NoOutput,
    NoReceiver,
    NotSupported,
)
from tests.application.fakes import FakeAudio, FakeGateway
from tests.factories import CABLE_PRODUCT, SPEAKERS, headset_endpoint, make_device

RECEIVER = make_device(address=b"r")
CABLE = make_device(0x0A69, address=b"c", product=CABLE_PRODUCT)
ON = Battery(True, 760, 2)


def test_list_and_find_devices():
    gw = FakeGateway((RECEIVER, ON), (make_device(address=b"r2"), OFF))
    listed = use_cases.list_devices(gw)
    assert [d.name for d in listed] == ["HS80 (receiver) #1", "HS80 (receiver) #2"]
    assert listed[0].connection == "receiver" and listed[0].pid == 0x0A6B
    assert use_cases.find_device(gw, "") is RECEIVER
    with pytest.raises(DeviceNotFound):
        use_cases.find_device(gw, "0a69-sNOPE")
    with pytest.raises(NoReceiver, match="no Corsair headset receiver"):
        use_cases.find_device(FakeGateway(), "")


def test_read_battery_of_a_device_by_id():
    gw = FakeGateway((RECEIVER, OFF), (CABLE, ON))
    reading = use_cases.read_battery(gw, CABLE.id)
    assert reading.device is CABLE and reading.battery == ON


def test_the_first_device_found_is_the_first_that_answers():
    gw = FakeGateway((RECEIVER, OFF), (CABLE, Battery(True, 420, 1)))
    reading = use_cases.read_battery(gw)
    assert reading.device is CABLE and reading.battery.percent == 42


def test_the_first_device_found_when_none_answers():
    gw = FakeGateway((RECEIVER, BadReply("odd")), (CABLE, OFF), (make_device(address=b"x"), OFF))
    reading = use_cases.read_battery(gw)
    assert reading.device is CABLE and not reading.battery.connected


def test_the_first_device_found_when_every_read_fails():
    gw = FakeGateway((RECEIVER, BadReply("odd")), (CABLE, NoReceiver("gone")))
    with pytest.raises(BadReply):
        use_cases.read_battery(gw)
    with pytest.raises(NoReceiver):
        use_cases.read_battery(FakeGateway())


def test_list_and_find_outputs():
    hs = headset_endpoint(1)
    audio = FakeAudio(SPEAKERS, hs)
    listed = use_cases.list_outputs(audio, RECEIVER)
    assert [(o.name, o.headset) for o in listed] == [(SPEAKERS.name, False), (hs.name, True)]
    assert use_cases.find_output(audio, "", RECEIVER) == hs
    with pytest.raises(NoOutput, match="the default output is not there"):
        use_cases.find_output(audio, DEFAULT)


def test_read_and_set_the_volume():
    hs = headset_endpoint(1)
    audio = FakeAudio(SPEAKERS, hs, levels={hs.id: Volume(45, True)})
    assert use_cases.read_volume(audio).volume == Volume(45, True)
    reading = use_cases.set_volume(audio, 30)
    assert reading.endpoint == hs and reading.volume == Volume(30, True)  # the mute stays
    assert audio.changes == [(hs.id, "level", 30)]
    with pytest.raises(InvalidValue):
        use_cases.set_volume(audio, 101)


def test_apply_writes_only_what_differs():
    hs = headset_endpoint(1)
    audio = FakeAudio(hs, levels={hs.id: Volume(45, False)})
    assert use_cases.apply_volume(audio, hs, 45, False) == Volume(45, False)
    assert audio.changes == []
    assert use_cases.apply_volume(audio, hs, 50, True) == Volume(50, True)
    assert audio.changes == [(hs.id, "level", 50), (hs.id, "muted", True)]


def test_apply_writes_only_the_fields_asked_for():
    hs = headset_endpoint(1)
    audio = FakeAudio(hs, levels={hs.id: Volume(60, False)})  # what the system has now (the wheel moved)
    assert use_cases.apply_volume(audio, hs, muted=True) == Volume(60, True)
    assert use_cases.apply_volume(audio, hs, level=42) == Volume(42, True)
    assert audio.changes == [(hs.id, "muted", True), (hs.id, "level", 42)]
    with pytest.raises(InvalidValue):
        use_cases.apply_volume(audio, hs, level=101)


def test_mute_on_off_and_toggle():
    hs = headset_endpoint(1)
    audio = FakeAudio(hs, levels={hs.id: Volume(45, False)})
    assert use_cases.set_mute(audio, None).volume.muted
    assert not use_cases.set_mute(audio, None).volume.muted
    assert use_cases.set_mute(audio, True).volume == Volume(45, True)
    assert use_cases.set_mute(audio, True).volume == Volume(45, True)
    assert audio.changes.count((hs.id, "muted", True)) == 2


def test_status():
    hs = headset_endpoint(1)
    s = use_cases.read_status(FakeGateway((RECEIVER, ON)), FakeAudio(hs, levels={hs.id: Volume(12, False)}))
    assert (s.device, s.battery, s.endpoint, s.volume) == (RECEIVER, ON, hs, Volume(12, False))
    assert s.battery_error is None and s.volume_error is None


def test_status_says_why_parts_are_missing():
    audio = FakeAudio()
    audio.fail = NotSupported("linux")
    s = use_cases.read_status(FakeGateway(), audio)
    assert isinstance(s.battery_error, NoReceiver) and isinstance(s.volume_error, NotSupported)
    s = use_cases.read_status(FakeGateway((RECEIVER, ON)), FakeAudio(SPEAKERS))
    assert s.battery == ON and isinstance(s.volume_error, NoOutput)


def test_the_headset_object():
    hs = headset_endpoint(1)
    other = Endpoint("{x}", "Other", "", True)
    gw, audio = FakeGateway((RECEIVER, ON)), FakeAudio(other, hs, levels={hs.id: Volume(45, False)})
    h = Headset(RECEIVER, gw, audio)
    assert (h.id, h.model, h.name) == (RECEIVER.id, "HS80", "HS80 (receiver)")
    assert h.read_battery() == ON
    assert h.output() == hs and h.output(DEFAULT) == other
    assert h.read_volume() == Volume(45, False)
    assert h.set_volume(20) == Volume(20, False)
    assert h.set_mute(True) == Volume(20, True)
    assert h.toggle_mute() == Volume(20, False)
    assert h.status().volume == Volume(20, False)
    audio.fail = AudioUnavailable("refused")
    with pytest.raises(AudioUnavailable):
        h.read_volume()
