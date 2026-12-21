"""The audio side: output devices, their volume, and which output an action follows.

The headset's volume is the operating system's output volume of the headset's audio device (turning the
headset's own volume wheel changes it). Nothing is written to the headset for that.

Which output (the `output` setting): `AUTO` ("") is the headset's own output, found by the USB ids in the
output's hardware id (Windows: ``{1}.USB\\VID_1B1C&PID_0A6B&MI_00\\...``; macOS: the model UID, which carries
``1B1C:0A6B``), else by its name ("CORSAIR" and the model). `DEFAULT` is the system's default output. Anything
else is the id of one output.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from .devices import HEADSET_PIDS, MODELS, VID, DeviceInfo
from .errors import InvalidValue

AUTO = ""
DEFAULT = "default"
LEVEL_MIN, LEVEL_MAX = 0, 100


@dataclass(frozen=True)
class Endpoint:
    """One audio output device."""

    id: str  # the system's id (Windows: "{0.0.0.00000000}.{guid}"; macOS: the device UID)
    name: str  # "Headset Earphone (CORSAIR HS80 RGB Wireless Gaming Headset)"
    hardware_id: str = ""  # what tells the USB device (see the module docstring)
    is_default: bool = False


@dataclass(frozen=True)
class Volume:
    level: int  # percent, 0..100
    muted: bool


def level_of(scalar: float) -> int:
    """A volume scalar (0.0..1.0, as the systems report it) in whole percent, as their own volume UI shows it."""
    return round(min(max(scalar, 0.0), 1.0) * 100)


def scalar_of(level: int) -> float:
    return check_level(level) / 100


def check_level(level: int) -> int:
    if isinstance(level, bool) or not isinstance(level, int) or not LEVEL_MIN <= level <= LEVEL_MAX:
        raise InvalidValue(f"volume {level!r} is not a whole percent 0..100")
    return level


_USB_IDS = (
    re.compile(r"VID_([0-9A-F]{4})&PID_([0-9A-F]{4})", re.IGNORECASE),  # Windows device instance ids
    re.compile(r"(?<![0-9A-F])([0-9A-F]{4}):([0-9A-F]{4})(?![0-9A-F])", re.IGNORECASE),  # macOS model UIDs
)


def usb_ids(hardware_id: str) -> tuple[int, int] | None:
    """(vendor id, product id) found in a hardware id, or None."""
    for pattern in _USB_IDS:
        m = pattern.search(hardware_id or "")
        if m:
            return int(m[1], 16), int(m[2], 16)
    return None


def headset_outputs(endpoints: list[Endpoint], device: DeviceInfo | None = None) -> list[Endpoint]:
    """The outputs of the headset: of `device` when it is known, else of any headset in the device table.

    By USB ids first; when no output has them, by name ("CORSAIR" and the model). The default output comes first.
    """
    pids = (device.pid,) if device else HEADSET_PIDS
    found = [e for e in endpoints if (ids := usb_ids(e.hardware_id)) and ids[0] == VID and ids[1] in pids]
    if not found:
        models = (device.model,) if device else MODELS
        found = [
            e for e in endpoints if "corsair" in e.name.lower() and any(m.lower() in e.name.lower() for m in models)
        ]
    return sorted(found, key=lambda e: not e.is_default)


def choose_output(endpoints: list[Endpoint], setting: str, device: DeviceInfo | None = None) -> Endpoint | None:
    """The output an action with this `output` setting follows, or None when it is not there."""
    if setting == DEFAULT:
        return next((e for e in endpoints if e.is_default), None)
    if setting:
        return next((e for e in endpoints if e.id == setting), None)
    found = headset_outputs(endpoints, device)
    return found[0] if found else None


def describe_output(setting: str) -> str:
    """For messages: "the headset's output", "the default output", "output <id>"."""
    if setting == DEFAULT:
        return "the default output"
    return f"output {setting}" if setting else "the headset's output"
