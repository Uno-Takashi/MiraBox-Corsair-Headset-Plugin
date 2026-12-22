"""The HID gateway: implements the application's `HeadsetGateway` port over a HID backend.

The backend is hidapi (`HidapiBackend`) or anything with the same `enumerate()` / `open()` shape (the
simulator's `SimulatedBus`). Discovery lists the vendor collection of every device in the device table and
sends nothing; reading the battery opens the device afresh, asks for the two battery values and closes it again,
under the process-wide lock.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, Protocol

from ...domain.battery import Battery
from ...domain.devices import VID, DeviceInfo, FoundDevice, build_devices
from ...domain.errors import NoReceiver, NotSupported
from ...domain.gate import open_verdict
from .transport import Transport, lock

DEFAULT_TIMING: dict[str, float] = {"timeout": 1.0, "read_timeout_ms": 50}


class HidBackend(Protocol):
    """hidapi's shape: `enumerate()` lists HID collections as dicts, `open(path)` returns a `hid.device`-like handle."""

    def enumerate(self) -> list[dict[str, Any]]: ...

    def open(self, path: bytes) -> Any: ...


class HidapiBackend:
    """The real USB devices, through hidapi (`pip install hidapi`)."""

    timing = DEFAULT_TIMING

    def enumerate(self) -> list[dict[str, Any]]:
        try:
            import hid  # imported here so the rest works without it
        except ImportError as e:
            raise NoReceiver(f"hid library missing: {e}") from e
        return hid.enumerate(VID, 0)

    def open(self, path: bytes) -> Any:
        import hid

        dev = hid.device()
        dev.open_path(path)
        return dev


def _wrap[T](job: Callable[[], T], what: str) -> T:
    """Run `job`; an OSError from the HID layer (unplugged, refused) becomes NoReceiver."""
    try:
        return job()
    except OSError as e:
        raise NoReceiver(f"{what}: {e}") from e


class HidGateway:
    """The `HeadsetGateway` port over a HID backend."""

    def __init__(self, backend: HidBackend):
        self.backend = backend
        self.timing = {**DEFAULT_TIMING, **getattr(backend, "timing", {})}
        self._allowed: dict[bytes, int] = {}  # address -> PID of the vendor collections the last discovery found
        self._present: set[bytes] = set()  # every HID path the last discovery listed (any vendor, any collection)

    def discover(self) -> list[DeviceInfo]:
        """The vendor collection of every receiver and cabled headset plugged in (nothing is sent)."""
        with lock:
            entries = _wrap(self.backend.enumerate, "cannot list USB devices")
        found: list[FoundDevice] = []
        seen: set[bytes] = set()
        for e in entries:
            path = e.get("path")
            verdict = open_verdict(
                e.get("vendor_id", VID),
                e.get("product_id", 0),
                e.get("usage_page", 0),
                e.get("usage", 0),
                e.get("interface_number", -1),
            )
            if verdict or not path or path in seen:
                continue
            seen.add(path)
            found.append(
                FoundDevice(path, e["product_id"], e.get("product_string") or "", e.get("serial_number") or "")
            )
        self._allowed = {f.address: f.pid for f in found}
        self._present = {e["path"] for e in entries if e.get("path")}
        return build_devices(found)

    def read_battery(self, device: DeviceInfo) -> Battery:
        """Open the device, ask for the battery level and the charge state, close it.

        Only an address that discovery found (with the open rule of `domain.gate`) is opened: a `DeviceInfo` made
        by hand, or found by another gateway and since unplugged, is checked against a fresh discovery first.
        """
        if self._allowed.get(device.address) != device.pid:
            self.discover()
            if device.address not in self._present:  # unplugged (another discovery may have noticed it first)
                raise NoReceiver(f"{device.name} is no longer connected")
            if self._allowed.get(device.address) != device.pid:
                raise NotSupported(f"{device.name}: not the vendor collection of a device in the device table")
        with lock:
            dev = _wrap(lambda: self.backend.open(device.address), f"cannot open {device.name}")
            try:
                return _wrap(lambda: Transport(dev, **self.timing).battery(device.targets), "transfer failed")
            finally:
                dev.close()
