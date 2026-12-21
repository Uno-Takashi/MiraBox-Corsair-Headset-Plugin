"""The request gate: only the two battery GETs pass; only the vendor collection of known devices is opened."""

import pytest

from corsair_headset.domain import gate
from corsair_headset.domain.bragi import PROP_BATTERY_LEVEL, PROP_CHARGE_STATE, PROP_MODE, SET, get_request


@pytest.mark.parametrize("target", [0x08, 0x09])
@pytest.mark.parametrize("prop", [PROP_BATTERY_LEVEL, PROP_CHARGE_STATE])
def test_the_battery_gets_pass(target, prop):
    assert gate.request_verdict(get_request(target, prop)) is None


def test_set_never_passes():
    frame = get_request(0x09, PROP_BATTERY_LEVEL)
    frame[2] = SET
    assert "only GET" in gate.request_verdict(frame)


def test_software_mode_is_never_touched():
    assert "never read" in gate.request_verdict(get_request(0x09, PROP_MODE))
    frame = [0x02, 0x09, SET, PROP_MODE, 0x02] + [0] * 59  # what iCUE sends to take over the lighting
    assert gate.request_verdict(frame) is not None


@pytest.mark.parametrize("prop", [p for p in range(0x100) if p not in (PROP_BATTERY_LEVEL, PROP_CHARGE_STATE)])
def test_no_other_property_passes(prop):
    assert gate.request_verdict(get_request(0x09, prop)) is not None


def test_frames_of_other_shapes():
    good = get_request(0x09, PROP_BATTERY_LEVEL)
    assert "64-byte" in gate.request_verdict(good[:63])
    assert "64-byte" in gate.request_verdict(good + [0])
    assert "report 0x01" in gate.request_verdict([0x01] + good[1:])
    assert "target 0x0a" in gate.request_verdict([0x02, 0x0A] + good[2:])
    assert "nothing may follow" in gate.request_verdict(good[:4] + [1] + good[5:])
    assert "nothing may follow" in gate.request_verdict(good[:-1] + [1])
    assert "command 0x06" in gate.request_verdict([0x02, 0x09, 0x06] + good[3:])


def test_open_verdict():
    assert gate.open_verdict(0x1B1C, 0x0A6B, 0xFF42, 0x0001, 3) is None
    assert gate.open_verdict(0x1B1C, 0x0A69, 0xFF42, 0x0001, 3) is None
    assert gate.open_verdict(0x1B1C, 0x0A6B, 0, 0, 3) is None  # libusb on Linux: no usage, interface 3
    assert "interface 0" in gate.open_verdict(0x1B1C, 0x0A6B, 0, 0, 0)
    assert "vendor collection" in gate.open_verdict(0x1B1C, 0x0A6B, 0xFF42, 0x0002, 3)  # the events collection
    assert "vendor collection" in gate.open_verdict(0x1B1C, 0x0A6B, 0x000C, 0x0001, 3)  # consumer control
    assert "device table" in gate.open_verdict(0x1B1C, 0x1B2D, 0xFF42, 0x0001, 3)  # a keyboard
    assert "device table" in gate.open_verdict(0x3710, 0x0A6B, 0xFF42, 0x0001, 3)
