"""The `AudioGateway` port where this library has no volume control (Linux): every call raises NotSupported."""

from __future__ import annotations

from ...domain.audio import Endpoint, Volume
from ...domain.errors import NotSupported


class UnsupportedAudio:
    def __init__(self, platform: str):
        self.platform = platform

    def _refuse(self) -> NotSupported:
        return NotSupported(f"the volume is not available on {self.platform} (only the battery is)")

    def outputs(self) -> list[Endpoint]:
        raise self._refuse()

    def read_volume(self, endpoint_id: str) -> Volume:
        raise self._refuse()

    def set_level(self, endpoint_id: str, level: int) -> None:
        raise self._refuse()

    def set_muted(self, endpoint_id: str, muted: bool) -> None:
        raise self._refuse()
