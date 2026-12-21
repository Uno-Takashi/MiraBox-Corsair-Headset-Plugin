"""The device table, device ids, names and resolving a saved id."""

from corsair_headset.domain import devices as dv
from corsair_headset.domain.devices import DeviceInfo, FoundDevice, build_devices, resolve
from tests.factories import CABLE_PRODUCT, RECEIVER_PRODUCT, make_device


def test_the_table():
    assert dv.DEVICES[0x0A6B].targets == (0x09,) and dv.DEVICES[0x0A6B].connection == "receiver"
    assert dv.DEVICES[0x0A69].targets == (0x08, 0x09) and dv.DEVICES[0x0A69].connection == "cable"
    assert dv.HEADSET_PIDS == (0x0A6B, 0x0A69) and dv.MODELS == ("HS80",)


def test_model_name():
    assert dv.model_name(RECEIVER_PRODUCT, 0x0A6B) == "HS80"
    assert dv.model_name("", 0x0A6B) == "HS80"
    assert dv.model_name(None, 0x1234) == "Headset"
    assert dv.model_name("Corsair VIRTUOSO-RGB-WIRELESS-XT x", 0x1234) == "VIRTUOSO-R"


def test_device_info():
    d = make_device()
    assert (d.model, d.connection, d.name, d.targets, d.kind.pid) == (
        "HS80",
        "receiver",
        "HS80 (receiver)",
        (9,),
        0x0A6B,
    )
    cable = make_device(0x0A69, product=CABLE_PRODUCT)
    assert cable.name == "HS80 (cable)" and cable.targets == (0x08, 0x09)
    other = DeviceInfo("x", b"p", 0x1234)
    assert (other.kind, other.connection, other.targets, other.name) == (None, "unknown", (), "Headset (unknown)")


def test_usable_serial():
    assert dv.usable_serial("ABC-123") == "ABC123"
    assert dv.usable_serial("000000") == "" and dv.usable_serial(None) == ""


def test_ids():
    assert dv.make_device_id(0x0A6B, b"x", "SER1") == "0a6b-sSER1"
    pid, suffix = dv.parse_device_id(dv.make_device_id(0x0A6B, b"x"))
    assert pid == 0x0A6B and suffix.startswith("p")
    assert dv.parse_device_id("nonsense") is None


def test_build_devices_orders_and_trusts_only_unique_serials():
    found = [
        FoundDevice(b"c", 0x0A69, CABLE_PRODUCT, "C1"),
        FoundDevice(b"b", 0x0A6B, RECEIVER_PRODUCT, "SAME"),
        FoundDevice(b"a", 0x0A6B, RECEIVER_PRODUCT, "SAME"),
        FoundDevice(b"z", 0x1234, "?", ""),
    ]
    built = build_devices(found)
    assert [d.pid for d in built] == [0x0A6B, 0x0A6B, 0x0A69, 0x1234]  # receivers first
    assert all(d.id.split("-")[1].startswith("p") for d in built[:2])  # a shared serial is not trusted
    assert built[2].id == "0a69-sC1"


def test_resolve():
    a, b = make_device(address=b"a"), make_device(0x0A69, address=b"b", product=CABLE_PRODUCT)
    assert resolve([a, b], "") is a and resolve([], "") is None
    assert resolve([a, b], b.id) is b
    assert resolve([a, b], "0a6b-pffffffffff") is a  # the receiver moved to another USB port
    assert resolve([a, make_device(address=b"c")], "0a6b-pffffffffff") is None  # two such receivers: no guess
    assert resolve([a], "garbage") is None


def test_numbered_names():
    a, b, c = make_device(address=b"a"), make_device(address=b"b"), make_device(0x0A69, address=b"c")
    assert dv.numbered_names([a, b, c]) == ["HS80 (receiver) #1", "HS80 (receiver) #2", "HS80 (cable)"]
