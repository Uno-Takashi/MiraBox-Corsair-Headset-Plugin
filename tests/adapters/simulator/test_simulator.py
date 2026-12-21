"""The simulator: devices behind hidapi's shape, the simulated audio system and the scenarios."""

import pytest

from corsair_headset.adapters.hid.gateway import HidGateway
from corsair_headset.adapters.simulator import (
    SimulatedAudio,
    SimulatedBus,
    SimulatedOutput,
    multi_audio,
    multi_bus,
    scenario_name,
    shared_audio,
    shared_bus,
    single_audio,
)
from corsair_headset.adapters.simulator.devices import LIGHTING
from corsair_headset.domain.audio import Volume
from corsair_headset.domain.bragi import PROP_MODE, get_request
from corsair_headset.domain.errors import InvalidValue, NoOutput, NotSupported


def test_handles_and_collections():
    bus = SimulatedBus.single()
    rx = bus.receiver
    assert len(bus.enumerate()) == 3 and bus.headset is rx.headset
    events = next(p for c, p in rx.paths.items() if c == (0xFF42, 2))
    h = bus.open(events)
    with pytest.raises(OSError, match="does not take requests"):
        h.write(get_request(0x09, 0x0F))
    h.close()
    h.close()
    with pytest.raises(OSError, match="closed"):
        h.write(get_request(0x09, 0x0F))
    with pytest.raises(OSError, match="closed"):
        h.read(64, 1)
    with pytest.raises(OSError, match="not connected"):
        bus.open(b"nowhere")
    assert rx.closed == 1


def test_the_simulated_device_refuses_what_the_gate_refuses_and_a_zero_timeout():
    bus = SimulatedBus.single()
    h = bus.open(bus.receiver.path)
    with pytest.raises(OSError, match="refused"):
        h.write(get_request(0x09, PROP_MODE))
    with pytest.raises(OSError, match="blocks"):
        h.read(64, 0)


def test_answers_come_after_icue_chatter():
    bus = SimulatedBus.single(level=500)
    h = bus.open(bus.receiver.path)
    h.write(get_request(0x09, 0x0F))
    assert h.read(64, 1) == LIGHTING and h.read(64, 1) == LIGHTING
    assert h.read(64, 1)[:8] == [0x01, 0x01, 0x02, 0x00, 0xF4, 0x01, 0, 0]
    assert h.read(64, 1) == []
    assert bus.sent == [get_request(0x09, 0x0F)]


def test_plug_and_unplug():
    bus = multi_bus()
    extra = SimulatedBus.single().receiver
    bus.plug(extra)
    assert len(HidGateway(bus).discover()) == 4
    bus.unplug(extra)
    assert [d.name for d in HidGateway(bus).discover()] == ["HS80 (receiver)", "HS80 (receiver)", "HS80 (cable)"]


def test_the_simulated_audio():
    a = SimulatedAudio(SimulatedOutput("a", "A", level=10), SimulatedOutput("b", "B"))
    assert [e.is_default for e in a.outputs()] == [True, False]
    a.set_level("b", 30)
    a.set_muted("b", True)
    assert a.read_volume("b") == Volume(30, True) and a.reads == 1
    assert a.changes == [("b", "level", 30), ("b", "muted", True)]
    with pytest.raises(NoOutput):
        a.read_volume("c")
    with pytest.raises(InvalidValue):
        a.set_level("a", 101)
    a.unsupported = True
    with pytest.raises(NotSupported):
        a.outputs()
    a.unsupported, a.fail = False, RuntimeError("x")
    with pytest.raises(RuntimeError):
        a.read_volume("a")
    assert SimulatedAudio().default == ""


def test_scenarios():
    assert [o.is_default for o in single_audio().outputs()] == [False, True]
    assert [o.is_default for o in multi_audio().outputs()] == [True, False, False]
    assert scenario_name("multi") == "multi" and scenario_name("hid-only") == "hid-only" and scenario_name("x") == "1"
    assert shared_bus("1") is shared_bus("anything") and shared_bus("multi") is not shared_bus("1")
    assert shared_audio("1") is shared_audio("hid-only") and shared_audio("multi") is not shared_audio("1")
