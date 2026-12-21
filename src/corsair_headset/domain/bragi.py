"""Corsair's "Bragi" property protocol, as far as this library speaks it: two GET requests and their replies.

The receiver (and the HS80 on its cable) talk on their vendor HID collection (interface 3, usage page 0xFF42,
usage 1) with numbered 64-byte reports: requests go out as report 0x02, replies come back as report 0x01.
See docs/protocol.md for the sources.

Request: [0] 0x02 report ID, [1] target (0x09 = the headset behind the receiver, 0x08 = the device itself),
         [2] 0x02 = GET, [3] property, the rest 0.
Reply:   [0] 0x01 report ID, [1] 0x01 = relayed from the headset / 0x00 = from the device itself,
         [2] command echo, [3] status (0x00 ok, 0x05 no such property), [4..7] value (u32 little endian).

A reply does not say which property it answers, and every program that has the receiver open (iCUE) sees
every reply. So replies to other commands are skipped and a value only counts when two reads in a row agree
(`agree`); a single error status is read again too.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from .errors import BadReply

FRAME_SIZE = 64  # bytes written per request, the report ID included
REPORT_OUT, REPORT_IN = 0x02, 0x01
TARGET_SELF, TARGET_HEADSET = 0x08, 0x09
TARGETS = (TARGET_SELF, TARGET_HEADSET)
GET = 0x02
SET = 0x01  # never sent: listed for the gate and the documentation
STATUS_OK, STATUS_NO_PROPERTY = 0x00, 0x05
PROP_MODE = 0x03  # hardware / software mode: never touched (iCUE sets it before it changes the lighting)
PROP_BATTERY_LEVEL = 0x0F  # tenths of a percent, 0..1000
PROP_CHARGE_STATE = 0x10  # 1 charging, 2 discharging, 3 full (0 not charging)

LEVEL_MAX = 1000
CHARGING, DISCHARGING, FULL = 1, 2, 3


def get_request(target: int, prop: int) -> list[int]:
    """The 64 bytes written for a GET: report ID, target, GET, property, zeros."""
    return [REPORT_OUT, target, GET, prop] + [0] * (FRAME_SIZE - 4)


def source_of(target: int) -> int:
    """The source byte of a reply to `target`: 0x00 when the device answers itself, 0x01 when it is relayed."""
    return 0x00 if target == TARGET_SELF else 0x01


@dataclass(frozen=True)
class Reply:
    source: int
    command: int
    status: int
    value: int


def parse_reply(data: list[int]) -> Reply | None:
    """The reply in `data` (one input report), or None when it is not a Bragi reply."""
    if len(data) < 8 or data[0] != REPORT_IN:
        return None
    return Reply(data[1], data[2], data[3], data[4] | data[5] << 8 | data[6] << 16 | data[7] << 24)


def answers(reply: Reply | None, target: int) -> bool:
    """Whether `reply` is the answer to a GET on `target` (iCUE's lighting frames and other commands are not)."""
    return reply is not None and reply.source == source_of(target) and reply.command == GET


def reply_value(reply: Reply, target: int, prop: int) -> int:
    """The value of an answer; BadReply on an error status."""
    if reply.status == STATUS_NO_PROPERTY:
        raise BadReply(f"property 0x{prop:02x}: not supported on target 0x{target:02x}")
    if reply.status != STATUS_OK:
        raise BadReply(f"property 0x{prop:02x}: status 0x{reply.status:02x}")
    return reply.value


def valid_value(prop: int, value: int) -> bool:
    """Whether `value` can be an answer for `prop` (a larger one was meant for another request)."""
    return value <= (LEVEL_MAX if prop == PROP_BATTERY_LEVEL else FULL)


def agree(read: Callable[[], Reply], target: int, prop: int, tries: int = 4) -> int:
    """Read until two valid values in a row agree (a reply may have been meant for someone else).

    An error status counts as ours only when the same error comes twice in a row: a single one may be the answer
    to another program's GET (iCUE's), so it is read again, like a value that cannot be an answer. Exceptions of
    `read` (nothing answered) pass through. BadReply when an error repeats or no two reads agreed in `tries`.
    """
    last_value: int | None = None
    last_error: int | None = None
    for _ in range(tries):
        reply = read()
        if reply.status != STATUS_OK:
            if reply.status == last_error:
                reply_value(reply, target, prop)  # raises BadReply
            last_error, last_value = reply.status, None
            continue
        last_error = None
        if valid_value(prop, reply.value):
            if reply.value == last_value:
                return reply.value
            last_value = reply.value
        else:
            last_value = None
    raise BadReply(f"property 0x{prop:02x}: no two reads agreed")
