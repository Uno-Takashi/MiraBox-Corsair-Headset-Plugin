"""Small builders for domain objects, shared by the tests of every layer."""

from __future__ import annotations

from corsair_headset.domain.audio import Endpoint
from corsair_headset.domain.devices import DeviceInfo, make_device_id

RECEIVER_PRODUCT = "CORSAIR HS80 RGB Wireless Gaming Receiver"
CABLE_PRODUCT = "CORSAIR HS80 RGB Wireless Gaming Headset"


def make_device(
    pid: int = 0x0A6B, address: bytes = b"path-1", product: str = RECEIVER_PRODUCT, **changes
) -> DeviceInfo:
    return DeviceInfo(id=make_device_id(pid, address), address=address, pid=pid, product=product, **changes)


def headset_endpoint(n: int = 1, pid: int = 0x0A6B, default: bool = False) -> Endpoint:
    return Endpoint(
        f"{{0.0.0.00000000}}.{{hs-{n}}}",
        "Headset Earphone (CORSAIR HS80 RGB Wireless Gaming Headset)",
        rf"{{1}}.USB\VID_1B1C&PID_{pid:04X}&MI_00\6&28E18D9&{n}&0000",
        default,
    )


SPEAKERS = Endpoint(
    "{0.0.0.00000000}.{speakers}", "Speakers (Realtek(R) Audio)", r"{1}.HDAUDIO\FUNC_01&VEN_10EC&DEV_0897\4&3"
)
