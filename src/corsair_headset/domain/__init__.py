"""The domain: Corsair headsets, their receivers, the battery, the audio output and the rules. Pure Python, no I/O.

- `bragi`: the HID frames of Corsair's "Bragi" property protocol (GET requests, replies)
- `gate`: the request rules every frame passes (only the two battery GETs)
- `devices`: the device table, connected devices, their stable ids, `resolve`
- `battery`: the battery reading (`Battery`)
- `audio`: output devices (`Endpoint`), the volume (`Volume`), which output an action follows
- `volume`: the knob and key steps
- `errors`: the exceptions
"""
