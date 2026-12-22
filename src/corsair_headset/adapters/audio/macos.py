"""The `AudioGateway` port on macOS: CoreAudio's output devices, their volume scalar and mute, through ctypes.

Not yet tested on a Mac: the calls follow Apple's CoreAudio headers (AudioHardware.h, AudioHardwareBase.h) and
are unit-tested with a fake CoreAudio library (tests/adapters/audio/test_macos.py).

- Outputs: the devices of the system object (``dev#``) that have output streams (``stm#`` on the output scope),
  named by ``lnam``, identified by their UID (``uid ``, stable across restarts); the model UID (``muid``, which
  carries the USB vendor and product ids, e.g. ``...:1B1C:0A6B``) is the hardware id the headset is found by.
  The default output is ``dOut``.
- Volume: the scalar (``volm``, 0.0..1.0) of the main element on the output scope; a device without one (many
  USB headsets) has it per channel: channels 1 and 2 are read (the mean) and set (both). Mute (``mute``) the same.
"""

from __future__ import annotations

import ctypes
import threading
from ctypes import byref, c_float, c_uint32, c_void_p
from typing import Any

from ...domain.audio import Endpoint, Volume, level_of, scalar_of
from ...domain.errors import AudioUnavailable, NoOutput, NotSupported

CORE_AUDIO = "/System/Library/Frameworks/CoreAudio.framework/CoreAudio"
CORE_FOUNDATION = "/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation"


def fourcc(code: str) -> int:
    return int.from_bytes(code.encode("ascii"), "big")


SYSTEM_OBJECT = 1  # kAudioObjectSystemObject
DEVICES = fourcc("dev#")  # kAudioHardwarePropertyDevices
DEFAULT_OUTPUT = fourcc("dOut")  # kAudioHardwarePropertyDefaultOutputDevice
NAME = fourcc("lnam")  # kAudioObjectPropertyName
UID = fourcc("uid ")  # kAudioDevicePropertyDeviceUID
MODEL_UID = fourcc("muid")  # kAudioDevicePropertyModelUID
STREAMS = fourcc("stm#")  # kAudioDevicePropertyStreams
VOLUME = fourcc("volm")  # kAudioDevicePropertyVolumeScalar
MUTE = fourcc("mute")  # kAudioDevicePropertyMute
SCOPE_GLOBAL = fourcc("glob")
SCOPE_OUTPUT = fourcc("outp")
ELEMENT_MAIN = 0
CHANNELS = (1, 2)
UTF8 = 0x08000100  # kCFStringEncodingUTF8


class PropertyAddress(ctypes.Structure):
    """AudioObjectPropertyAddress."""

    _fields_ = [("mSelector", c_uint32), ("mScope", c_uint32), ("mElement", c_uint32)]


def load_libraries(loader: Any = ctypes.CDLL) -> tuple[Any, Any]:
    """CoreAudio and CoreFoundation with the signatures of the calls used here."""
    try:
        ca, cf = loader(CORE_AUDIO), loader(CORE_FOUNDATION)
    except OSError as e:
        raise AudioUnavailable(f"CoreAudio is not available: {e}") from e
    address = ctypes.POINTER(PropertyAddress)
    status = ctypes.c_int32  # OSStatus
    ca.AudioObjectHasProperty.argtypes = [c_uint32, address]
    ca.AudioObjectHasProperty.restype = ctypes.c_ubyte
    ca.AudioObjectIsPropertySettable.argtypes = [c_uint32, address, ctypes.POINTER(ctypes.c_ubyte)]
    ca.AudioObjectIsPropertySettable.restype = status
    ca.AudioObjectGetPropertyDataSize.argtypes = [c_uint32, address, c_uint32, c_void_p, ctypes.POINTER(c_uint32)]
    ca.AudioObjectGetPropertyDataSize.restype = status
    ca.AudioObjectGetPropertyData.argtypes = [c_uint32, address, c_uint32, c_void_p, ctypes.POINTER(c_uint32), c_void_p]
    ca.AudioObjectGetPropertyData.restype = status
    ca.AudioObjectSetPropertyData.argtypes = [c_uint32, address, c_uint32, c_void_p, c_uint32, c_void_p]
    ca.AudioObjectSetPropertyData.restype = status
    cf.CFStringGetLength.argtypes = [c_void_p]
    cf.CFStringGetLength.restype = ctypes.c_long
    cf.CFStringGetMaximumSizeForEncoding.argtypes = [ctypes.c_long, c_uint32]
    cf.CFStringGetMaximumSizeForEncoding.restype = ctypes.c_long
    cf.CFStringGetCString.argtypes = [c_void_p, ctypes.c_char_p, ctypes.c_long, c_uint32]
    cf.CFStringGetCString.restype = ctypes.c_ubyte
    cf.CFRelease.argtypes = [c_void_p]
    cf.CFRelease.restype = None
    return ca, cf


