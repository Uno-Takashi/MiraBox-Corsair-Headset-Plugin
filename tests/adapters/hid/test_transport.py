"""The wire (adapters/hid/transport.py) on the simulated receiver and on raw fake handles."""

import pytest

from corsair_headset.adapters.hid.transport import DRAIN_LIMIT, Silent, Transport
from corsair_headset.adapters.simulator import SimulatedCable, SimulatedHeadset, SimulatedReceiver
from corsair_headset.adapters.simulator.devices import reply
from corsair_headset.domain.bragi import CHARGING, FULL, PROP_BATTERY_LEVEL, PROP_MODE, get_request
from corsair_headset.domain.errors import BadReply, NotSupported


class Handle:
    """A raw handle over a simulated device (no bus)."""

    def __init__(self, device):
        self.device = device

    def write(self, data):
        return self.device.write(data)

    def read(self, size, timeout_ms):
        return self.device.read(size, timeout_ms)


def transport(device, timeout=0.05):
    return Transport(Handle(device), timeout=timeout, read_timeout_ms=1)


def test_battery_through_the_receiver():
    rx = SimulatedReceiver(SimulatedHeadset(760, 2))
    b = transport(rx).battery((0x09,))
    assert (b.connected, b.percent, b.charge_state) == (True, 76, 2)
    assert {(f[1], f[2], f[3]) for f in rx.sent} == {(0x09, 0x02, 0x0F), (0x09, 0x02, 0x10)}, "only the two GETs"
    assert len(rx.sent) == 4  # two reads that agree, for each value


def test_a_headset_that_is_off_does_not_answer():
    rx = SimulatedReceiver(SimulatedHeadset(on=False))
    b = transport(rx).battery((0x09,))
    assert not b.connected and b.percent is None
    assert len(rx.sent) == 1  # one GET, one timeout: cheap
    assert not transport(SimulatedReceiver(None)).battery((0x09,)).connected  # nothing paired


def test_the_cable_answers_for_itself_and_the_receiver_refuses_on_its_own_target():
    cable = SimulatedCable(SimulatedHeadset(420, CHARGING))
    b = transport(cable).battery((0x08, 0x09))
    assert b.percent == 42 and b.charging and cable.sent[0][1] == 0x08
    rx = SimulatedReceiver(SimulatedHeadset(1000, FULL))  # 0x08 is the receiver itself: "no such property"
    b = transport(rx).battery((0x08, 0x09))
    assert b.full and rx.sent[0][1] == 0x08 and rx.sent[-1][1] == 0x09


def test_an_error_status_on_the_last_target_is_raised():
    headset = SimulatedHeadset()
    headset.statuses[0x0F] = 0x09
    with pytest.raises(BadReply, match="status 0x09"):
        transport(SimulatedReceiver(headset)).battery((0x09,))


def test_the_charge_state_is_optional():
    headset = SimulatedHeadset(760)
    headset.statuses[0x10] = 0x05
    b = transport(SimulatedReceiver(headset)).battery((0x09,))
    assert b.percent == 76 and b.charge_state is None


def test_replies_meant_for_someone_else_are_skipped():
    rx = SimulatedReceiver(SimulatedHeadset(760), chatter=5)
    rx.foreign = [reply(0x01, 0x00, 2)]  # iCUE's own GET was answered; the reply reaches us too
    assert transport(rx).agreed(0x09, PROP_BATTERY_LEVEL) == 760


def test_a_stray_error_reply_does_not_end_the_read():
    rx = SimulatedReceiver(SimulatedHeadset(760, 2))
    rx.foreign = [reply(0x01, 0x05)]  # iCUE asked for something the headset does not have; we see the answer
    b = transport(rx).battery((0x09,))
    assert b.percent == 76 and b.charge_state == 2


def test_a_stray_error_reply_on_the_cable_does_not_turn_it_off():
    cable = SimulatedCable(SimulatedHeadset(420, CHARGING))
    cable.foreign = [reply(0x00, 0x05)]  # an error answer to someone else's GET on the headset itself
    b = transport(cable).battery((0x08, 0x09))
    assert b.connected and b.percent == 42 and b.charging


def test_late_replies_are_drained_before_a_request():
    rx = SimulatedReceiver(SimulatedHeadset(760), chatter=0)
    rx.queue = [reply(0x01, 0x00, 999)] * 3  # stale answers of an earlier request
    t = transport(rx)
    assert t.get(0x09, PROP_BATTERY_LEVEL).value == 760 and rx.queue == []


def test_drain_stops_after_a_limit():
    class Endless:
        reads = 0

        def read(self, size, timeout_ms):
            self.reads += 1
            return [0x01] * 8

    dev = Endless()
    Transport(dev).drain()
    assert dev.reads == DRAIN_LIMIT


def test_silence():
    with pytest.raises(Silent):
        transport(SimulatedReceiver(SimulatedHeadset(on=False))).get(0x09, PROP_BATTERY_LEVEL)
    with pytest.raises(Silent):  # nothing behind a headset on its cable
        transport(SimulatedCable(SimulatedHeadset())).get(0x09, PROP_BATTERY_LEVEL)


def test_the_gate_refuses_anything_else():
    rx = SimulatedReceiver(SimulatedHeadset())
    with pytest.raises(NotSupported, match="never read"):
        transport(rx).write(get_request(0x09, PROP_MODE))
    frame = get_request(0x09, PROP_BATTERY_LEVEL)
    frame[2] = 0x01  # SET
    with pytest.raises(NotSupported, match="only GET"):
        transport(rx).write(frame)
    assert rx.sent == []  # nothing reached the device


def test_a_failed_write():
    class Refusing:
        def write(self, data):
            return -1

        def read(self, size, timeout_ms):
            return []

    with pytest.raises(OSError, match="write failed"):
        Transport(Refusing()).get(0x09, PROP_BATTERY_LEVEL)


def test_reads_that_never_agree():
    headset = SimulatedHeadset()
    rx = SimulatedReceiver(headset)
    levels = iter([100, 200, 300, 400])
    original = rx.write

    def write(data):
        headset.level = next(levels, 500)
        return original(data)

    rx.write = write
    with pytest.raises(BadReply, match="no two reads agreed"):
        transport(rx).battery((0x09,))


def test_the_read_timeout_is_never_zero():
    assert Transport(None, read_timeout_ms=0).read_timeout_ms == 1
    assert Transport(None, read_timeout_ms=50.0).read_timeout_ms == 50
