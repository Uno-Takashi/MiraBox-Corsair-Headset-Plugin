"""The macOS audio gateway (adapters/audio/macos.py) with a fake CoreAudio and CoreFoundation, on any system.

The fakes take the same ctypes arguments the real C functions get (addresses by reference, size pointers, output
buffers) and answer the way CoreAudio does, so the marshalling is tested too. Not yet tested on a real Mac.
"""

import sys

import pytest

from corsair_headset.adapters.audio import macos as mac
from corsair_headset.adapters.audio.macos import MacAudio, load_libraries
from corsair_headset.domain.audio import AUTO, Volume, choose_output
from corsair_headset.domain.errors import AudioUnavailable, NoOutput, NotSupported

HS_UID = "AppleUSBAudioEngine:Corsair:CORSAIR HS80 RGB Wireless Gaming Receiver:000000000001:1,2"
HS_MODEL = "CORSAIR HS80 RGB Wireless Gaming Receiver:1B1C:0A6B"


class MacDevice:
    def __init__(self, uid, name, model="", output=True, volume=None, mute=None, settable=None):
        self.uid, self.name, self.model, self.output = uid, name, model, output
        self.volume = {0: 0.45} if volume is None else volume  # element -> scalar
        self.mute = {0: 0} if mute is None else mute
        if settable is None:
            settable = {(mac.VOLUME, e) for e in self.volume} | {(mac.MUTE, e) for e in self.mute}
        self.settable = settable

    def string(self, selector):
        return {mac.UID: self.uid, mac.NAME: self.name, mac.MODEL_UID: self.model}[selector]


class FakeCF:
    def __init__(self):
        self.strings: dict[int, str] = {}
        self.next = 1000
        self.fail_cstring = False

    def new(self, text):
        self.next += 1
        self.strings[self.next] = text
        return self.next

    def CFStringGetLength(self, ref):
        return len(self.strings[ref.value])

    def CFStringGetMaximumSizeForEncoding(self, length, encoding):
        assert encoding == mac.UTF8
        return length * 4

    def CFStringGetCString(self, ref, buf, size, encoding):
        if self.fail_cstring:
            return 0
        data = self.strings[ref.value].encode("utf-8")
        assert len(data) < size
        buf.value = data
        return 1

    def CFRelease(self, ref):
        del self.strings[ref.value]


class FakeCA:
    def __init__(self, cf, devices, default=0):
        self.cf, self.devices, self.default = cf, devices, default
        self.get_status = self.set_status = self.list_status = self.default_status = 0
        self.sets = []

    def AudioObjectHasProperty(self, obj, ref):
        a, d = ref._obj, self.devices[obj]
        if a.mSelector == mac.VOLUME:
            return int(a.mElement in d.volume)
        if a.mSelector == mac.MUTE:
            return int(a.mElement in d.mute)
        return int(d.string(a.mSelector) is not None)

    def AudioObjectIsPropertySettable(self, obj, ref, out):
        a = ref._obj
        out._obj.value = int((a.mSelector, a.mElement) in self.devices[obj].settable)
        return 0

    def AudioObjectGetPropertyDataSize(self, obj, ref, qualifier_size, qualifier, size):
        a = ref._obj
        if obj == mac.SYSTEM_OBJECT and a.mSelector == mac.DEVICES:
            size._obj.value = 4 * len(self.devices)
            return self.list_status
        assert a.mSelector == mac.STREAMS and a.mScope == mac.SCOPE_OUTPUT
        size._obj.value = 4 if self.devices[obj].output else 0
        return 0

    def AudioObjectGetPropertyData(self, obj, ref, qualifier_size, qualifier, size, out):
        if self.get_status:
            return self.get_status
        a, out = ref._obj, out._obj
        if obj == mac.SYSTEM_OBJECT:
            if a.mSelector == mac.DEVICES:
                for i, key in enumerate(self.devices):
                    out[i] = key
            else:
                assert a.mSelector == mac.DEFAULT_OUTPUT
                if self.default_status:
                    return self.default_status
                out.value = self.default
            return 0
        d = self.devices[obj]
        if a.mSelector == mac.VOLUME:
            assert a.mScope == mac.SCOPE_OUTPUT
            out.value = d.volume[a.mElement]
        elif a.mSelector == mac.MUTE:
            out.value = d.mute[a.mElement]
        else:
            text = d.string(a.mSelector)
            out.value = None if text == "<null>" else self.cf.new(text)
        return 0

    def AudioObjectSetPropertyData(self, obj, ref, qualifier_size, qualifier, size, data):
        if self.set_status:
            return self.set_status
        a, value = ref._obj, data._obj.value
        assert size == 4
        target = self.devices[obj].volume if a.mSelector == mac.VOLUME else self.devices[obj].mute
        target[a.mElement] = value
        self.sets.append((obj, a.mSelector, a.mElement, round(value, 2)))
        return 0


def rig():
    cf = FakeCF()
    devs = {
        50: MacDevice("BuiltInSpeakerDevice", "MacBook Pro Speakers", "Speakers"),
        60: MacDevice(HS_UID, "CORSAIR HS80 RGB Wireless Gaming Receiver", HS_MODEL, mute={0: 1}),
        70: MacDevice("BuiltInMicrophoneDevice", "MacBook Pro Microphone", output=False),
    }
    ca = FakeCA(cf, devs, default=60)
    return MacAudio((ca, cf)), ca, cf


