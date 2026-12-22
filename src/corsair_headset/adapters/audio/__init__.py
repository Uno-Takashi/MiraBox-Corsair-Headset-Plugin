"""The audio adapter: the system's output devices and their volume, implementing the application's `AudioGateway`.

- `windows`: Core Audio (IMMDeviceEnumerator, IAudioEndpointVolume) on a COM worker thread; `windows_api` holds the
  comtypes interface definitions (static, no type-library generation)
- `macos`: CoreAudio through ctypes (not yet tested on a Mac)
- `unsupported`: everywhere else (Linux): the volume is reported as not supported
"""

from __future__ import annotations

import sys
from typing import Any


def system_audio(platform: str | None = None) -> Any:
    """The audio gateway of this system."""
    platform = platform or sys.platform
    if platform == "win32":
        from .windows import WindowsAudio

        return WindowsAudio()
    if platform == "darwin":
        from .macos import MacAudio

        return MacAudio()
    from .unsupported import UnsupportedAudio

    return UnsupportedAudio(platform)
