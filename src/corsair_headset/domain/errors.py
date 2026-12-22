"""The exceptions of the Corsair headset library. Every one is a `HeadsetError`.

A headset that is switched off, asleep or out of range is not an error: its receiver is there, and the battery
reading says `connected=False`.
"""

from __future__ import annotations


class HeadsetError(Exception):
    """Base class of every error this library raises."""


class NoReceiver(HeadsetError):
    """No device: nothing plugged in, it cannot be opened, a transfer failed, or the hid library is missing."""


class DeviceNotFound(NoReceiver):
    """The device asked for (by id) is not connected."""


class BadReply(HeadsetError):
    """An answer with an error status, or reads that never agreed (keep the last reading)."""


class NotSupported(HeadsetError):
    """Not available here: the volume on Linux, an output without a volume control, or a request the gate refuses."""


class InvalidValue(HeadsetError, ValueError):
    """A value outside what is taken (checked before anything is changed)."""


class AudioUnavailable(HeadsetError):
    """The audio output cannot be reached: the system refused, or the audio binding is missing."""


class NoOutput(AudioUnavailable):
    """No output device matches the setting (the headset's output is not there, or the chosen one is gone)."""
