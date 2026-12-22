"""Windows Core Audio through comtypes, with static interface definitions (Windows only).

The interfaces are declared here by hand (IMMDeviceEnumerator, IMMDeviceCollection, IMMDevice, IPropertyStore,
IAudioEndpointVolume, in their vtable order), so nothing is generated from a type library at run time and the
frozen binaries need nothing but comtypes itself. `adapters/audio/windows.py` holds the logic on top of these
calls and is tested with fake COM objects; this module is exercised on Windows by
tests/adapters/audio/test_windows_live.py (reads only) and by the smoke tests of the frozen binaries.

Import this module only from the audio worker thread: importing comtypes initialises COM for the importing
thread (multithreaded apartment here, see `sys.coinit_flags`).
"""

from __future__ import annotations

import ctypes
import sys
from ctypes import POINTER, c_float, c_uint, c_ushort, c_void_p, c_wchar_p
from ctypes.wintypes import BOOL, DWORD, WORD

COINIT_MULTITHREADED = 0x0
sys.coinit_flags = COINIT_MULTITHREADED  # read by comtypes when it initialises COM on import

import comtypes  # noqa: E402
from comtypes import CLSCTX_ALL, COMMETHOD, GUID, HRESULT, IUnknown  # noqa: E402

E_RENDER = 0  # EDataFlow eRender
E_MULTIMEDIA = 1  # ERole eMultimedia (the default device of the volume flyout)
DEVICE_STATE_ACTIVE = 0x1
STGM_READ = 0x0
VT_LPWSTR = 31


class PROPERTYKEY(ctypes.Structure):
    _fields_ = [("fmtid", GUID), ("pid", DWORD)]


class PROPVARIANT(ctypes.Structure):
    """Only the fields read here: the type and the first pointer of the 16-byte union (x64)."""

    _fields_ = [
        ("vt", c_ushort),
        ("reserved1", WORD),
        ("reserved2", WORD),
        ("reserved3", WORD),
        ("pointer", c_void_p),
        ("pointer2", c_void_p),
    ]


class IPropertyStore(IUnknown):
    _iid_ = GUID("{886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99}")
    _methods_ = [
        COMMETHOD([], HRESULT, "GetCount", (["out"], POINTER(DWORD), "cProps")),
        COMMETHOD([], HRESULT, "GetAt", (["in"], DWORD, "iProp"), (["out"], POINTER(PROPERTYKEY), "pkey")),
        COMMETHOD([], HRESULT, "GetValue", (["in"], POINTER(PROPERTYKEY), "key"), (["in"], POINTER(PROPVARIANT), "pv")),
    ]


class IAudioEndpointVolume(IUnknown):
    _iid_ = GUID("{5CDF2C82-841E-4546-9722-0CF74078229A}")
    _methods_ = [
        COMMETHOD([], HRESULT, "RegisterControlChangeNotify", (["in"], c_void_p, "pNotify")),
        COMMETHOD([], HRESULT, "UnregisterControlChangeNotify", (["in"], c_void_p, "pNotify")),
        COMMETHOD([], HRESULT, "GetChannelCount", (["out"], POINTER(c_uint), "pnChannelCount")),
        COMMETHOD([], HRESULT, "SetMasterVolumeLevel", (["in"], c_float, "fLevelDB"), (["in"], POINTER(GUID), "ctx")),
        COMMETHOD(
            [], HRESULT, "SetMasterVolumeLevelScalar", (["in"], c_float, "fLevel"), (["in"], POINTER(GUID), "ctx")
        ),
        COMMETHOD([], HRESULT, "GetMasterVolumeLevel", (["out"], POINTER(c_float), "pfLevelDB")),
        COMMETHOD([], HRESULT, "GetMasterVolumeLevelScalar", (["out"], POINTER(c_float), "pfLevel")),
        COMMETHOD(
            [],
            HRESULT,
            "SetChannelVolumeLevel",
            (["in"], c_uint, "nChannel"),
            (["in"], c_float, "fLevelDB"),
            (["in"], POINTER(GUID), "ctx"),
        ),
        COMMETHOD(
            [],
            HRESULT,
            "SetChannelVolumeLevelScalar",
            (["in"], c_uint, "nChannel"),
            (["in"], c_float, "fLevel"),
            (["in"], POINTER(GUID), "ctx"),
        ),
        COMMETHOD(
            [], HRESULT, "GetChannelVolumeLevel", (["in"], c_uint, "nChannel"), (["out"], POINTER(c_float), "pf")
        ),
        COMMETHOD(
            [], HRESULT, "GetChannelVolumeLevelScalar", (["in"], c_uint, "nChannel"), (["out"], POINTER(c_float), "pf")
        ),
        COMMETHOD([], HRESULT, "SetMute", (["in"], BOOL, "bMute"), (["in"], POINTER(GUID), "ctx")),
        COMMETHOD([], HRESULT, "GetMute", (["out"], POINTER(BOOL), "pbMute")),
    ]


