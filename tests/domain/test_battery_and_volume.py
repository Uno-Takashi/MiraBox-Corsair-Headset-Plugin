"""The battery reading and the volume steps."""

import pytest

from corsair_headset.domain import volume as vol
from corsair_headset.domain.battery import OFF, Battery
from corsair_headset.domain.bragi import CHARGING, DISCHARGING, FULL


def test_battery():
    b = Battery(True, 760, DISCHARGING)
    assert (b.percent, b.charging, b.full, b.on_power, b.charge_text) == (76, False, False, False, "discharging")
    assert Battery(True, 1000, FULL).on_power and Battery(True, 1000, FULL).charge_text == "full"
    assert Battery(True, 420, CHARGING).charging and Battery(True, 420, CHARGING).on_power
    assert Battery(True, 2000, 0).percent == 100 and Battery(True, 5, 0).charge_text == "not charging"
    assert Battery(True, 760, None).charge_text == "unknown" and Battery(True, 760, 7).charge_text == "state 7"


def test_battery_off():
    assert (OFF.connected, OFF.percent, OFF.charging, OFF.charge_text) == (False, None, False, "off")
    assert Battery(False, 760, CHARGING).percent is None and not Battery(False, 760, CHARGING).charging


@pytest.mark.parametrize(
    ("setting", "step"), [("1", 1), ("2", 2), ("5", 5), (5, 5), ("3", 2), ("x", 2), (None, 2), ("", 2)]
)
def test_parse_step(setting, step):
    assert vol.parse_step(setting) == step


@pytest.mark.parametrize(
    ("level", "ticks", "step", "want"),
    [
        (45, 1, 5, 50),
        (45, -1, 5, 40),
        (46, 1, 2, 48),
        (45, 1, 2, 46),
        (45, -1, 2, 44),
        (45, 3, 1, 48),
        (99, 1, 5, 100),
        (100, 2, 5, 100),
        (1, -1, 2, 0),
        (0, -1, 1, 0),
        (45, 0, 5, 45),
    ],
)
def test_stepped(level, ticks, step, want):
    assert vol.stepped(level, ticks, step) == want
