"""The adapters: everything that touches the outside world.

- `hid`: the Bragi wire protocol over hidapi, implementing the application's `HeadsetGateway`
- `audio`: the system's outputs and their volume (Windows Core Audio, macOS CoreAudio), the `AudioGateway`
- `simulator`: simulated receivers and headsets behind the same HID backend shape, and a simulated audio system
- `render`: the pictures (Pillow), from a plain view model
- `streamdock`: the MiraBox Stream Dock plugin runtime, the knob and key controllers and their presenter
- `cli`: the `corsair-headset` command line
"""
