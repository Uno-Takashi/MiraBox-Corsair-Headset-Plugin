"""The Windows audio gateway (adapters/audio/windows.py) with fake COM objects, on any system.

The fakes stand in for what `windows_api` returns (the comtypes interfaces); every call is checked to run on the
gateway's one worker thread.
"""

import sys
import threading
import time
import types

import pytest

from corsair_headset.adapters.audio import windows
from corsair_headset.adapters.audio.windows import WindowsAudio
from corsair_headset.domain.audio import Volume
from corsair_headset.domain.errors import AudioUnavailable, InvalidValue, NoOutput

HS_ID = "{0.0.0.00000000}.{76415496-6242-4da0-955d-a626de3524b6}"
SPK_ID = "{0.0.0.00000000}.{580d22a1-aed2-4250-bee0-f257e13f2672}"


class Threads:
    seen: set[int] = set()

    @classmethod
    def note(cls):
        cls.seen.add(threading.get_ident())


class FakeVolume:
    def __init__(self, scalar=0.12, muted=False):
        self.scalar, self.muted, self.fail = scalar, muted, None

    def _check(self):
        Threads.note()
        if self.fail:
            raise self.fail

    def GetMasterVolumeLevelScalar(self):
        self._check()
        return self.scalar

    def GetMute(self):
        self._check()
        return 1 if self.muted else 0

    def SetMasterVolumeLevelScalar(self, value, context):
        self._check()
        assert context is None
        self.scalar = value

    def SetMute(self, value, context):
        self._check()
        assert context is None and value in (0, 1)
        self.muted = bool(value)


class FakeDevice:
    def __init__(self, endpoint_id, name, path, volume):
        self.endpoint_id, self.props, self.volume = endpoint_id, {"name": name, "path": path}, volume

    def OpenPropertyStore(self, mode):
        Threads.note()
        assert mode == 0  # STGM_READ
        return self.props


class FakeCollection:
    def __init__(self, devices):
        self.devices = devices

    def GetCount(self):
        return len(self.devices)

    def Item(self, i):
        return self.devices[i]


class FakeEnumerator:
    def __init__(self, devices, default):
        self.devices, self.default = devices, default
        self.listed = 0
        self.looked_up: list[str] = []

    def GetDefaultAudioEndpoint(self, flow, role):
        assert (flow, role) == (0, 1)
        if self.default is None:
            raise OSError("E_NOTFOUND")
        return next(d for d in self.devices if d.endpoint_id == self.default)

    def EnumAudioEndpoints(self, flow, mask):
        Threads.note()
        assert (flow, mask) == (0, 1)
        self.listed += 1
        return FakeCollection(self.devices)

    def GetDevice(self, endpoint_id):
        self.looked_up.append(endpoint_id)
        for d in self.devices:
            if d.endpoint_id == endpoint_id:
                return d
        raise OSError("E_NOTFOUND")


class FakeApi:
    E_RENDER, E_MULTIMEDIA, DEVICE_STATE_ACTIVE, STGM_READ = 0, 1, 1, 0
    PKEY_DEVICE_FRIENDLY_NAME, PKEY_DEVICE_PATH = "name", "path"

    def __init__(self, enumerator):
        self.enumerator = enumerator

    def create_enumerator(self):
        return self.enumerator

    def device_id(self, device):
        return device.endpoint_id

    def read_string(self, store, key):
        return store.get(key)

    def activate_volume(self, device):
        Threads.note()
        return device.volume


def rig(default=HS_ID, **options):
    hs = FakeDevice(
        HS_ID,
        "Headset Earphone (CORSAIR HS80 RGB Wireless Gaming Headset)",
        r"{1}.USB\VID_1B1C&PID_0A6B&MI_00\6&2",
        FakeVolume(0.12),
    )
    spk = FakeDevice(SPK_ID, None, None, FakeVolume(0.68, True))
    enumerator = FakeEnumerator([spk, hs], default)
    Threads.seen = set()
    return WindowsAudio(lambda: FakeApi(enumerator), **options), enumerator, hs, spk


