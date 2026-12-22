"""Corsair wireless headsets: the battery over their USB receiver (HID, no vendor software) and the volume of their
audio output (the system's setting).

    from corsair_headset import discover, open_device

    for info in discover():                 # every receiver and cabled headset plugged in
        print(info.id, info.name)           # "0a6b-s1a2b3c4d", "HS80 (receiver)"
    headset = open_device()                 # the first one (""), or open_device(info.id)
    b = headset.read_battery()              # Battery(connected=True, level=760, charge_state=2): 76 %
    v = headset.read_volume()               # Volume(level=45, muted=False) of the headset's output
    headset.set_volume(30)                  # the system's output volume, read back
    headset.toggle_mute()

Layers (each imports only the ones before it): `domain` (the device table, frames, request rules, matching;
pure), `application` (use cases, ports, the shared monitors), `adapters` (hid, audio, simulator, render,
streamdock, cli). This module and `library` wire them for library users; `main` wires the MiraBox Stream Dock
plugin. See docs/protocol.md.
"""

from ._version import VERSION as __version__
from .application.headset import Headset
from .domain.audio import AUTO, DEFAULT, Endpoint, Volume
from .domain.battery import Battery
from .domain.devices import DEVICES, DeviceInfo, resolve
from .domain.errors import (
    AudioUnavailable,
    BadReply,
    DeviceNotFound,
    HeadsetError,
    InvalidValue,
    NoOutput,
    NoReceiver,
    NotSupported,
)
from .library import SIMULATOR_ENV, discover, open_device, outputs

__all__ = [
    "AUTO",
    "DEFAULT",
    "DEVICES",
    "SIMULATOR_ENV",
    "AudioUnavailable",
    "BadReply",
    "Battery",
    "DeviceInfo",
    "DeviceNotFound",
    "Endpoint",
    "Headset",
    "HeadsetError",
    "InvalidValue",
    "NoOutput",
    "NoReceiver",
    "NotSupported",
    "Volume",
    "__version__",
    "discover",
    "open_device",
    "outputs",
    "resolve",
]
