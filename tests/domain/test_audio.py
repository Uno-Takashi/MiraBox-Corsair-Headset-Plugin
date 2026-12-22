"""Outputs: the volume scalar, USB ids in hardware ids, and which output an action follows."""

import pytest

from corsair_headset.domain import audio
from corsair_headset.domain.audio import AUTO, DEFAULT, Endpoint, choose_output, headset_outputs
from corsair_headset.domain.errors import InvalidValue
from tests.factories import CABLE_PRODUCT, SPEAKERS, headset_endpoint, make_device


def test_levels_and_scalars():
    assert audio.level_of(0.12) == 12 and audio.level_of(0.455) == 46 and audio.level_of(1.7) == 100
    assert audio.level_of(-0.1) == 0
    assert audio.scalar_of(45) == 0.45
    for bad in (-1, 101, 4.5, True, "45"):
        with pytest.raises(InvalidValue):
            audio.check_level(bad)


def test_usb_ids():
    assert audio.usb_ids(r"{1}.USB\VID_1B1C&PID_0A6B&MI_00\6&28E18D9&1&0000") == (0x1B1C, 0x0A6B)
    assert audio.usb_ids("CORSAIR HS80 RGB Wireless Gaming Receiver:1B1C:0A6B AppleUSBAudioEngine:x") == (
        0x1B1C,
        0x0A6B,
    )
    assert audio.usb_ids(r"{1}.HDAUDIO\FUNC_01&VEN_10EC&DEV_0897") is None
    assert audio.usb_ids("") is None


def test_the_headset_output_by_usb_ids():
    hs, cable_out = headset_endpoint(1), headset_endpoint(2, pid=0x0A69)
    endpoints = [SPEAKERS, hs, cable_out]
    assert headset_outputs(endpoints) == [hs, cable_out]
    assert headset_outputs(endpoints, make_device(0x0A69, product=CABLE_PRODUCT)) == [cable_out]
    assert choose_output(endpoints, AUTO, make_device()) is hs


def test_the_default_comes_first():
    a, b = headset_endpoint(1), headset_endpoint(2, default=True)
    assert headset_outputs([a, b]) == [b, a]


def test_the_headset_output_by_name_when_no_ids():
    named = Endpoint("x", "ヘッドセット イヤフォン (CORSAIR HS80 RGB Wireless Gaming Headset)", "")
    other_corsair = Endpoint("y", "Speakers (CORSAIR VOID ELITE)", "")
    assert headset_outputs([SPEAKERS, other_corsair, named]) == [named]
    assert headset_outputs([SPEAKERS]) == []
    assert choose_output([SPEAKERS], AUTO) is None


def test_default_and_by_id():
    speakers = Endpoint(SPEAKERS.id, SPEAKERS.name, SPEAKERS.hardware_id, True)
    hs = headset_endpoint(1)
    assert choose_output([hs, speakers], DEFAULT) is speakers
    assert choose_output([hs], DEFAULT) is None
    assert choose_output([hs, speakers], hs.id) is hs
    assert choose_output([speakers], "gone") is None


def test_describe_output():
    assert audio.describe_output(AUTO) == "the headset's output"
    assert audio.describe_output(DEFAULT) == "the default output"
    assert audio.describe_output("abc") == "output abc"
