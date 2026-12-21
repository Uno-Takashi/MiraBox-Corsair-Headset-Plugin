# Development

## Set-up

This is the Corsair Headset Plugin for MiraBox Stream Dock (and its command line and library). The project uses [uv](https://docs.astral.sh/uv/) and Python 3.12.

```bash
uv sync                 # create .venv with the runtime and dev dependencies
uv run pytest -q        # all tests with branch coverage (fails under 90 %), incl. end-to-end runs
uv run ruff check .     # lint
uv run ruff format .    # format
```

The tests need no hardware. Everything that talks to a receiver can use the simulator
(`src/corsair_headset/adapters/simulator/`): `SimulatedHeadset` (the battery level and charge state, on or off),
`SimulatedReceiver` (1B1C:0A6B, relays target 0x09 to its headset, with iCUE's lighting replies in between),
`SimulatedCable` (the HS80 on its cable, 1B1C:0A69, answering on 0x08) and `SimulatedBus`, which holds several of
them behind hidapi's `enumerate()` / `open()`. Any frame the request gate refuses raises `OSError`, so a test fails
if the library ever sends one. `SimulatedAudio` stands in for the system's outputs and their volume. The Windows and
macOS audio adapters are tested with fake COM objects and a fake CoreAudio library on every system.

### Dev Container

`.devcontainer/` sets up the same environment in a container (uv, Python, gh, Claude Code, rtk), with the host's
`~/.claude` and `~/.config/gh` mounted. USB devices are not passed into the container, so it sets
`CORSAIR_HEADSET_SIMULATOR=1`: the plugin, the command line and the tests use the simulated receiver and audio
there. Use a host terminal to talk to a real headset.

### Maintenance

`.claude/skills/maintenance/SKILL.md` is the runbook for periodic maintenance (security fixes first, then the Dev
Container, the pinned GitHub Actions, Python and the dependencies, the upstream protocol and SDK sources, and an
optional patch release). Claude Code runs it as `/maintenance`; it also works as a checklist by hand.

### Releasing with Claude Code

`.claude/skills/release/SKILL.md` is the runbook for publishing a version (see [Releasing](#releasing)): choosing
the version, the version bump pull request, the tag, and checking the published files, checksums and build
provenance. Claude Code runs it as `/release` and asks before anything public happens.

## Layers and the dependency rule

The code is split into layers (Clean Architecture). Each layer imports only the layers inside it:

```
          composition roots: corsair_headset/__init__.py + library.py (library), main.py (plugin), adapters/cli
                                      |
adapters:  hid   audio   simulator   render   streamdock   cli     (devices, outputs, pictures, Stream Dock, terminal)
                                      |
application:   use_cases   ports   headset   monitor               (what the program does, through ports)
                                      |
domain:   bragi  gate  devices  battery  audio  volume  errors     (pure rules, no I/O)
```

- **domain** is pure Python: no I/O, threads or clocks, no hid, comtypes, ctypes, PIL or websocket. It knows the
  frames and the two-reads rule (`bragi`), what may be opened and sent (`gate`), the device table and how devices
  are identified and found again (`devices`), the battery reading, the outputs and which one an action follows
  (`audio`), and the volume steps.
- **application** holds the use cases (list, find, read the battery, find an output, read and change its volume
  and mute, the status) and the shared monitors (a battery poller per device setting, a volume poller per output
  setting with serialised changes). It reaches the outside only through the ports in `application/ports.py`
  (`HeadsetGateway`, `AudioGateway`, `Scheduler`, `Log`, all `typing.Protocol`, and `TaskRunner`).
- **adapters** implement the ports and talk to the world: `hid` (the Bragi wire over hidapi), `audio` (Windows Core
  Audio through comtypes on a COM worker thread, macOS CoreAudio through ctypes, nothing on Linux), `simulator`
  (fake hardware with hidapi's shape, a fake audio system), `render` (Pillow pictures from a plain `Picture` view
  model), `streamdock` (the plugin runtime, the knob / key controllers and their presenter), `cli`.
- **composition roots** wire concrete adapters into the use cases: the library facade (`corsair_headset`,
  `library.py`), the plugin (`corsair_headset/main.py`) and the command line (`adapters/cli/app.py`). The root
  `main.py` and `cli.py` only put `src` on the path; they are the PyInstaller entry points.

`tests/test_architecture.py` reads every module's imports and fails when a layer imports an outer one, when the
domain or the application imports hid, comtypes, ctypes, PIL or websocket, when `render` imports domain objects,
when `hid`, `audio` or `simulator` import the Stream Dock or render adapters, or when anything but
`adapters/audio/windows_api.py` imports comtypes.

## Layout

```
.
├── main.py, main.spec                    the plugin's entry point and PyInstaller build (CorsairHeadset.exe)
├── cli.py, cli.spec                      the command line's entry point and PyInstaller build (corsair-headset)
├── src/corsair_headset/
│   ├── __init__.py, library.py           the library facade: discover(), open_device(), outputs(), the backend choice
│   ├── main.py                           the plugin's composition root
│   ├── domain/                           bragi, gate, devices, battery, audio, volume, errors
│   ├── application/                      ports, use_cases, headset, monitor
│   └── adapters/
│       ├── hid/                          transport (drain, GET, two reads, the gate), gateway
│       ├── audio/                        windows (+ windows_api, comtypes), macos (ctypes), unsupported
│       ├── simulator/                    simulated headsets, receivers, cables, bus, audio, scenarios
│       ├── render/                       the white-only pictures
│       ├── streamdock/                   runtime/ (SDK-derived), actions/ (knob, key), presenter
│       └── cli/                          the corsair-headset command line
├── com.unotakashi.corsairheadset.sdPlugin/   what goes into Stream Dock's plugins folder (manifest, property inspector, images)
├── packaging/linux/                      the udev rule for Linux
├── scripts/
│   ├── make_images.py                    draws the plugin's icons and default pictures
│   ├── screenshots.py                    draws docs/images
│   ├── exe_smoke.py                      runs the end-to-end tests against the built plugin exe
│   ├── cli_smoke.py                      runs the built command line against the simulator
│   └── package.py                        builds the release files (plugin zip, command line archives)
├── tests/
│   ├── domain/                           pure unit tests
│   ├── application/                      use cases and the monitors with in-memory fake ports (fakes.py)
│   ├── adapters/                         hid, audio, simulator, render, streamdock, cli
│   ├── e2e/                              the plugin process against a fake Stream Dock
│   ├── test_architecture.py              the dependency rule
│   └── test_composition.py, test_packaging.py, test_versions.py
└── docs/
```

## Running with a simulated headset

Set `CORSAIR_HEADSET_SIMULATOR=1` and the plugin (and the library, and the command line) talks to the simulator (one
HS80 receiver with its headset on at 76 %, its output at 45 % as the default) instead of USB and the real audio
system; `CORSAIR_HEADSET_SIMULATOR=multi` simulates several devices (a receiver with its headset on, a second
receiver whose headset is off, an HS80 charging on its cable, and their outputs next to the speakers).
`CORSAIR_HEADSET_SIMULATOR=hid-only` simulates the receiver but uses the real audio system (the end-to-end
`audio_check` uses it to read the real outputs); the command line's `--simulator` never uses it. Only these names
turn the simulator on; unset, `0`, `false`, `no` and `off` mean the real devices, and any other value (a typo such
as `mutli`) is refused: the command line exits with 2 and the plugin logs it and does not start. This works on any OS, also inside Stream Dock, which is handy to try
the pictures, the lists and the controls without a headset.

## Using the library

`src` must be on the path (`uv run` does it for the tests through `pyproject.toml`; elsewhere add it).

```python
from corsair_headset import discover, open_device
from corsair_headset.adapters.simulator import multi_audio, multi_bus

bus, audio = multi_bus(), multi_audio()  # leave them out to use the real devices and audio system
for info in discover(bus):
    print(info.id, info.name, info.connection)
headset = open_device(discover(bus)[2].id, bus, audio)  # the HS80 on its cable
print(headset.read_battery())  # Battery(connected=True, level=420, charge_state=1)
print(headset.output().name, headset.read_volume())
headset.set_volume(50)  # validated (0..100), written, read back
headset.set_mute(False, output="default")  # the default output instead of the headset's
```

## The command line

`cli.py` runs `corsair-headset` from the source tree:

```bash
uv run python cli.py --simulator list
uv run python cli.py --simulator status --json
uv run python cli.py --simulator volume 30
CORSAIR_HEADSET_SIMULATOR=multi uv run python cli.py outputs
```

Its tests (`tests/adapters/cli/`) run it in-process and as a subprocess with the simulator.

## Talking to the real receiver

WSL cannot see USB HID devices. Use the Windows Python through the Windows uv from a Windows clone of the
repository (`uv.exe sync`, then):

```bash
uv.exe run --frozen python cli.py list
uv.exe run --frozen python cli.py status        # reads only: the two battery GETs and the volume
```

`status`, `list` and `outputs` only read. `volume` and `mute` with a value change the system's volume: run them
only when the person listening agrees. Never send anything to the receiver but the two GETs of
[protocol.md](protocol.md) (the gate refuses everything else), and never stop or restart iCUE.

On Linux, install `packaging/linux/70-corsair-headset.rules` (see the README) so that a normal user may open the
receiver; the hidapi wheel's `hid` module uses libusb there.

## Building

PyInstaller cannot cross-compile: build each executable on the system it is for (or let CI do it).

The plugin (Windows and macOS; `CodePathWin` / `CodePathMac` in the manifest name the two binaries):

```bash
uv sync --frozen
uv run --frozen pyinstaller --noconfirm main.spec      # dist/CorsairHeadset.exe on Windows, dist/CorsairHeadset on macOS
uv run --frozen python scripts/exe_smoke.py              # the end-to-end tests against the binary
uv run --frozen python scripts/licenses.py --platform windows-x86_64 --build build/main --build build/cli \
    --out dist/THIRD_PARTY_LICENSES-windows-x86_64.txt   # the full licence texts of what the binaries bundle
uv run --frozen python scripts/package.py plugin --win dist/CorsairHeadset.exe \
    --licenses dist/THIRD_PARTY_LICENSES-windows-x86_64.txt   # and/or --mac dist/CorsairHeadset, with its licences
```

`scripts/licenses.py` reads what PyInstaller bundled from its tables of contents (`build/*/PYZ-00.toc`,
`PKG-00.toc`) and writes the name, exact version and full licence text of each part; it fails when anything bundled
has no licence text. Run it with the interpreter that built the binaries. `packaging/licenses/` holds the upstream
texts the build environment does not ship (the libraries linked into Python, the Linux libraries the hidapi wheel
vendors, libgcc).

`exe_smoke.py` runs the simulated scenario (turn, press, lists) and then the read-only check with the real audio
system, which shows that the frozen exe loads its audio binding (comtypes on Windows). The release zip carries both
binaries (`--require-all`); `.github/workflows/build.yml` builds each on its own runner and assembles the zip. To
try a build in Stream Dock: quit Stream Dock, unzip into its plugins folder (Windows
`%APPDATA%\HotSpot\StreamDock\plugins\`, macOS `~/Library/Application Support/HotSpot/StreamDock/plugins/`), start
Stream Dock. New actions and manifest changes are only read at start-up.

The command line (Windows, macOS, Linux):

```bash
uv sync --frozen
uv run --frozen pyinstaller --noconfirm cli.spec        # dist/corsair-headset (dist\corsair-headset.exe on Windows)
uv run --frozen python scripts/cli_smoke.py            # the built binary against the simulator, then the real outputs
uv run --frozen python scripts/licenses.py --platform linux-x86_64 --build build/cli --out dist/THIRD_PARTY_LICENSES-linux-x86_64.txt \
    --sources dist/SOURCES-linux-x86_64.json   # the exact source packages a release attaches (scripts/sources.py)
uv run --frozen python scripts/package.py cli --binary dist/corsair-headset --platform linux-x86_64 \
    --licenses dist/THIRD_PARTY_LICENSES-linux-x86_64.txt
```

The hidapi wheel carries its native code on all three systems (on Linux also libusb and libudev, which PyInstaller
collects). `hid` and the audio adapters are imported lazily, so the specs list them as hidden imports; on Windows
also comtypes, whose interfaces are declared statically (nothing is generated at run time).

## Images

`scripts/make_images.py` draws everything in `com.unotakashi.corsairheadset.sdPlugin/static/img` and
`scripts/screenshots.py` draws `docs/images`. Run both after changing `src/corsair_headset/adapters/render/` and
commit the results.

## Releasing

1. Update the version in `pyproject.toml`, `com.unotakashi.corsairheadset.sdPlugin/manifest.json` **and**
   `src/corsair_headset/_version.py` (and `uv lock`; `tests/test_versions.py` checks they agree), and add a section to
   `CHANGELOG.md` (`## [x.y.z] - YYYY-MM-DD`).
2. Commit, then tag and push: `git tag vX.Y.Z && git push origin vX.Y.Z`.
3. The release workflow (`release.yml`) runs the same lint, tests and image check as CI on the tagged commit
   (`test.yml`), and (`build.yml`) builds and tests the plugin binaries on Windows and macOS and the command line on Windows, macOS and Linux, checks that the tag matches the versions, assembles the
   plugin zip, and publishes a GitHub release with the files, `SHA256SUMS.txt` and build provenance attestations,
   using the CHANGELOG section as the notes.
4. Check the release: the five files are there, `sha256sum -c SHA256SUMS.txt` passes on a download, and
   `gh attestation verify <file> --repo Uno-Takashi/MiraBox-Corsair-Headset-Plugin` succeeds.

The full checklist, with how to choose the version and what to do when a release goes wrong, is the release skill
(`.claude/skills/release/SKILL.md`).

**Sources attached to every release.** The Linux command line bundles libraries the hidapi wheel vendors
(AlmaLinux 8 builds; libusb, libudev, libblkid and libmount are under the LGPL). `scripts/licenses.py --sources`
lists their exact source packages from the libraries' own debug links, and the package job of `build.yml` runs
`scripts/sources.py`, which downloads each `.src.rpm` from vault.almalinux.org and verifies it: the repository's
`repomd.xml` signature against AlmaLinux 8's key (pinned fingerprint), the primary metadata's checksum, the
package's sha256, and the RPM header's name, version and release against the list. The packages go into the release
files and `SHA256SUMS.txt`; a missing or mismatched one fails the build, so nothing is published without them, and
the release job checks every file against `SHA256SUMS.txt` before publishing. libgcc_s (GPL-3.0 with the GCC
Runtime Library Exception) has no source package attached: the exception allows distributing the run-time library
with the program without the GPL's obligations. To try the download: `uv run --no-project python
scripts/sources.py --list dist/SOURCES-linux-x86_64.json --out /tmp/sources` after the Linux licence step.
