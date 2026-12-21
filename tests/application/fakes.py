"""In-memory fakes of the application's ports: no HID, no audio system, no simulator."""

from __future__ import annotations

from corsair_headset.domain.audio import Endpoint, Volume
from corsair_headset.domain.battery import Battery
from corsair_headset.domain.devices import DeviceInfo
from corsair_headset.domain.errors import NoOutput, NoReceiver


class FakeGateway:
    """The HeadsetGateway port: devices and what reading each one gives (a Battery or an exception)."""

    def __init__(self, *devices: tuple[DeviceInfo, Battery | Exception]):
        self.devices = list(devices)
        self.fail: Exception | None = None  # raised by discover()
        self.reads: list[str] = []

    def discover(self) -> list[DeviceInfo]:
        if self.fail:
            raise self.fail
        return [d for d, _ in self.devices]

    def read_battery(self, device: DeviceInfo) -> Battery:
        self.reads.append(device.id)
        for d, result in self.devices:
            if d.id == device.id:
                if isinstance(result, Exception):
                    raise result
                return result
        raise NoReceiver("not connected")

    def set(self, device: DeviceInfo, result: Battery | Exception) -> None:
        self.devices = [(d, result if d.id == device.id else r) for d, r in self.devices]


class FakeAudio:
    """The AudioGateway port over a few endpoints with a level and a mute each."""

    def __init__(self, *endpoints: Endpoint, levels: dict[str, Volume] | None = None):
        self.endpoints = list(endpoints)
        self.volumes = dict(levels or {})
        for e in endpoints:
            self.volumes.setdefault(e.id, Volume(50, False))
        self.fail: Exception | None = None  # raised by every call
        self.fail_writes: Exception | None = None
        self.changes: list[tuple[str, str, object]] = []
        self.reads = 0

    def _check(self) -> None:
        if self.fail:
            raise self.fail

    def outputs(self) -> list[Endpoint]:
        self._check()
        return list(self.endpoints)

    def read_volume(self, endpoint_id: str) -> Volume:
        self._check()
        self.reads += 1
        if endpoint_id not in self.volumes:
            raise NoOutput(f"output {endpoint_id} is not there")
        return self.volumes[endpoint_id]

    def set_level(self, endpoint_id: str, level: int) -> None:
        self._check()
        if self.fail_writes:
            raise self.fail_writes
        self.volumes[endpoint_id] = Volume(level, self.volumes[endpoint_id].muted)
        self.changes.append((endpoint_id, "level", level))

    def set_muted(self, endpoint_id: str, muted: bool) -> None:
        self._check()
        if self.fail_writes:
            raise self.fail_writes
        self.volumes[endpoint_id] = Volume(self.volumes[endpoint_id].level, muted)
        self.changes.append((endpoint_id, "muted", muted))


class FakeScheduler:
    def __init__(self):
        self.intervals = {}

    def set_interval(self, key, delay, callback):
        self.intervals[key] = (delay, callback)

    def clear_interval(self, key):
        self.intervals.pop(key, None)


class RecordingLog:
    def __init__(self):
        self.lines: list[tuple[str, str]] = []

    def info(self, message: str) -> None:
        self.lines.append(("info", message))

    def warning(self, message: str) -> None:
        self.lines.append(("warning", message))

    def error(self, message: str) -> None:
        self.lines.append(("error", message))


class Jobs:
    """A task runner that keeps the jobs until `run()` (so the tests decide when background work happens)."""

    def __init__(self):
        self.queue = []

    def __call__(self, job):
        self.queue.append(job)

    def run(self):
        while self.queue:
            self.queue.pop(0)()
