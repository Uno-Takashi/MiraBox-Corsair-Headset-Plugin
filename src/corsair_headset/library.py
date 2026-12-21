"""The library facade: `discover()`, `open_device()` and `outputs()` wired to the real devices (or the simulator).

This is a composition root for library users: it picks the HID backend (hidapi, or the simulated bus when the
CORSAIR_HEADSET_SIMULATOR environment variable names a scenario) and the audio gateway (the system's, or the
simulated one) and hands out application objects.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from typing import Any

from .adapters.audio import system_audio
from .adapters.hid.gateway import HidapiBackend, HidBackend, HidGateway
from .application.headset import Headset
from .application.ports import AudioGateway
from .application.use_cases import find_device
from .domain.audio import Endpoint
from .domain.devices import DeviceInfo

# "1" = one receiver with an HS80, "multi" = several devices, "hid-only" = simulated HID with the real audio
# system (see adapters.simulator.scenarios). Unset, "", "0", "false", "no" or "off" mean the real devices; anything
# else is refused (a typo must not silently reach the real hardware).
SIMULATOR_ENV = "CORSAIR_HEADSET_SIMULATOR"
SCENARIOS = ("1", "multi", "hid-only")
REAL = ("", "0", "false", "no", "off")


class SimulatorSetting(ValueError):
    """CORSAIR_HEADSET_SIMULATOR names no scenario and does not say "off"."""


def _scenario(environ: Mapping[str, str] | None) -> str:
    """The simulator scenario asked for, or "" for the real devices. Raises SimulatorSetting for anything else."""
    value = (os.environ if environ is None else environ).get(SIMULATOR_ENV, "").strip().lower()
    if value in REAL:
        return ""
    if value not in SCENARIOS:
        scenarios, off = ", ".join(SCENARIOS), ", ".join(REAL[1:])
        raise SimulatorSetting(
            f"{SIMULATOR_ENV}={value!r} is neither a simulator scenario ({scenarios}) nor off ({off})"
        )
    return value


def default_backend(environ: Mapping[str, str] | None = None) -> HidBackend:
    """hidapi, or the shared simulated bus when CORSAIR_HEADSET_SIMULATOR names a scenario (SimulatorSetting for
    a value that is neither a scenario nor off)."""
    scenario = _scenario(environ)
    if scenario:
        from .adapters.simulator import shared_bus

        return shared_bus(scenario)
    return HidapiBackend()


def default_audio(environ: Mapping[str, str] | None = None, platform: str | None = None) -> Any:
    """The system's audio outputs, or the shared simulated ones when CORSAIR_HEADSET_SIMULATOR names a scenario
    other than "hid-only" (SimulatorSetting for a value that is neither a scenario nor off)."""
    scenario = _scenario(environ)
    if scenario and scenario != "hid-only":
        from .adapters.simulator import shared_audio

        return shared_audio(scenario)
    return system_audio(platform)


def gateway(backend: HidBackend | None = None) -> HidGateway:
    """The HID gateway over `backend` (default: `default_backend()`)."""
    return HidGateway(backend or default_backend())


def discover(backend: HidBackend | None = None) -> list[DeviceInfo]:
    """Every Corsair receiver and cabled headset of the device table, with stable ids, in a stable order."""
    return gateway(backend).discover()


def open_device(device_id: str = "", backend: HidBackend | None = None, audio: AudioGateway | None = None) -> Headset:
    """The connected device `device_id` refers to ("" = the first one), with the audio system.

    Raises NoReceiver when nothing is plugged in and DeviceNotFound when that device is not.
    """
    g = gateway(backend)
    return Headset(find_device(g, device_id), g, audio or default_audio())


def outputs(audio: AudioGateway | None = None) -> list[Endpoint]:
    """The system's active output devices (NotSupported where there is no volume control: Linux)."""
    return (audio or default_audio()).outputs()
