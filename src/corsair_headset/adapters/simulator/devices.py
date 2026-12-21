"""Simulated Corsair devices behind hidapi's shape: headsets, receivers, cabled headsets and a bus of several.

- `SimulatedHeadset`: the battery (level in tenths of a percent, charge state), switched on or not.
- `SimulatedReceiver` (1B1C:0A6B): relays GETs on target 0x09 to its headset (silence while the headset is off
  or none is paired); the receiver itself (target 0x08) has no battery and answers "no such property".
- `SimulatedCable` (1B1C:0A69): the HS80 on its USB cable, which answers for itself on target 0x08.
- `SimulatedBus`: several devices, with hidapi's `enumerate()` / `open()` shape, so the HID gateway runs on it
  unchanged.

Each device lists the collections of its interface 3 the way Windows does (the consumer control, the vendor
commands collection, the vendor events collection); only the commands collection takes writes. Like iCUE on a
real receiver, every request is preceded by lighting replies meant for someone else (`chatter`). Any frame the
request gate would refuse raises OSError, so a test fails if the library ever sends one.
"""

from __future__ import annotations

import time
from itertools import count

from ...domain.bragi import (
    DISCHARGING,
    REPORT_IN,
    STATUS_NO_PROPERTY,
    STATUS_OK,
    TARGET_HEADSET,
    TARGET_SELF,
)
from ...domain.devices import INTERFACE, USAGE, USAGE_PAGE, VID
from ...domain.gate import request_verdict

_paths = count(1)
LIGHTING = [REPORT_IN, 0x01, 0x06, 0x00, 0x04] + [0] * 59  # iCUE's lighting frames, answered all the time
COLLECTIONS = ((0x000C, 0x0001), (USAGE_PAGE, USAGE), (USAGE_PAGE, 0x0002))  # interface 3 on Windows


def reply(source: int, status: int, value: int = 0) -> list[int]:
    """A reply report as the receiver sends it."""
    return [REPORT_IN, source, 0x02, status] + list(value.to_bytes(4, "little")) + [0] * 56


class SimulatedHeadset:
    """One headset: its battery, and whether it is switched on and in range."""

    def __init__(self, level: int = 760, charge_state: int = DISCHARGING, on: bool = True):
        self.level = level  # tenths of a percent
        self.charge_state = charge_state
        self.on = on
        self.statuses: dict[int, int] = {}  # property -> status to answer with instead of 0x00

    def answer(self, prop: int, source: int) -> list[int]:
        values = {0x0F: self.level, 0x10: self.charge_state}
        status = self.statuses.get(prop, STATUS_OK)
        return reply(source, status, values[prop] if status == STATUS_OK else 0)


class SimulatedDevice:
    """One USB device with the collections of its interface 3."""

    def __init__(self, pid: int, headset: SimulatedHeadset | None, product: str, serial: str = "", chatter: int = 2):
        self.pid = pid
        self.headset = headset
        self.product = product
        self.serial = serial
        self.chatter = chatter  # replies meant for iCUE queued before each answer
        n = next(_paths)
        self.paths = {
            c: f"\\\\?\\HID#VID_{VID:04X}&PID_{pid:04X}&MI_03&Col0{i + 1}#sim&{n}#{{4d1e55b2}}".encode()
            for i, c in enumerate(COLLECTIONS)
        }
        self.sent: list[list[int]] = []  # every frame written, in order
        self.foreign: list[list[int]] = []  # replies for another program, queued before the next answer
        self.queue: list[list[int]] = []
        self.opened = 0
        self.closed = 0

    @property
    def path(self) -> bytes:
        return self.paths[(USAGE_PAGE, USAGE)]

    def entries(self) -> list[dict]:
        return [
            {
                "path": path,
                "vendor_id": VID,
                "product_id": self.pid,
                "serial_number": self.serial,
                "manufacturer_string": "Corsair",
                "product_string": self.product,
                "usage_page": usage_page,
                "usage": usage,
                "interface_number": INTERFACE,
            }
            for (usage_page, usage), path in self.paths.items()
        ]

    def relay(self, target: int) -> tuple[SimulatedHeadset | None, int] | None:  # pragma: no cover - overridden
        """Who answers a request on `target`: (headset or None for the device itself, source), or None (silence)."""
        raise NotImplementedError

    def write(self, data) -> int:
        data = list(data)
        reason = request_verdict(data)
        if reason:
            raise OSError(f"refused by the simulated device: {reason}")
        self.sent.append(data)
        target, prop = data[1], data[3]
        self.queue += [list(LIGHTING) for _ in range(self.chatter)] + self.foreign
        self.foreign = []
        who = self.relay(target)
        if who is not None:
            headset, source = who
            self.queue.append(headset.answer(prop, source) if headset else reply(source, STATUS_NO_PROPERTY))
        return len(data)

    def read(self, size: int, timeout_ms: int) -> list[int]:
        if timeout_ms <= 0:
            raise OSError("a timeout of 0 blocks in hidapi")
        if self.queue:
            return self.queue.pop(0)[:size]
        time.sleep(min(timeout_ms, 1) / 1000)  # nothing queued: wait like the real read (briefly)
        return []


