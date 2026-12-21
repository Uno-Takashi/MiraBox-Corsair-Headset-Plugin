# AGENTS.md

Guidance for AI coding agents (Claude Code, Codex, Copilot and others) working on this repository.
Humans: see [README.md](README.md) and [docs/development.md](docs/development.md).

## What this is

A MiraBox Stream Dock plugin written in Python and packaged with PyInstaller as `CorsairHeadset.exe` (Windows) and
`CorsairHeadset` (macOS), plus a command line (`corsair-headset`) and a Python library (`corsair_headset`) for
Corsair wireless headsets (the HS80 RGB Wireless). It reads the battery through the headset's USB receiver (HID,
Corsair's "Bragi" protocol, two GET requests only) and shows it with the volume of the headset's audio output (the
operating system's setting) on a knob (the N4 Pro control bar, 176x112) or a key (144x144). Turning the knob
changes that volume, pressing it mutes. Unofficial; not affiliated with Corsair or MiraBox.

## Commands

```bash
uv sync                          # set up
uv run pytest -q                 # tests with branch coverage (fails under 90 %); no hardware needed
uv run ruff check . && uv run ruff format --check .
uv run python cli.py --simulator status     # the command line on a simulated receiver and audio system
uv run python scripts/make_images.py        # after changing adapters/render or the icons
uv run python scripts/screenshots.py        # regenerate docs/images
```

Building: `uv run pyinstaller --noconfirm main.spec` (the plugin, on Windows or macOS; then `scripts/exe_smoke.py`
and `scripts/package.py plugin`) and `uv run pyinstaller --noconfirm cli.spec` (the command line, on Windows, macOS
or Linux; then `scripts/cli_smoke.py` and `scripts/package.py cli`); before packaging, `scripts/licenses.py` writes
the full licence texts of what the binaries bundle (every archive carries them). CI runs the checks (`.github/workflows/test.yml`)
and builds all of them (`build.yml`) on every push; a `v*` tag runs both again and then publishes a release
(`release.yml`).

Environment: `.devcontainer/` (simulated receiver and audio, no USB in the container). Periodic maintenance:
`.claude/skills/maintenance/SKILL.md` (`/maintenance`). Publishing a version: `.claude/skills/release/SKILL.md`
(`/release`).

## Layers (Clean Architecture)

`src/corsair_headset/`, with the dependency rule enforced by `tests/test_architecture.py`:

```
domain  <-  application  <-  adapters  <-  composition roots
```

- `domain/` - pure Python, no I/O, no threads, no hid / comtypes / ctypes / PIL / websocket. `bragi` (the frames,
  the two-reads rule), `gate` (which interfaces may be opened, which frames may be sent), `devices` (the device
  table, `DeviceInfo`, stable ids, `resolve`), `battery` (`Battery`), `audio` (`Endpoint`, `Volume`, which output an
  action follows), `volume` (the knob and key steps), `errors`.
- `application/` - use cases and ports; imports only the domain (and `threading`). `ports` (`HeadsetGateway`,
  `AudioGateway`, `Scheduler`, `TaskRunner`, `Log` as `typing.Protocol`), `use_cases` (list, find, read the
  battery, find an output, read and change the volume and mute, the status), `headset` (`Headset`, the library
  object), `monitor` (`BatteryMonitor` every 30 s, `VolumeMonitor` every 0.5 s with serialised changes,
  `MonitorRegistry`, `Subscription`, `View`).
- `adapters/`:
  - `hid/` - `transport` (drain, GET, the two-reads rule, asks the gate, the process-wide `lock`), `gateway`
    (`HidGateway`, `HidapiBackend`: discovery and battery reads implementing `HeadsetGateway`).
  - `audio/` - `windows` (Core Audio on a COM worker thread) over `windows_api` (comtypes, static interface
    definitions; Windows only), `macos` (CoreAudio through ctypes; not yet tested on a Mac), `unsupported` (Linux).
  - `simulator/` - simulated headsets, receivers, cables and a bus with hidapi's `enumerate()` / `open()` shape,
    and a simulated audio system.
  - `render/` - the white-only pictures from a plain `Picture` view model (imports no domain or application).
  - `streamdock/` - `runtime/` (WebSocket, dispatch, `Action`, `Timer`, `Logger`; derived from the MiraboxSpace
    SDK), `actions/` (the knob and key controllers; `action_factory(registry)`), `presenter` (View -> Picture).
  - `cli/` - `corsair-headset` (`list`, `outputs`, `status`, `volume`, `mute`), a second composition root.
- Composition roots: `corsair_headset/__init__.py` + `library.py` (the library facade: `discover`, `open_device`,
  `outputs`, backend and audio choice incl. `CORSAIR_HEADSET_SIMULATOR`), `main.py` (the plugin),
  `adapters/cli/app.py`. The root `main.py` and `cli.py` only put `src` on the path (PyInstaller entry points).
- `com.unotakashi.corsairheadset.sdPlugin/`: manifest, property inspector (`pi.js` binds `data-setting` selects to
  the action's settings and fills the device and output lists from `listDevices` / `listOutputs`), images.
- `docs/protocol.md`: the frames, the properties, the device table, the audio interfaces and the sources.

## Rules

- **Dependency rule.** Inner layers never import outer ones. New domain code is pure; new I/O goes into an adapter
  behind a port. Wire concrete adapters only in a composition root. `tests/test_architecture.py` must pass.
- **Hardware safety (the headset).** Send only the two Bragi GET requests for properties `0x0F` (battery level) and
  `0x10` (charge state), through `Transport.write` (which asks `domain.gate.request_verdict`), and open only the
  vendor collection of the devices in `domain.devices.DEVICES`. Never send a SET, never switch the headset to
  software mode (property `0x03`), never probe other properties or send frames of other shapes, never open other
  devices or collections, and never stop, restart or reconfigure iCUE. Do not widen the gate or the device table
  without a source in `docs/protocol.md`, simulator support, tests, and a read on real hardware with the user present.
- **Volume safety.** Reading the real system volume, mute and output list is fine. Do not change the real volume or
  mute (someone may be listening): test the set paths with the fakes and the simulator only, and try them on a real
  system only with the user present and agreeing.
- **MiraBox Stream Dock.** Do not copy into its plugins folder, quit it or restart it unless the user asks.
- **Secrets.** Never read, print or copy any `.env` file.
- **Language.** Code, comments, docstrings, docs, commit messages and UI strings are in English. Write "MiraBox
  Stream Dock" in prose; keep real identifiers (the MiraboxSpace GitHub org, `com.mirabox...`) as they are.
- **Style.** Python 3.12, ruff (line length 120). Keep modules small and typed. Prefer explicit code over dynamic
  discovery (actions are registered in `adapters/streamdock/actions/__init__.py`; lazy imports are listed as hidden
  imports in the specs, so PyInstaller sees them).
- **Tests.** Organised by layer (`tests/domain`, `tests/application` with the in-memory fakes in
  `tests/application/fakes.py`, `tests/adapters/*` on the simulator and fake COM / CoreAudio objects, `tests/e2e`).
  Every behaviour change comes with tests that run without hardware. `uv run pytest -q` (coverage at least 90 %,
  branch) and ruff must pass. `adapters/audio/windows_api.py` is left out of coverage; it is exercised on Windows by
  `tests/adapters/audio/test_windows_live.py` (reads only) and by the smoke tests of the frozen binaries.
- **Pictures.** Change drawing only in `adapters/render`; regenerate `static/img` and `docs/images` with the scripts
  and commit the PNGs. Keep the white-only look that matches Stream Dock's built-in knobs and the Pulsar mouse plugin.
- **Versions.** `pyproject.toml`, `manifest.json` and `src/corsair_headset/_version.py` carry the same version
  (`tests/test_versions.py`); the release workflow checks it against the tag. Add a `CHANGELOG.md` entry for
  user-visible changes.
- **Threads.** HID access happens off the WebSocket thread (monitor jobs, `MonitorRegistry.list_devices`); the lock
  in `adapters/hid/transport.py` keeps one request at a time for the whole process. COM calls happen only on the
  audio worker thread of `WindowsAudio`. Do not call the receiver or the audio system from event handlers directly.

## Gotchas

- WSL cannot see USB devices; to try the real receiver use the Windows Python (see docs/development.md).
- iCUE talks to the receiver all the time and its replies reach every program: that is why a value needs two reads
  that agree. Do not "fix" it by switching the headset to software mode.
- A headset that is off does not answer: the read times out (1 s) and the battery shows "OFF". Keep it cheap.
- Stream Dock must be quit before replacing `CorsairHeadset.exe`, and only reads the manifest at start-up.
- The packaged plugin has no console (`console=False` on Windows); logs go to `logs/plugin.log` next to the
  executable.
- `setImage` has no state field, so the actions resend the whole picture when anything changes.
- Importing comtypes initialises COM in the importing thread: import `windows_api` only from the audio worker.
- Output names are localised (Japanese Windows: "ヘッドセット イヤフォン (...)"); match on the USB ids, not the name.
- On Linux the hidapi wheel's `hid` module uses libusb; users need `packaging/linux/70-corsair-headset.rules`.
