# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/).

## [Unreleased]

## [0.1.1] - 2027-01-02

### Changed

- The binaries are built with Python 3.14 (they were built with 3.12), and the library and a run from the source need
  it; uv installs it. `THIRD_PARTY_LICENSES.txt` adds Zstandard and, for Windows, zlib-ng, which Python now contains.
- comtypes 1.5.1 (Windows).

### Fixed

- `THIRD_PARTY_LICENSES.txt` in the plugin zip is readable by every user after unzipping on macOS (it was 0600 in
  0.1.0).

## [0.1.0] - 2026-12-22

### Added

- Knob action: the headset model, the battery (percent, gauge, charging bolt, "OFF" while the headset is off or out
  of range) and the volume (percent, speaker, bar) in the control bar. Turn to change the volume by 1, 2 or 5 %,
  press to mute or unmute.
- Key action: the same on a key face. Press to mute or unmute, to turn the volume up or down, or to read again.
- The headset's own audio output is found automatically by its USB ids (or its name); an action can also follow the
  default output or any output picked in its settings (the property inspector lists them, the headset's marked).
  The volume is the system's setting, so the knob follows the headset's own volume wheel (read twice a second).
- The battery of the Corsair HS80 RGB Wireless, read from its USB receiver (`1B1C:0A6B`) or the headset on its cable
  (`1B1C:0A69`) every 30 seconds, with only two read-only requests (battery level, charge state); iCUE may keep
  running. Several devices: each action follows the first device found or one chosen in its settings.
- Label setting: the headset model (for example `HS80`) or `Headset`.
- `corsair-headset`, a command line for Windows, macOS and Linux: `list`, `outputs`, `status`, `volume` and `mute`,
  with JSON output, clear exit codes and `--simulator`; on Linux the battery only, with a udev rule.
- `corsair_headset`, a Python library: discovery with stable device ids, the battery, the outputs and their volume
  and mute (Windows Core Audio through comtypes with static interface definitions; macOS CoreAudio through ctypes,
  not yet tested on a Mac).
- A request gate: only the two battery GETs are ever sent, and only to the vendor collection of the devices in the
  device table; no SET, never the software mode.
- A layered code base (domain, application, adapters, composition roots) with a test of the dependency rule, and
  tests by layer with branch coverage; a simulator of receivers, headsets and the audio system
  (`CORSAIR_HEADSET_SIMULATOR=1`, or `=multi`).
- Release files for Windows, macOS and Linux, built and smoke-tested by GitHub Actions with build provenance: one
  plugin zip with the Windows exe and the macOS (Apple silicon) binary, and the command line for each system. macOS
  and Linux are not yet tested with a real headset.
- Every archive carries `THIRD_PARTY_LICENSES.txt`, the full licence texts of what its binaries bundle, written at
  build time; each release also attaches the exact source packages of the libraries the Linux command line bundles
  from the hidapi wheel (`*.src.rpm`; libusb, libudev, libblkid and libmount are under the LGPL), downloaded and
  verified against AlmaLinux's signed repository metadata.

[Unreleased]: https://github.com/Uno-Takashi/MiraBox-Corsair-Headset-Plugin/compare/v0.1.1...HEAD
[0.1.1]: https://github.com/Uno-Takashi/MiraBox-Corsair-Headset-Plugin/compare/v0.1.0...v0.1.1
[0.1.0]: https://github.com/Uno-Takashi/MiraBox-Corsair-Headset-Plugin/releases/tag/v0.1.0
