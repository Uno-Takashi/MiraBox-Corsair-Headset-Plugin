"""The real Windows Core Audio binding (adapters/audio/windows_api.py through windows.py), reads only.

Runs on Windows only (CI's Windows runner and a developer's machine): lists the outputs and reads the volume of
each. It never changes the volume or the mute.
"""

import sys

import pytest

from corsair_headset.domain.audio import Endpoint, Volume

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows Core Audio")


def test_list_the_outputs_and_read_their_volume():
    from corsair_headset.adapters.audio.windows import WindowsAudio

    audio = WindowsAudio()
    outputs = audio.outputs()
    assert all(isinstance(e, Endpoint) and e.id and e.name for e in outputs)
    assert sum(e.is_default for e in outputs) <= 1
    for e in outputs:
        v = audio.read_volume(e.id)
        assert isinstance(v, Volume) and 0 <= v.level <= 100
