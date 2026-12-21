"""A simulated audio system: output devices with a volume and a mute, behind the application's `AudioGateway` port.

Used by the tests, the end-to-end test of the plugin and the command line's `--simulator`, so that nothing changes
the real volume there.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from ...domain.audio import Endpoint, Volume, check_level
from ...domain.errors import NoOutput, NotSupported


@dataclass
class SimulatedOutput:
    id: str
    name: str
    hardware_id: str = ""
    level: int = 50
    muted: bool = False
    changes: list[tuple[str, object]] = field(default_factory=list)  # ("level", 30), ("muted", True), in order


class SimulatedAudio:
    """Output devices with a volume and a mute; `default` is the id of the default output."""

    def __init__(self, *outputs: SimulatedOutput, default: str = ""):
        self.devices = list(outputs)
        self.default = default or (outputs[0].id if outputs else "")
        self.fail: Exception | None = None  # raised by every call
        self.unsupported = False  # every call raises NotSupported (as on Linux)
        self.reads = 0

    def _check(self) -> None:
        if self.unsupported:
            raise NotSupported("no volume control on this system")
        if self.fail is not None:
            raise self.fail

    def output(self, endpoint_id: str) -> SimulatedOutput:
        self._check()
        for o in self.devices:
            if o.id == endpoint_id:
                return o
        raise NoOutput(f"output {endpoint_id} is not there")

    def outputs(self) -> list[Endpoint]:
        self._check()
        return [Endpoint(o.id, o.name, o.hardware_id, o.id == self.default) for o in self.devices]

    def read_volume(self, endpoint_id: str) -> Volume:
        o = self.output(endpoint_id)
        self.reads += 1
        return Volume(o.level, o.muted)

    def set_level(self, endpoint_id: str, level: int) -> None:
        o = self.output(endpoint_id)
        o.level = check_level(level)
        o.changes.append(("level", level))

    def set_muted(self, endpoint_id: str, muted: bool) -> None:
        o = self.output(endpoint_id)
        o.muted = bool(muted)
        o.changes.append(("muted", bool(muted)))

    @property
    def changes(self) -> list[tuple[str, str, object]]:
        """Every change, as (output id, what, value)."""
        return [(o.id, what, value) for o in self.devices for what, value in o.changes]
