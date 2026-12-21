"""The HID gateway (adapters/hid/gateway.py) on the simulated bus and a fake hidapi module."""

import sys
import types

import pytest

from corsair_headset.adapters.hid.gateway import HidapiBackend, HidGateway
from corsair_headset.adapters.simulator import SimulatedBus, SimulatedCable, SimulatedHeadset, SimulatedReceiver
from corsair_headset.domain.errors import NoReceiver
from tests.factories import RECEIVER_PRODUCT


def test_discover_lists_the_vendor_collection_of_known_devices_only():
    rx, cable = SimulatedReceiver(SimulatedHeadset(), serial="R1"), SimulatedCable(SimulatedHeadset(), serial="C1")
    bus = SimulatedBus(cable, rx)
    devices = HidGateway(bus).discover()
    assert [(d.id, d.name) for d in devices] == [("0a6b-sR1", "HS80 (receiver)"), ("0a69-sC1", "HS80 (cable)")]
    assert [d.address for d in devices] == [rx.path, cable.path]
    assert bus.sent == [] and rx.opened == 0  # discovery sends nothing and opens nothing


def test_discover_skips_duplicates_unknown_devices_and_entries_without_a_path():
    rx = SimulatedReceiver(SimulatedHeadset())
    entries = rx.entries()
    commands = next(e for e in entries if e["usage"] == 1 and e["usage_page"] == 0xFF42)
    keyboard = {**commands, "product_id": 0x1B2D, "path": b"keyboard"}
    no_path = {**commands, "path": None}

    class Backend:
        def enumerate(self):
            return [*entries, commands, keyboard, no_path]

    assert [d.address for d in HidGateway(Backend()).discover()] == [rx.path]


def test_discover_on_linux_with_libusb_uses_the_interface_number():
    class Backend:
        def enumerate(self):
            base = {"vendor_id": 0x1B1C, "product_id": 0x0A6B, "usage_page": 0, "usage": 0, "product_string": ""}
            return [{**base, "path": b"if0", "interface_number": 0}, {**base, "path": b"if3", "interface_number": 3}]

    [device] = HidGateway(Backend()).discover()
    assert device.address == b"if3" and device.model == "HS80"


def test_read_battery_opens_and_closes():
    bus = SimulatedBus.single(level=330)
    gateway = HidGateway(bus)
    [device] = gateway.discover()
    assert gateway.read_battery(device).percent == 33
    assert bus.receiver.opened == bus.receiver.closed == 1


def test_a_device_that_cannot_be_opened_or_fails():
    bus = SimulatedBus.single()
    gateway = HidGateway(bus)
    [device] = gateway.discover()
    bus.unplug(bus.receiver)
    with pytest.raises(NoReceiver, match="cannot open HS80"):
        gateway.read_battery(device)

    bus = SimulatedBus.single()
    gateway = HidGateway(bus)
    [device] = gateway.discover()

    def broken(data):
        raise OSError("unplugged")

    bus.receiver.write = broken
    with pytest.raises(NoReceiver, match="transfer failed"):
        gateway.read_battery(device)
    assert bus.receiver.closed == 1


def test_only_a_discovered_vendor_collection_is_opened():
    """DeviceInfo is public: a device built by hand must not make the gateway open any HID path."""
    from corsair_headset.domain.devices import DeviceInfo
    from corsair_headset.domain.errors import NotSupported

    rx = SimulatedReceiver(SimulatedHeadset())
    bus = SimulatedBus(rx)
    gateway = HidGateway(bus)
    events = next(p for c, p in rx.paths.items() if c == (0xFF42, 2))
    for forged in (
        DeviceInfo("x", events, 0x0A6B),
        DeviceInfo("y", rx.path, 0x0A69),
        DeviceInfo("z", b"other", 0x0A6B),
    ):
        with pytest.raises(NotSupported, match="not the vendor collection"):
            gateway.read_battery(forged)
    assert rx.opened == 0 and bus.sent == []


def test_a_device_found_by_another_gateway_is_checked_again():
    bus = SimulatedBus.single(level=500)
    [device] = HidGateway(bus).discover()
    assert HidGateway(bus).read_battery(device).percent == 50


def test_listing_fails():
    class Backend:
        def enumerate(self):
            raise OSError("no access")

    with pytest.raises(NoReceiver, match="cannot list USB devices"):
        HidGateway(Backend()).discover()


def test_the_hidapi_backend(monkeypatch):
    opened = []

    class Device:
        def open_path(self, path):
            opened.append(path)

    infos = [{"product_id": 0x0A6B, "path": b"x", "product_string": RECEIVER_PRODUCT}]
    calls = []

    def enumerate_(vid, pid):
        calls.append((vid, pid))
        return infos

    monkeypatch.setitem(sys.modules, "hid", types.SimpleNamespace(enumerate=enumerate_, device=Device))
    backend = HidapiBackend()
    assert backend.enumerate() == infos and calls == [(0x1B1C, 0)]
    assert isinstance(backend.open(b"x"), Device) and opened == [b"x"]
    assert HidGateway(backend).timing == {"timeout": 1.0, "read_timeout_ms": 50}


def test_the_hidapi_backend_without_the_library(monkeypatch):
    monkeypatch.setitem(sys.modules, "hid", None)
    with pytest.raises(NoReceiver, match="hid library missing"):
        HidapiBackend().enumerate()