def test_outputs():
    audio, _, cf = rig()
    outputs = audio.outputs()
    assert [(e.id, e.name, e.is_default) for e in outputs] == [
        ("BuiltInSpeakerDevice", "MacBook Pro Speakers", False),
        (HS_UID, "CORSAIR HS80 RGB Wireless Gaming Receiver", True),
    ]
    assert outputs[1].hardware_id == f"{HS_MODEL} {HS_UID}"
    assert choose_output(outputs, AUTO).id == HS_UID  # found by its USB ids
    assert cf.strings == {}  # every CFString released


def test_names_and_strings_that_are_missing():
    audio, ca, cf = rig()
    ca.devices = {80: MacDevice("uid-80", None), 81: MacDevice("uid-81", "<null>")}
    ca.default = 0
    assert [(e.id, e.name) for e in audio.outputs()] == [("uid-80", "uid-80"), ("uid-81", "uid-81")]
    cf.fail_cstring = True
    assert [e.id for e in audio.outputs()] == ["", ""]
    assert cf.strings == {}
    ca.devices = {}
    assert audio.outputs() == []


def test_no_default_output():
    audio, ca, _ = rig()
    ca.default_status = 0x21737973  # '!sys'
    assert not any(e.is_default for e in audio.outputs())


def test_read_the_volume_of_the_main_element():
    audio, _, _ = rig()
    assert audio.read_volume(HS_UID) == Volume(45, True)


def test_read_and_set_per_channel():
    audio, ca, _ = rig()
    ca.devices[90] = MacDevice("usb-90", "USB Headset", volume={1: 0.4, 2: 0.6}, mute={1: 0, 2: 0})
    assert audio.read_volume("usb-90") == Volume(50, False)
    audio.set_level("usb-90", 30)
    audio.set_muted("usb-90", True)
    assert ca.sets == [(90, mac.VOLUME, 1, 0.3), (90, mac.VOLUME, 2, 0.3), (90, mac.MUTE, 1, 1), (90, mac.MUTE, 2, 1)]
    assert audio.read_volume("usb-90") == Volume(30, True)


def test_set_on_the_main_element():
    audio, ca, _ = rig()
    audio.set_level(HS_UID, 20)
    audio.set_muted(HS_UID, False)
    assert ca.sets == [(60, mac.VOLUME, 0, 0.2), (60, mac.MUTE, 0, 0)]


def test_outputs_without_a_volume_control():
    audio, ca, _ = rig()
    ca.devices[50] = MacDevice("BuiltInSpeakerDevice", "Speakers", volume={}, mute={})
    with pytest.raises(NotSupported, match="no volume control"):
        audio.read_volume("BuiltInSpeakerDevice")
    with pytest.raises(NotSupported, match="cannot be changed"):
        audio.set_level("BuiltInSpeakerDevice", 10)
    with pytest.raises(NotSupported, match="cannot be muted"):
        audio.set_muted("BuiltInSpeakerDevice", True)
    ca.devices[50] = MacDevice("BuiltInSpeakerDevice", "Speakers", mute={}, settable=set())
    assert audio.read_volume("BuiltInSpeakerDevice") == Volume(45, False)
    with pytest.raises(NotSupported):
        audio.set_level("BuiltInSpeakerDevice", 10)


def test_unknown_output_and_refusals():
    audio, ca, _ = rig()
    with pytest.raises(NoOutput):
        audio.read_volume("gone")
    with pytest.raises(NoOutput):
        audio.read_volume("BuiltInMicrophoneDevice")  # not an output
    ca.set_status = -50
    with pytest.raises(AudioUnavailable, match="refused to change"):
        audio.set_level(HS_UID, 10)
    ca.get_status = -50
    with pytest.raises(AudioUnavailable, match="refused to read"):
        audio.outputs()
    ca.list_status = -1
    with pytest.raises(AudioUnavailable, match="did not list"):
        audio.read_volume(HS_UID)


class FakeFunction:
    argtypes = None
    restype = None


class FakeLibrary:
    def __init__(self, path):
        self.path = path
        self.functions = {}

    def __getattr__(self, name):
        return self.functions.setdefault(name, FakeFunction())


def test_load_libraries_declares_the_signatures():
    loaded = []

    def loader(path):
        loaded.append(path)
        return FakeLibrary(path)

    ca, cf = load_libraries(loader)
    assert loaded == [mac.CORE_AUDIO, mac.CORE_FOUNDATION]
    assert len(ca.AudioObjectGetPropertyData.argtypes) == 6 and cf.CFRelease.restype is None
    audio = MacAudio(loader=loader)
    assert audio.ca is audio.ca and audio.cf.path == mac.CORE_FOUNDATION and len(loaded) == 4


def test_without_coreaudio():
    def loader(path):
        raise OSError(f"{path}: cannot open shared object file")

    with pytest.raises(AudioUnavailable, match="CoreAudio is not available"):
        MacAudio(loader=loader).outputs()


@pytest.mark.skipif(sys.platform == "darwin", reason="CoreAudio is there on a Mac")
def test_the_real_loader_needs_a_mac():
    with pytest.raises(AudioUnavailable):
        MacAudio().outputs()


def test_fourcc():
    assert mac.fourcc("dev#") == 0x64657623 and mac.fourcc("uid ") == 0x75696420
