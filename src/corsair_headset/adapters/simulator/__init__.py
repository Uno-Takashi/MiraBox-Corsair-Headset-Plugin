"""The simulator adapter: simulated Corsair receivers and headsets that answer the same reports as the real ones,
behind hidapi's `enumerate()` / `open()` shape (so `HidGateway(SimulatedBus(...))` is the whole library running on
fake hardware), and a simulated audio system behind the `AudioGateway` port. Used by the tests, the end-to-end
test of the binaries, and CORSAIR_HEADSET_SIMULATOR=1 (one receiver), =multi (several devices) or =hid-only."""

from .audio import SimulatedAudio, SimulatedOutput
from .devices import SimulatedBus, SimulatedCable, SimulatedDevice, SimulatedHeadset, SimulatedReceiver
from .scenarios import multi_audio, multi_bus, scenario_name, shared_audio, shared_bus, single_audio, single_bus

__all__ = [
    "SimulatedAudio",
    "SimulatedBus",
    "SimulatedCable",
    "SimulatedDevice",
    "SimulatedHeadset",
    "SimulatedOutput",
    "SimulatedReceiver",
    "multi_audio",
    "multi_bus",
    "scenario_name",
    "shared_audio",
    "shared_bus",
    "single_audio",
    "single_bus",
]