class IMMDevice(IUnknown):
    _iid_ = GUID("{D666063F-1587-4E43-81F1-B948E807363F}")
    _methods_ = [
        COMMETHOD(
            [],
            HRESULT,
            "Activate",
            (["in"], POINTER(GUID), "iid"),
            (["in"], DWORD, "dwClsCtx"),
            (["in"], c_void_p, "pActivationParams"),
            (["out"], POINTER(POINTER(IUnknown)), "ppInterface"),
        ),
        COMMETHOD(
            [],
            HRESULT,
            "OpenPropertyStore",
            (["in"], DWORD, "stgmAccess"),
            (["out"], POINTER(POINTER(IPropertyStore)), "ppProperties"),
        ),
        COMMETHOD([], HRESULT, "GetId", (["in"], POINTER(c_void_p), "ppstrId")),
        COMMETHOD([], HRESULT, "GetState", (["out"], POINTER(DWORD), "pdwState")),
    ]


class IMMDeviceCollection(IUnknown):
    _iid_ = GUID("{0BD7A1BE-7A1A-44DB-8397-CC5392387B5E}")
    _methods_ = [
        COMMETHOD([], HRESULT, "GetCount", (["out"], POINTER(c_uint), "pcDevices")),
        COMMETHOD([], HRESULT, "Item", (["in"], c_uint, "nDevice"), (["out"], POINTER(POINTER(IMMDevice)), "ppDevice")),
    ]


class IMMDeviceEnumerator(IUnknown):
    _iid_ = GUID("{A95664D2-9614-4F35-A746-DE8DB63617E6}")
    _methods_ = [
        COMMETHOD(
            [],
            HRESULT,
            "EnumAudioEndpoints",
            (["in"], c_uint, "dataFlow"),
            (["in"], DWORD, "dwStateMask"),
            (["out"], POINTER(POINTER(IMMDeviceCollection)), "ppDevices"),
        ),
        COMMETHOD(
            [],
            HRESULT,
            "GetDefaultAudioEndpoint",
            (["in"], c_uint, "dataFlow"),
            (["in"], c_uint, "role"),
            (["out"], POINTER(POINTER(IMMDevice)), "ppEndpoint"),
        ),
        COMMETHOD(
            [], HRESULT, "GetDevice", (["in"], c_wchar_p, "pwstrId"), (["out"], POINTER(POINTER(IMMDevice)), "ppDevice")
        ),
    ]


CLSID_MMDeviceEnumerator = GUID("{BCDE0395-E52F-467C-8E3D-C4579291692E}")

# The endpoint's name as the Sound settings show it: "Headset Earphone (CORSAIR HS80 RGB Wireless Gaming Headset)".
PKEY_DEVICE_FRIENDLY_NAME = PROPERTYKEY(GUID("{A45C254E-DF1C-4EFD-8020-67D146A850E0}"), 14)
# The audio device's instance path, "{1}.USB\VID_1B1C&PID_0A6B&MI_00\6&...": not in the SDK headers, but set on every
# endpoint of Windows 10 and 11 (checked); without it, the output is found by its name.
PKEY_DEVICE_PATH = PROPERTYKEY(GUID("{B3F8FA53-0004-438E-9003-51A46E139BFC}"), 2)

_ole32 = ctypes.oledll.ole32
_ole32.PropVariantClear.argtypes = [POINTER(PROPVARIANT)]
_ole32_nohresult = ctypes.windll.ole32
_ole32_nohresult.CoTaskMemFree.argtypes = [c_void_p]
_ole32_nohresult.CoTaskMemFree.restype = None


def initialize_thread() -> None:
    """COM for the calling thread (the audio worker), multithreaded apartment."""
    comtypes.CoInitializeEx(COINIT_MULTITHREADED)


def create_enumerator():
    return comtypes.CoCreateInstance(CLSID_MMDeviceEnumerator, IMMDeviceEnumerator, CLSCTX_ALL)


def device_id(device) -> str:
    """IMMDevice::GetId (the string is freed here)."""
    p = c_void_p()
    device.GetId(ctypes.byref(p))
    try:
        return ctypes.wstring_at(p.value)
    finally:
        _ole32_nohresult.CoTaskMemFree(p)


def read_string(store, key: PROPERTYKEY) -> str | None:
    """A string property of a property store, or None when it is not set or not a string."""
    value = PROPVARIANT()
    store.GetValue(ctypes.byref(key), ctypes.byref(value))
    try:
        return ctypes.wstring_at(value.pointer) if value.vt == VT_LPWSTR and value.pointer else None
    finally:
        _ole32.PropVariantClear(ctypes.byref(value))


def activate_volume(device):
    """The endpoint's IAudioEndpointVolume."""
    return device.Activate(IAudioEndpointVolume._iid_, CLSCTX_ALL, None).QueryInterface(IAudioEndpointVolume)