class MacAudio:
    def __init__(self, libraries: tuple[Any, Any] | None = None, loader: Any = ctypes.CDLL):
        self._libraries = libraries
        self._loader = loader
        self._lock = threading.Lock()

    @property
    def ca(self) -> Any:
        return self._libs()[0]

    @property
    def cf(self) -> Any:
        return self._libs()[1]

    def _libs(self) -> tuple[Any, Any]:
        with self._lock:
            if self._libraries is None:
                self._libraries = load_libraries(self._loader)
            return self._libraries

    # --- property access ---
    def _has(self, obj: int, address: PropertyAddress) -> bool:
        return bool(self.ca.AudioObjectHasProperty(obj, byref(address)))

    def _settable(self, obj: int, address: PropertyAddress) -> bool:
        out = ctypes.c_ubyte(0)
        return self.ca.AudioObjectIsPropertySettable(obj, byref(address), byref(out)) == 0 and bool(out.value)

    def _get(self, obj: int, address: PropertyAddress, out: Any) -> None:
        size = c_uint32(ctypes.sizeof(out))
        status = self.ca.AudioObjectGetPropertyData(obj, byref(address), 0, None, byref(size), byref(out))
        if status != 0:
            raise AudioUnavailable(f"CoreAudio refused to read '{address.mSelector:08x}' of device {obj} ({status})")

    def _set(self, obj: int, address: PropertyAddress, value: Any) -> None:
        status = self.ca.AudioObjectSetPropertyData(obj, byref(address), 0, None, ctypes.sizeof(value), byref(value))
        if status != 0:
            raise AudioUnavailable(f"CoreAudio refused to change device {obj} ({status})")

    def _string(self, obj: int, selector: int) -> str:
        address = PropertyAddress(selector, SCOPE_GLOBAL, ELEMENT_MAIN)
        if not self._has(obj, address):
            return ""
        ref = c_void_p()
        self._get(obj, address, ref)
        if not ref.value:
            return ""
        try:
            size = self.cf.CFStringGetMaximumSizeForEncoding(self.cf.CFStringGetLength(ref), UTF8) + 1
            buf = ctypes.create_string_buffer(size)
            if not self.cf.CFStringGetCString(ref, buf, size, UTF8):
                return ""
            return buf.value.decode("utf-8")
        finally:
            self.cf.CFRelease(ref)

    def _device_ids(self) -> list[int]:
        address = PropertyAddress(DEVICES, SCOPE_GLOBAL, ELEMENT_MAIN)
        size = c_uint32(0)
        if self.ca.AudioObjectGetPropertyDataSize(SYSTEM_OBJECT, byref(address), 0, None, byref(size)) != 0:
            raise AudioUnavailable("CoreAudio did not list the devices")
        ids = (c_uint32 * (size.value // ctypes.sizeof(c_uint32)))()
        if len(ids):
            self._get(SYSTEM_OBJECT, address, ids)
        return list(ids)

    def _is_output(self, obj: int) -> bool:
        address = PropertyAddress(STREAMS, SCOPE_OUTPUT, ELEMENT_MAIN)
        size = c_uint32(0)
        return self.ca.AudioObjectGetPropertyDataSize(obj, byref(address), 0, None, byref(size)) == 0 and size.value > 0

    def _default_output(self) -> int:
        """The default output's object id, or 0 when there is none (a machine without outputs)."""
        out = c_uint32(0)
        address = PropertyAddress(DEFAULT_OUTPUT, SCOPE_GLOBAL, ELEMENT_MAIN)
        size = c_uint32(ctypes.sizeof(out))
        status = self.ca.AudioObjectGetPropertyData(SYSTEM_OBJECT, byref(address), 0, None, byref(size), byref(out))
        return out.value if status == 0 else 0

    def _find(self, uid: str) -> int:
        for obj in self._device_ids():
            if self._is_output(obj) and self._string(obj, UID) == uid:
                return obj
        raise NoOutput(f"output {uid} is not there")

    def _elements(self, obj: int, selector: int) -> list[PropertyAddress]:
        """The main element when it has the property, else the channels that have it."""
        main = PropertyAddress(selector, SCOPE_OUTPUT, ELEMENT_MAIN)
        if self._has(obj, main):
            return [main]
        return [a for c in CHANNELS if self._has(obj, a := PropertyAddress(selector, SCOPE_OUTPUT, c))]

    # --- the port ---
    def outputs(self) -> list[Endpoint]:
        default = self._default_output()
        endpoints = []
        for obj in self._device_ids():
            if not self._is_output(obj):
                continue
            uid = self._string(obj, UID)
            model = self._string(obj, MODEL_UID)
            name = self._string(obj, NAME) or uid
            endpoints.append(Endpoint(uid, name, f"{model} {uid}".strip(), obj == default))
        return endpoints

    def read_volume(self, endpoint_id: str) -> Volume:
        obj = self._find(endpoint_id)
        volumes = self._elements(obj, VOLUME)
        if not volumes:
            raise NotSupported(f"output {endpoint_id} has no volume control")
        scalars = []
        for address in volumes:
            value = c_float(0.0)
            self._get(obj, address, value)
            scalars.append(value.value)
        muted = False
        for address in self._elements(obj, MUTE)[:1]:
            flag = c_uint32(0)
            self._get(obj, address, flag)
            muted = bool(flag.value)
        return Volume(level_of(sum(scalars) / len(scalars)), muted)

    def set_level(self, endpoint_id: str, level: int) -> None:
        scalar = scalar_of(level)
        obj = self._find(endpoint_id)
        targets = [a for a in self._elements(obj, VOLUME) if self._settable(obj, a)]
        if not targets:
            raise NotSupported(f"the volume of output {endpoint_id} cannot be changed")
        for address in targets:
            self._set(obj, address, c_float(scalar))

    def set_muted(self, endpoint_id: str, muted: bool) -> None:
        obj = self._find(endpoint_id)
        targets = [a for a in self._elements(obj, MUTE) if self._settable(obj, a)]
        if not targets:
            raise NotSupported(f"output {endpoint_id} cannot be muted")
        for address in targets:
            self._set(obj, address, c_uint32(1 if muted else 0))
