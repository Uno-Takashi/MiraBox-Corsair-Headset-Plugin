"""The choice of the audio gateway per system, and the gateway where there is no volume control."""

import pytest

from corsair_headset.adapters.audio import system_audio
from corsair_headset.adapters.audio.macos import MacAudio
from corsair_headset.adapters.audio.unsupported import UnsupportedAudio
from corsair_headset.adapters.audio.windows import WindowsAudio
from corsair_headset.domain.errors import NotSupported


def test_the_gateway_of_each_system():
    assert isinstance(system_audio("win32"), WindowsAudio)
    assert isinstance(system_audio("darwin"), MacAudio)
    linux = system_audio("linux")
    assert isinstance(linux, UnsupportedAudio) and linux.platform == "linux"
    assert system_audio() is not None


def test_no_volume_on_linux():
    audio = UnsupportedAudio("linux")
    for call in (audio.outputs, lambda: audio.read_volume("x"), lambda: audio.set_level("x", 1)):
        with pytest.raises(NotSupported, match="not available on linux"):
            call()
    with pytest.raises(NotSupported):
        audio.set_muted("x", True)
