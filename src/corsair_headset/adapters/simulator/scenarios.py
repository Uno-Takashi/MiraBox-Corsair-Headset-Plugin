"""Ready-made simulated desks, and the shared ones that CORSAIR_HEADSET_SIMULATOR selects.

- "1": one HS80 receiver with its headset on (76 %, discharging); the headset's output at 45 % is the default.
- "multi": an HS80 receiver with its headset on, a second receiver whose headset is off, and an HS80 charging on
  its cable; the speakers are the default output.
- "hid-only": the HID devices of "1", the real audio system (used by scripts/exe_smoke.py to check the audio
  binding of a frozen build; it only reads the volume).
"""

from __future__ import annotations

import threading

from ...domain.bragi import CHARGING, DISCHARGING
from .audio import SimulatedAudio, SimulatedOutput
from .devices import SimulatedBus, SimulatedCable, SimulatedHeadset, SimulatedReceiver

SPEAKERS = SimulatedOutput(
    "{0.0.0.00000000}.{sim-speakers}",
    "Speakers (Realtek(R) Audio)",
    r"{1}.HDAUDIO\FUNC_01&VEN_10EC&DEV_0897\4&3118EB73&0&0001",
    level=68,
)


def _headset_output(n: int, pid: int, level: int, muted: bool = False) -> SimulatedOutput:
    return SimulatedOutput(
        f"{{0.0.0.00000000}}.{{sim-hs80-{n}}}",
        "Headset Earphone (CORSAIR HS80 RGB Wireless Gaming Headset)",
        rf"{{1}}.USB\VID_1B1C&PID_{pid:04X}&MI_00\6&28E18D9&{n}&0000",
        level=level,
        muted=muted,
    )


def single_bus() -> SimulatedBus:
    return SimulatedBus(SimulatedReceiver(SimulatedHeadset(760, DISCHARGING), serial="SIM0A6B0001"))


def single_audio() -> SimulatedAudio:
    headset = _headset_output(1, 0x0A6B, 45)
    speakers = SimulatedOutput(SPEAKERS.id, SPEAKERS.name, SPEAKERS.hardware_id, SPEAKERS.level)
    return SimulatedAudio(speakers, headset, default=headset.id)


def multi_bus() -> SimulatedBus:
    return SimulatedBus(
        SimulatedReceiver(SimulatedHeadset(760, DISCHARGING), serial="SIM0A6B0001"),
        SimulatedReceiver(SimulatedHeadset(310, DISCHARGING, on=False), serial="SIM0A6B0002"),
        SimulatedCable(SimulatedHeadset(420, CHARGING), serial="SIM0A690001"),
    )


def multi_audio() -> SimulatedAudio:
    speakers = SimulatedOutput(SPEAKERS.id, SPEAKERS.name, SPEAKERS.hardware_id, SPEAKERS.level)
    return SimulatedAudio(
        speakers,
        _headset_output(1, 0x0A6B, 45),
        _headset_output(2, 0x0A69, 30, muted=True),
        default=speakers.id,
    )


def scenario_name(scenario: str) -> str:
    return scenario if scenario in ("multi", "hid-only") else "1"


_buses: dict[str, SimulatedBus] = {}
_audio: dict[str, SimulatedAudio] = {}
_lock = threading.Lock()


def shared_bus(scenario: str = "1") -> SimulatedBus:
    """The simulated HID devices of this process for a scenario."""
    key = "multi" if scenario == "multi" else "1"
    with _lock:
        if key not in _buses:
            _buses[key] = multi_bus() if key == "multi" else single_bus()
        return _buses[key]


def shared_audio(scenario: str = "1") -> SimulatedAudio:
    """The simulated audio system of this process for a scenario (so a change is seen by the next read)."""
    key = "multi" if scenario == "multi" else "1"
    with _lock:
        if key not in _audio:
            _audio[key] = multi_audio() if key == "multi" else single_audio()
        return _audio[key]
