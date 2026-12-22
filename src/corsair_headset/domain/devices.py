"""The devices this library talks to, connected devices, their stable ids, and how a saved id finds its device.

Device table. The HS80 RGB Wireless receiver (1B1C:0A6B) relays requests on target 0x09 to the headset (checked
on a real receiver). The HS80 on its USB cable (1B1C:0A69) answers for itself on target 0x08 (per OpenLinkHub;
not yet checked): 0x08 is tried first, then 0x09. Other Corsair receivers (Virtuoso XT / SE, Void) use the same
frames per HeadsetControl but are not listed, because they are untested.

Device ids. Settings (a Stream Dock key, a script) refer to a device by a string that has to survive a restart
and a replug, and two identical receivers must get different ones. The id is ``<PID>-<suffix>``, for example
``0a6b-s1a2b3c4d`` or ``0a6b-p1a2b3c4d5e``: ``s<serial>`` when the USB device reports a serial number of its own
(stable whichever port), else ``p<hash of the HID path>`` (stable for the same USB port). A serial that two
connected devices share, or a placeholder such as ``000000``, is not trusted and the path is used.
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass

from .bragi import TARGET_HEADSET, TARGET_SELF

VID = 0x1B1C
USAGE_PAGE, USAGE = 0xFF42, 0x0001  # the vendor collection
INTERFACE = 3  # the USB interface of the vendor collection
DEFAULT_MODEL = "Headset"


@dataclass(frozen=True)
class DeviceKind:
    pid: int
    model: str  # the model when the product string says nothing
    connection: str  # "receiver" or "cable"
    targets: tuple[int, ...]  # where the battery is asked for, in order


DEVICES: dict[int, DeviceKind] = {
    0x0A6B: DeviceKind(0x0A6B, "HS80", "receiver", (TARGET_HEADSET,)),  # HS80 RGB Wireless receiver
    0x0A69: DeviceKind(0x0A69, "HS80", "cable", (TARGET_SELF, TARGET_HEADSET)),  # HS80 RGB Wireless on its cable
}
HEADSET_PIDS: tuple[int, ...] = tuple(DEVICES)
MODELS: tuple[str, ...] = tuple(dict.fromkeys(kind.model for kind in DEVICES.values()))


def model_name(product: str | None, pid: int) -> str:
    """'HS80' from 'CORSAIR HS80 RGB Wireless Gaming Receiver'; the table's model if the string says nothing."""
    m = re.match(r"\s*corsair\s+(\S+)", product or "", re.IGNORECASE)
    if m:
        return m.group(1)[:10]
    kind = DEVICES.get(pid)
    return kind.model if kind else DEFAULT_MODEL


@dataclass(frozen=True)
class FoundDevice:
    """One vendor collection found by a discovery adapter, before ids are given."""

    address: bytes  # what the adapter opens (the HID path)
    pid: int
    product: str = ""
    serial: str = ""


@dataclass(frozen=True)
class DeviceInfo:
    """One connected device: a receiver (with a headset behind it, or not) or a headset on its cable."""

    id: str
    address: bytes  # opaque to the domain: what the adapter opens
    pid: int
    product: str = ""  # the USB product string, e.g. "CORSAIR HS80 RGB Wireless Gaming Receiver"
    serial: str = ""

    @property
    def kind(self) -> DeviceKind | None:
        return DEVICES.get(self.pid)

    @property
    def model(self) -> str:
        return model_name(self.product, self.pid)

    @property
    def connection(self) -> str:
        return self.kind.connection if self.kind else "unknown"

    @property
    def targets(self) -> tuple[int, ...]:
        return self.kind.targets if self.kind else ()

    @property
    def name(self) -> str:
        """For people: "HS80 (receiver)", "HS80 (cable)"."""
        return f"{self.model} ({self.connection})"


_PLACEHOLDER_SERIAL = re.compile(r"^(.)\1*$")  # "0000", "FFFFFFFF": not a serial of its own


def usable_serial(serial: str | None) -> str:
    """The serial number cleaned to letters and digits, or "" when it is missing or a placeholder."""
    s = re.sub(r"[^0-9A-Za-z]", "", serial or "")[:32]
    return "" if not s or _PLACEHOLDER_SERIAL.match(s) else s


def make_device_id(pid: int, address: bytes, serial: str = "") -> str:
    """The id of a device (see the module docstring). `serial` must already be one that may be trusted."""
    suffix = f"s{serial}" if serial else "p" + hashlib.sha1(bytes(address)).hexdigest()[:10]
    return f"{pid:04x}-{suffix}"


def parse_device_id(device_id: str) -> tuple[int, str] | None:
    """(PID, suffix) of an id made by `make_device_id`, or None."""
    m = re.fullmatch(r"([0-9a-f]{4})-([sp][0-9A-Za-z]+)", device_id or "")
    return (int(m[1], 16), m[2]) if m else None


def build_devices(found: list[FoundDevice]) -> list[DeviceInfo]:
    """Ids for every found collection, in a stable order: receivers first (the table's order), then by id."""
    count: dict[tuple[int, str], int] = {}
    for f in found:
        key = (f.pid, usable_serial(f.serial))
        count[key] = count.get(key, 0) + 1
    devices = []
    for f in found:
        serial = usable_serial(f.serial)
        trusted = serial if serial and count[(f.pid, serial)] == 1 else ""
        devices.append(DeviceInfo(make_device_id(f.pid, f.address, trusted), f.address, f.pid, f.product, f.serial))
    order = list(DEVICES)
    return sorted(devices, key=lambda d: (order.index(d.pid) if d.pid in order else len(order), d.id))


def resolve(devices: list[DeviceInfo], device_id: str) -> DeviceInfo | None:
    """The device a setting refers to: "" = the first one; else by id, else the one device with the same PID.

    The second rule finds a receiver without a serial number that moved to another USB port. Two devices with
    that PID match nothing (no guess).
    """
    if not device_id:
        return devices[0] if devices else None
    for d in devices:
        if d.id == device_id:
            return d
    wanted = parse_device_id(device_id)
    if wanted is None:
        return None
    same = [d for d in devices if d.pid == wanted[0]]
    return same[0] if len(same) == 1 else None


def numbered_names(devices: list[DeviceInfo]) -> list[str]:
    """Names for a menu; identical names get a number ("HS80 (receiver) #2")."""
    names = [d.name for d in devices]
    seen: dict[str, int] = {}
    out = []
    for name in names:
        if names.count(name) > 1:
            seen[name] = seen.get(name, 0) + 1
            name = f"{name} #{seen[name]}"
        out.append(name)
    return out
