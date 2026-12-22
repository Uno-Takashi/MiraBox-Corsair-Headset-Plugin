"""The wire: GET requests and their replies over an open HID handle of the vendor collection.

Ported from the author's Room-Controller plugin (adapters/corsair/receiver.py); the protocol facts come from
Sapd/HeadsetControl and jurkovic-nikola/OpenLinkHub (see docs/protocol.md; no code was copied from them).

Every frame goes through `Transport.write`, which asks the domain's request gate first: only the GETs of the
battery level (0x0F) and the charge state (0x10) pass. Before each request, replies still queued (late ones, or
meant for iCUE) are drained. A reply only counts when it answers a GET on the target asked, and a value only
when two reads in a row agree, because iCUE's replies (lighting frames, its own GETs) reach every program that
has the receiver open; a single error status may be the answer to iCUE's own GET, so it is read again too. A
headset that is off, asleep or out of range does not answer at all: the request times out (`Silent`), and the
battery reading says so.
"""

from __future__ import annotations

import threading
import time
from typing import Any

from ...domain.battery import Battery
from ...domain.bragi import (
    PROP_BATTERY_LEVEL,
    PROP_CHARGE_STATE,
    Reply,
    agree,
    answers,
    get_request,
    parse_reply,
)
from ...domain.errors import BadReply, NotSupported
from ...domain.gate import request_verdict

# One request at a time, for every device of this process: a reply does not say who asked.
lock = threading.RLock()

DRAIN_LIMIT = 64  # reports read away before a request at most
READ_SIZE = 64


class Silent(Exception):
    """Nothing answered on that target in time (the headset is off, asleep or out of range)."""


class Transport:
    """One open handle (hidapi's `hid.device` shape: `write`, `read(size, timeout_ms)`, `close`)."""

    def __init__(self, dev: Any, timeout: float = 1.0, read_timeout_ms: float = 50):
        self.dev = dev
        self.timeout = timeout  # how long to wait for each answer (0.15-0.25 s seen with iCUE busy)
        self.read_timeout_ms = max(1, int(read_timeout_ms))  # 0 would block in hidapi

    def write(self, data: list[int]) -> None:
        """Write one frame, if the request gate lets it pass (NotSupported otherwise)."""
        reason = request_verdict(data)
        if reason:
            raise NotSupported(reason)
        if self.dev.write(data) < 0:
            raise OSError("write failed")

    def drain(self) -> None:
        # A timeout of 0 would block in hidapi: wait 1 ms for each queued report.
        for _ in range(DRAIN_LIMIT):
            if not self.dev.read(READ_SIZE, 1):
                return

    def get(self, target: int, prop: int) -> Reply:
        """One GET and the first reply that answers a GET on `target` (its status may be an error). Raises Silent
        if nothing answers in time."""
        self.drain()
        self.write(get_request(target, prop))
        deadline = time.monotonic() + self.timeout
        while time.monotonic() < deadline:
            reply = parse_reply(list(self.dev.read(READ_SIZE, self.read_timeout_ms)))
            if reply is not None and answers(reply, target):
                return reply
        raise Silent(f"no answer on target 0x{target:02x}")

    def agreed(self, target: int, prop: int) -> int:
        """A value two reads in a row agree on (an error status only counts when it repeats)."""
        return agree(lambda: self.get(target, prop), target, prop)

    def battery(self, targets: tuple[int, ...]) -> Battery:
        """The battery from the first target that answers; `connected=False` when none does.

        A target that refuses (the receiver itself, when the HS80 is not on its cable) moves on to the next one.
        The charge state is optional: the level alone is still worth showing.
        """
        for target in targets:
            try:
                level = self.agreed(target, PROP_BATTERY_LEVEL)
            except Silent:
                continue
            except BadReply:
                if target != targets[-1]:
                    continue
                raise
            try:
                charge = self.agreed(target, PROP_CHARGE_STATE)
            except (BadReply, Silent):
                charge = None
            return Battery(connected=True, level=level, charge_state=charge)
        return Battery(connected=False)
