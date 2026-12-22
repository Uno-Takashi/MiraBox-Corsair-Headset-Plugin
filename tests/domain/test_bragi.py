"""The Bragi frames and replies, and the two-reads rule."""

import pytest

from corsair_headset.domain import bragi
from corsair_headset.domain.errors import BadReply


def test_get_request():
    frame = bragi.get_request(0x09, 0x0F)
    assert frame == [0x02, 0x09, 0x02, 0x0F] + [0] * 60 and len(frame) == bragi.FRAME_SIZE


def test_source_of_a_target():
    assert bragi.source_of(bragi.TARGET_SELF) == 0x00
    assert bragi.source_of(bragi.TARGET_HEADSET) == 0x01


def test_parse_reply():
    reply = bragi.parse_reply([0x01, 0x01, 0x02, 0x00, 0xF8, 0x02, 0x00, 0x00] + [0] * 56)
    assert reply == bragi.Reply(source=0x01, command=0x02, status=0x00, value=760)
    assert bragi.parse_reply([]) is None
    assert bragi.parse_reply([0x02] + [0] * 63) is None  # not an input report


def test_answers_only_a_get_on_the_target():
    get = bragi.Reply(0x01, bragi.GET, 0, 5)
    assert bragi.answers(get, bragi.TARGET_HEADSET)
    assert not bragi.answers(get, bragi.TARGET_SELF)
    assert not bragi.answers(bragi.Reply(0x01, 0x06, 0, 0), bragi.TARGET_HEADSET)  # iCUE's lighting
    assert not bragi.answers(None, bragi.TARGET_HEADSET)


def test_reply_value_and_statuses():
    assert bragi.reply_value(bragi.Reply(1, 2, bragi.STATUS_OK, 760), 0x09, 0x0F) == 760
    with pytest.raises(BadReply, match="not supported"):
        bragi.reply_value(bragi.Reply(0, 2, bragi.STATUS_NO_PROPERTY, 0), 0x08, 0x0F)
    with pytest.raises(BadReply, match="status 0x09"):
        bragi.reply_value(bragi.Reply(1, 2, 0x09, 0), 0x09, 0x0F)


def test_valid_values():
    assert bragi.valid_value(bragi.PROP_BATTERY_LEVEL, 1000)
    assert not bragi.valid_value(bragi.PROP_BATTERY_LEVEL, 1001)
    assert bragi.valid_value(bragi.PROP_CHARGE_STATE, bragi.FULL)
    assert not bragi.valid_value(bragi.PROP_CHARGE_STATE, 760)


def ok(value):
    return bragi.Reply(0x01, bragi.GET, bragi.STATUS_OK, value)


def error(status=bragi.STATUS_NO_PROPERTY):
    return bragi.Reply(0x01, bragi.GET, status, 0)


def agree(*replies, prop=bragi.PROP_BATTERY_LEVEL):
    it = iter(replies)
    return bragi.agree(lambda: next(it), 0x09, prop)


def test_agree_needs_two_valid_reads_in_a_row():
    assert agree(ok(760), ok(5000), ok(760), ok(760)) == 760
    assert agree(ok(3), ok(2), ok(2), prop=bragi.PROP_CHARGE_STATE) == 2


def test_agree_gives_up():
    with pytest.raises(BadReply, match="no two reads agreed"):
        agree(ok(100), ok(200), ok(300), ok(400))


def test_a_stray_error_reply_is_read_again():
    """An error answer to someone else's GET (iCUE's) is not ours: read again."""
    assert agree(error(), ok(760), ok(760)) == 760
    assert agree(ok(760), error(0x09), ok(760), ok(760)) == 760


def test_an_error_that_repeats_is_ours():
    with pytest.raises(BadReply, match="not supported on target 0x09"):
        agree(error(), error())
    with pytest.raises(BadReply, match="status 0x09"):
        agree(ok(760), error(0x09), error(0x09))
    with pytest.raises(BadReply, match="no two reads agreed"):
        agree(error(), error(0x09), error(), error(0x09))  # different errors: no conclusion


def test_agree_lets_silence_through():
    def silent():
        raise TimeoutError

    with pytest.raises(TimeoutError):
        bragi.agree(silent, 0x09, bragi.PROP_BATTERY_LEVEL)
