"""`Headset`: one device, its battery and its audio output, the object the library hands out (`open_device`)."""

from __future__ import annotations

from ..domain.audio import AUTO, Endpoint, Volume
from ..domain.battery import Battery
from ..domain.devices import DeviceInfo
from . import use_cases
from .ports import AudioGateway, HeadsetGateway


class Headset:
    """One device found by discovery. Each call opens the device or asks the audio system afresh.

    The battery is read over HID (only the two battery GETs are ever sent). The volume is the system's volume of
    the headset's output device (`output`: "" = found automatically, "default" = the default output, or an
    output id); changing it changes the system's setting, never the headset.
    """

    def __init__(self, info: DeviceInfo, gateway: HeadsetGateway, audio: AudioGateway):
        self.info = info
        self.gateway = gateway
        self.audio = audio

    @property
    def id(self) -> str:
        return self.info.id

    @property
    def model(self) -> str:
        return self.info.model

    @property
    def name(self) -> str:
        return self.info.name

    def read_battery(self) -> Battery:
        """Level and charge state; `connected=False` while the headset is off, asleep or out of range."""
        return self.gateway.read_battery(self.info)

    def output(self, output: str = AUTO) -> Endpoint:
        """The output device the volume calls use. Raises NoOutput when it is not there."""
        return use_cases.find_output(self.audio, output, self.info)

    def read_volume(self, output: str = AUTO) -> Volume:
        return use_cases.read_volume(self.audio, output, self.info).volume

    def set_volume(self, level: int, output: str = AUTO) -> Volume:
        """Set the volume to `level` percent (0..100); returns what was read back."""
        return use_cases.set_volume(self.audio, level, output, self.info).volume

    def set_mute(self, muted: bool, output: str = AUTO) -> Volume:
        return use_cases.set_mute(self.audio, muted, output, self.info).volume

    def toggle_mute(self, output: str = AUTO) -> Volume:
        return use_cases.set_mute(self.audio, None, output, self.info).volume

    def status(self, output: str = AUTO) -> use_cases.Status:
        """The battery and the volume; each part says why it could not be read."""
        return use_cases.read_status(self.gateway, self.audio, self.info.id, output)
