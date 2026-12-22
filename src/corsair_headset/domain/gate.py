"""The request rules: which HID interfaces may be opened, and what may be sent to them.

This library only ever reads two values: the battery level (property 0x0F) and the charge state (0x10). Every
frame the HID adapter writes passes `request_verdict` first, and only these pass: a 64-byte report 0x02 with a
GET (0x02) of property 0x0F or 0x10 on target 0x08 or 0x09, and nothing after the property. Everything else is
refused: SET (0x01) of anything, the hardware / software mode (property 0x03, which iCUE switches before it
changes the lighting), any other property or command, other report IDs and other sizes.

Only the vendor collection of the devices in the device table is opened (`open_verdict`).
"""

from __future__ import annotations

from collections.abc import Sequence

from .bragi import FRAME_SIZE, GET, PROP_BATTERY_LEVEL, PROP_CHARGE_STATE, REPORT_OUT, TARGETS
from .devices import DEVICES, INTERFACE, USAGE, USAGE_PAGE, VID

ALLOWED_PROPERTIES: frozenset[int] = frozenset({PROP_BATTERY_LEVEL, PROP_CHARGE_STATE})
ALLOWED_COMMANDS: frozenset[int] = frozenset({GET})


def request_verdict(data: Sequence[int]) -> str | None:
    """None if this frame may be written, else why not."""
    if len(data) != FRAME_SIZE:
        return f"only {FRAME_SIZE}-byte frames are sent, not {len(data)}"
    if data[0] != REPORT_OUT:
        return f"report 0x{data[0]:02x} is never sent"
    if data[1] not in TARGETS:
        return f"target 0x{data[1]:02x} is never addressed"
    if data[2] not in ALLOWED_COMMANDS:
        return f"command 0x{data[2]:02x} is never sent (only GET)"
    if data[3] not in ALLOWED_PROPERTIES:
        return f"property 0x{data[3]:02x} is never read (only the battery level and the charge state)"
    if any(data[4:]):
        return "nothing may follow the property"
    return None


def open_verdict(vendor_id: int, product_id: int, usage_page: int, usage: int, interface: int) -> str | None:
    """None if this HID interface may be opened, else why not.

    Windows and macOS report the collection's usage page and usage; the libusb backend on Linux reports 0 for
    both, and then the interface number decides.
    """
    if vendor_id != VID or product_id not in DEVICES:
        return f"{vendor_id:04x}:{product_id:04x} is not in the device table"
    if usage_page or usage:
        if (usage_page, usage) != (USAGE_PAGE, USAGE):
            return f"usage page 0x{usage_page:04x} usage 0x{usage:04x} is not the vendor collection"
    elif interface != INTERFACE:
        return f"interface {interface} is not the vendor interface"
    return None
