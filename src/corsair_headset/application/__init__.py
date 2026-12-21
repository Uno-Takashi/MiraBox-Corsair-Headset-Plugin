"""The application: use cases and ports. Depends only on the domain; reaches devices, the audio system, time and
threads through the ports in `ports` (implemented by the adapters).

- `ports`: `HeadsetGateway` (receivers and headsets), `AudioGateway` (outputs and their volume), `Scheduler`,
  `TaskRunner`, `Log`
- `use_cases`: list and find devices, read the battery, find an output, read and change its volume and mute
- `headset`: `Headset`, one device with its battery and its output (what the library hands out)
- `monitor`: `BatteryMonitor` / `VolumeMonitor` / `MonitorRegistry`, the shared pollers, and the `View`
"""
