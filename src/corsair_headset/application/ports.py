"""The ports: what the application needs from the outside, as protocols the adapters implement."""

from __future__ import annotations

from collections.abc import Callable
from typing import Protocol

from ..domain.audio import Endpoint, Volume
from ..domain.battery import Battery
from ..domain.devices import DeviceInfo


class HeadsetGateway(Protocol):
    """Finding receivers and headsets and reading their battery (nothing else is ever sent to them)."""

    def discover(self) -> list[DeviceInfo]:
        """Every receiver and cabled headset plugged in, with stable ids, in a stable order."""

    def read_battery(self, device: DeviceInfo) -> Battery:
        """The battery level and charge state; `connected=False` when the headset does not answer."""


class AudioGateway(Protocol):
    """The system's audio outputs and their volume (the system's own setting; nothing is sent to the headset)."""

    def outputs(self) -> list[Endpoint]:
        """The active output devices, the default one marked."""

    def read_volume(self, endpoint_id: str) -> Volume: ...

    def set_level(self, endpoint_id: str, level: int) -> None:
        """Set the output volume to `level` percent (0..100)."""

    def set_muted(self, endpoint_id: str, muted: bool) -> None: ...


class Scheduler(Protocol):
    """Repeating callbacks (the plugin's timer)."""

    def set_interval(self, key: str, delay_ms: float, callback: Callable[[], None]) -> None: ...

    def clear_interval(self, key: str) -> None: ...


class Log(Protocol):
    def info(self, message: str) -> None: ...

    def warning(self, message: str) -> None: ...

    def error(self, message: str) -> None: ...


class NullLog:
    """A Log that drops everything."""

    def info(self, message: str) -> None:
        pass

    def warning(self, message: str) -> None:
        pass

    def error(self, message: str) -> None:
        pass


TaskRunner = Callable[[Callable[[], None]], None]  # runs a job off the caller's thread (or right away, in tests)
