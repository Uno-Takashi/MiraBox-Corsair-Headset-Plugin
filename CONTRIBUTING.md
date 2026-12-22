# Contributing

Thanks for helping! Issues and pull requests are welcome.

## Reporting a headset or a problem

Open an issue with:

- the headset model and how it is connected: its receiver (the PID in Device Manager, for example
  `VID_1B1C&PID_0A6B`) or its cable,
- the operating system, the MiraBox Stream Dock device and software version, and whether iCUE runs,
- what you expected and what you saw,
- the end of `%APPDATA%\HotSpot\StreamDock\plugins\com.unotakashi.corsairheadset.sdPlugin\logs\plugin.log`,
- for the volume: the output's name (`corsair-headset outputs`).

A report that an untested setup works (the HS80 on its cable, macOS, Linux, two receivers) is just as useful as a
bug report. Another Corsair headset is welcome too: say its receiver's USB id and what `corsair-headset status`
prints.

## Pull requests

1. `uv sync`, then make your change with tests (no hardware needed: use `SimulatedBus` and the simulated receivers
   and headsets in `src/corsair_headset/adapters/simulator/`, `SimulatedAudio`, or the in-memory fakes in
   `tests/application/fakes.py`). Keep the dependency rule of the layers (`tests/test_architecture.py`).
2. `uv run pytest -q`, `uv run ruff check .` and `uv run ruff format --check .` must pass.
3. If you changed the pictures, run `scripts/make_images.py` and `scripts/screenshots.py` and commit the PNGs.
4. Add a line to `CHANGELOG.md` under *Unreleased* for user-visible changes.
5. Write code, comments and docs in English.

Only the two battery GET requests are ever sent to a receiver (`src/corsair_headset/domain/gate.py`). A new device
needs a source for its protocol (see `docs/protocol.md`) and a read-only test on real hardware; changes that would
write to a headset or switch it to software mode are not accepted.