def test_outputs():
    audio, enumerator, hs, spk = rig()
    outputs = audio.outputs()
    assert [(e.id, e.name, e.is_default) for e in outputs] == [(SPK_ID, SPK_ID, False), (HS_ID, hs.props["name"], True)]
    assert outputs[1].hardware_id.startswith(r"{1}.USB\VID_1B1C&PID_0A6B") and outputs[0].hardware_id == ""
    assert Threads.seen == {audio._thread.ident} != {threading.get_ident()}


def test_the_list_is_kept_for_a_moment():
    audio, enumerator, _, _ = rig()
    audio.outputs()
    audio.outputs()
    assert enumerator.listed == 1
    audio.list_ttl = 0
    audio.outputs()
    assert enumerator.listed == 2


def test_no_default_output():
    audio, _, _, _ = rig(default=None)
    assert not any(e.is_default for e in audio.outputs())


def test_read_and_set_the_volume():
    audio, enumerator, hs, spk = rig()
    assert audio.read_volume(HS_ID) == Volume(12, False)
    assert audio.read_volume(SPK_ID) == Volume(68, True)
    audio.set_level(HS_ID, 30)
    audio.set_muted(HS_ID, True)
    assert hs.volume.scalar == 0.3 and hs.volume.muted
    assert audio.read_volume(HS_ID) == Volume(30, True)
    audio.set_muted(HS_ID, False)
    assert not hs.volume.muted
    assert enumerator.looked_up == [HS_ID, SPK_ID]  # each interface is activated once
    with pytest.raises(InvalidValue):
        audio.set_level(HS_ID, 120)


def test_an_unplugged_output_is_forgotten():
    audio, enumerator, hs, _ = rig()
    audio.read_volume(HS_ID)
    audio.outputs()
    hs.volume.fail = OSError("AUDCLNT_E_DEVICE_INVALIDATED")
    with pytest.raises(AudioUnavailable, match="reading the volume: AUDCLNT_E_DEVICE_INVALIDATED"):
        audio.read_volume(HS_ID)
    hs.volume.fail = None
    assert audio.read_volume(HS_ID) == Volume(12, False)
    assert enumerator.looked_up == [HS_ID, HS_ID] and audio._listed is None
    with pytest.raises(NoOutput, match="output gone is not there"):
        audio.read_volume("gone")


def test_the_binding_is_missing():
    def missing():
        raise ImportError("No module named 'comtypes'")

    audio = WindowsAudio(missing)
    for _ in range(2):
        with pytest.raises(AudioUnavailable, match="audio binding missing"):
            audio.outputs()


def test_core_audio_is_not_available():
    class Broken(FakeApi):
        def create_enumerator(self):
            raise OSError("REGDB_E_CLASSNOTREG")

    audio = WindowsAudio(lambda: Broken(None))
    with pytest.raises(AudioUnavailable, match="Core Audio is not available"):
        audio.read_volume(HS_ID)


def test_a_call_that_does_not_return():
    audio, enumerator, _, _ = rig(timeout=0.05)
    original = enumerator.EnumAudioEndpoints

    def slow(flow, mask):
        time.sleep(0.3)
        return original(flow, mask)

    enumerator.EnumAudioEndpoints = slow
    with pytest.raises(AudioUnavailable, match="did not answer"):
        audio.outputs()


def test_load_api_initialises_com_on_the_calling_thread(monkeypatch):
    calls = []
    fake = types.SimpleNamespace(initialize_thread=lambda: calls.append(threading.get_ident()))
    monkeypatch.setitem(sys.modules, "corsair_headset.adapters.audio.windows_api", fake)
    assert windows.load_api() is fake and calls == [threading.get_ident()]


@pytest.mark.skipif(sys.platform == "win32", reason="on Windows this would initialise COM in the test thread")
def test_the_real_binding_needs_windows():
    with pytest.raises(ImportError):
        windows.load_api()