class SimulatedReceiver(SimulatedDevice):
    """The HS80 RGB Wireless receiver (1B1C:0A6B) and the headset paired with it (None = none)."""

    def __init__(self, headset: SimulatedHeadset | None = None, serial: str = "", chatter: int = 2):
        super().__init__(0x0A6B, headset, "CORSAIR HS80 RGB Wireless Gaming Receiver", serial, chatter)

    def relay(self, target: int) -> tuple[SimulatedHeadset | None, int] | None:
        if target == TARGET_SELF:
            return None, 0x00  # the receiver has no battery
        if self.headset is None or not self.headset.on:
            return None  # nobody answers on the radio
        return self.headset, 0x01


class SimulatedCable(SimulatedDevice):
    """The HS80 RGB Wireless on its USB cable (1B1C:0A69): it answers for itself on target 0x08."""

    def __init__(self, headset: SimulatedHeadset, serial: str = "", chatter: int = 0):
        super().__init__(0x0A69, headset, "CORSAIR HS80 RGB Wireless Gaming Headset", serial, chatter)

    def relay(self, target: int) -> tuple[SimulatedHeadset | None, int] | None:
        if target == TARGET_HEADSET:
            return None  # nothing behind it
        return self.headset, 0x00


class _Handle:
    """What `SimulatedBus.open()` returns: hidapi's `hid.device` calls, forwarded to one collection."""

    def __init__(self, device: SimulatedDevice, collection: tuple[int, int]):
        self.device = device
        self.collection = collection
        self.closed = False
        device.opened += 1

    def write(self, data) -> int:
        if self.closed:
            raise OSError("handle closed")
        if self.collection != (USAGE_PAGE, USAGE):
            raise OSError(f"collection {self.collection} does not take requests")
        return self.device.write(data)

    def read(self, size: int, timeout_ms: int = 0) -> list[int]:
        if self.closed:
            raise OSError("handle closed")
        return self.device.read(size, timeout_ms)

    def close(self) -> None:
        if not self.closed:
            self.closed = True
            self.device.closed += 1


class SimulatedBus:
    """Several simulated devices behind hidapi's `enumerate()` / `open()`; plug and unplug them at will."""

    timing = {"timeout": 0.05, "read_timeout_ms": 1}

    def __init__(self, *devices: SimulatedDevice):
        self.devices = list(devices)

    @classmethod
    def single(cls, **headset) -> SimulatedBus:
        """One receiver with one headset (keyword arguments go to SimulatedHeadset)."""
        return cls(SimulatedReceiver(SimulatedHeadset(**headset), serial="SIM0A6B0001"))

    @property
    def receiver(self) -> SimulatedDevice:
        return self.devices[0]

    @property
    def headset(self) -> SimulatedHeadset | None:
        return self.devices[0].headset

    def plug(self, device: SimulatedDevice) -> None:
        self.devices.append(device)

    def unplug(self, device: SimulatedDevice) -> None:
        self.devices.remove(device)

    def enumerate(self) -> list[dict]:
        return [e for d in self.devices for e in d.entries()]

    def open(self, path: bytes) -> _Handle:
        for d in self.devices:
            for collection, p in d.paths.items():
                if p == path:
                    return _Handle(d, collection)
        raise OSError("device not connected")

    @property
    def sent(self) -> list[list[int]]:
        return [f for d in self.devices for f in d.sent]
