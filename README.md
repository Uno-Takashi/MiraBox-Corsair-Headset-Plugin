# Corsair Headset Plugin for MiraBox Stream Dock

[![CI](https://github.com/Uno-Takashi/MiraBox-Corsair-Headset-Plugin/actions/workflows/ci.yml/badge.svg)](https://github.com/Uno-Takashi/MiraBox-Corsair-Headset-Plugin/actions/workflows/ci.yml)
[![Coverage](https://raw.githubusercontent.com/Uno-Takashi/MiraBox-Corsair-Headset-Plugin/python-coverage-comment-action-data/badge.svg)](https://github.com/Uno-Takashi/MiraBox-Corsair-Headset-Plugin/tree/python-coverage-comment-action-data)
[![Release](https://img.shields.io/github/v/release/Uno-Takashi/MiraBox-Corsair-Headset-Plugin)](https://github.com/Uno-Takashi/MiraBox-Corsair-Headset-Plugin/releases/latest)
[![Downloads](https://img.shields.io/github/downloads/Uno-Takashi/MiraBox-Corsair-Headset-Plugin/total)](https://github.com/Uno-Takashi/MiraBox-Corsair-Headset-Plugin/releases)
![Platforms](https://img.shields.io/badge/platform-Windows%20%7C%20macOS%20%7C%20Linux%20(CLI)-informational)
![Python](https://img.shields.io/badge/python-3.12-3776AB?logo=python&logoColor=white)
[![Ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

A [MiraBox Stream Dock](https://www.mirabox.com/) plugin that shows the **battery and the volume of a Corsair
wireless headset** on a knob or a key: **turn the knob to change the volume, press it to mute**. The battery is
read from the headset's USB receiver directly; the volume is the system's volume of the headset's audio output,
the same one the headset's own volume wheel changes, so the knob follows the wheel.

**Unofficial**: this project is not affiliated with, endorsed by or supported by Corsair or MiraBox.

## Features

- **Knob** (control bar): the headset model, the battery (gauge, percent, a bolt while charging) and the volume in
  large type with a speaker and a bar. Turn to change the volume by 1, 2 (default) or 5 %, press to mute or unmute.
  Muted shows the crossed-out speaker and "Muted"; turning while muted changes the level and keeps the mute.
- **Key**: the same on a key face. On press: mute on / off (default), volume up, volume down, or read again.
- **The headset's own output is found automatically** (by its USB ids, so it also works when Windows names it in
  another language). Or follow the system's default output, or pick any output from a list.
- The volume is read twice a second, so a turn of the headset's wheel shows up at once. The battery is read every
  30 seconds; a headset that is switched off or out of range shows **OFF**.
- **Several devices**: every receiver (and an HS80 on its cable) is found; each action follows "the first device
  found" or one device you pick.
- Reads the battery with two read-only requests: it never changes anything on the headset, and iCUE may keep
  running.
- White-only pictures that match Stream Dock's built-in knobs (and the
  [Pulsar mouse plugin](https://github.com/Uno-Takashi/MiraBox-Pulsar-Mouse-Plugin)).
- No vendor software needed, no network, no account.

### Knob

![Knob states: reading, turned, muted, low battery, charging, the label; headset off, no output, no reading](docs/images/knob-states.png)

### Key

![Key states: the same, and the volume up / down keys](docs/images/key-states.png)

## Requirements

| | |
|---|---|
| MiraBox Stream Dock | MiraBox Stream Dock software on Windows 10 / 11 (tested with 3.10.206 on Windows 11) or macOS 11+ (Apple silicon build, not yet tested on a Mac). The knob needs a device with knobs and a control bar (tested on the **N4 Pro E**); the key works on any device with keys. |
| Headset | **Corsair HS80 RGB Wireless** with its USB receiver (`1B1C:0A6B`), or on its USB cable (`1B1C:0A69`). |

| Headset | Battery | Volume |
|---|---|---|
| HS80 RGB Wireless, through its receiver | tested (Windows 11, iCUE 5 running) | tested on Windows from the Stream Dock knob: reading, turning to change it, pressing to mute, and following the headset's own wheel |
| HS80 RGB Wireless, on its cable | expected (same protocol), untested | any output can be followed |
| Other Corsair headsets (Virtuoso, Void, HS80 MAX, ...) | not supported yet | the "Default output device" or a picked output works with any headset |

The volume works with any output device: only the battery needs a supported receiver. Reports for untested
headsets and systems are welcome: see [CONTRIBUTING.md](CONTRIBUTING.md).

## Install

Every [release](https://github.com/Uno-Takashi/MiraBox-Corsair-Headset-Plugin/releases/latest) has:

| File | For |
|---|---|
| `com.unotakashi.corsairheadset.sdPlugin.zip` | the MiraBox Stream Dock plugin, for Windows and macOS (one zip for both) |
| `corsair-headset-<version>-windows-x86_64.zip` | the [command line](#command-line) on Windows |
| `corsair-headset-<version>-macos-arm64.tar.gz` | the command line on macOS (Apple silicon) |
| `corsair-headset-<version>-linux-x86_64.tar.gz` | the command line on Linux (battery only), with the udev rule |
| `*.src.rpm` | the exact sources of the libraries the Linux command line bundles from the hidapi wheel (AlmaLinux 8 source packages; libusb, libudev, libblkid and libmount are under the LGPL) |
| `SHA256SUMS.txt` | checksums of the files above |

The builds are made by [GitHub Actions](.github/workflows/build.yml) from the tagged commit, with build provenance
attestations (`gh attestation verify <file> --repo Uno-Takashi/MiraBox-Corsair-Headset-Plugin`). The Windows build is
tested in a real Stream Dock with the real headset (battery, volume, mute); the macOS and Linux
builds are smoke-tested by CI with the simulated headset but not yet with real hardware. Reports are welcome.

### The plugin

1. Download `com.unotakashi.corsairheadset.sdPlugin.zip`.
2. Quit MiraBox Stream Dock (Windows: right-click the tray icon, then Exit; macOS: quit it from the menu bar).
3. Unzip it into Stream Dock's plugins folder, so that you get a `com.unotakashi.corsairheadset.sdPlugin` folder
   there:
   - Windows: `%APPDATA%\HotSpot\StreamDock\plugins\`
   - macOS: `~/Library/Application Support/HotSpot/StreamDock/plugins/`
4. Start Stream Dock. The actions are in the **Corsair Headset** category.

To update, quit Stream Dock and replace the folder (the running plugin cannot be overwritten). To uninstall, quit
Stream Dock and delete the folder.

The binaries are not code-signed. Windows SmartScreen or an antivirus may warn about `CorsairHeadset.exe`; on
macOS, if Gatekeeper blocks the plugin, remove the quarantine flag once:
`xattr -dr com.apple.quarantine ~/Library/Application\ Support/HotSpot/StreamDock/plugins/com.unotakashi.corsairheadset.sdPlugin`.

### The command line

Unpack the archive for your system and put `corsair-headset` on your `PATH`. On Linux, install the udev rule from
the archive once (see its `README.txt`) to use the receiver without root.

## Usage

Drag an action from the **Corsair Headset** category onto the Stream Dock:

| Action | Where | Settings |
|---|---|---|
| Headset Volume & Battery (knob) | a knob | Device: first device found / one of the connected devices. Output: headset (automatic) / default output device / one of the outputs. Step: 1 / 2 / 5 %. Label: headset model / "Headset" |
| Headset Volume & Battery (key) | a key | Device, Output, Step and Label as above. On press: mute on / off / volume up / volume down / read again only |

The Device list shows every connected receiver and cabled headset, for example `HS80 (receiver)`; press ↻ to look
again. The Output list marks the headset's own output and the default one. A device or output that is not
connected right now keeps its place as "Saved choice (not connected)".

| On screen | Meaning |
|---|---|
| `--` battery | No reading yet, or no receiver is plugged in (or not the chosen one). |
| `OFF` battery | The receiver is there, but the headset is switched off, asleep or out of range. |
| `--` and `NO OUTPUT` | The output the action follows is not there (the headset's output, or the chosen one). |
| Crossed-out speaker, `Muted` | The output is muted. The bar still shows the level. |
| ⚠ after turning or pressing | There is no output to change, or the system refused the change. |

## How it works

The receiver answers Corsair's "Bragi" property protocol on its vendor HID interface. The plugin sends two GET
requests, for the battery level and the charge state, the same ones iCUE uses, and nothing else: it never changes a
setting and never switches the headset to software mode. Because iCUE sees the same replies, a value only counts
when two reads in a row agree. The volume is the operating system's: Core Audio's endpoint volume on Windows,
CoreAudio on macOS. Details and sources: [docs/protocol.md](docs/protocol.md).

## Command line

`corsair-headset` reads the battery and reads or changes the volume from a terminal, on Windows and macOS (Linux:
the battery only). MiraBox Stream Dock is not needed. Download the file for your system from the
[latest release](https://github.com/Uno-Takashi/MiraBox-Corsair-Headset-Plugin/releases/latest), or run it from a
checkout with `uv run python cli.py`.

```console
$ corsair-headset list
0a6b-p1a2b3c4d5e  HS80 (receiver)
$ corsair-headset status
HS80 (receiver)  0a6b-p1a2b3c4d5e
  battery  76 % (discharging)
  volume   45 %
  mute     off
  output   Headset Earphone (CORSAIR HS80 RGB Wireless Gaming Headset)
$ corsair-headset volume 30
volume: 30 %
$ corsair-headset volume +5
volume: 35 %
$ corsair-headset mute toggle
mute: on
```

| Command | What it does |
|---|---|
| `corsair-headset list [--json]` | the connected receivers and cabled headsets (id, name, connection) |
| `corsair-headset outputs [--device ID] [--json]` | the audio outputs, the headset's own and the default one marked |
| `corsair-headset status [--device ID] [--output auto\|default\|ID] [--json]` | battery, charge state, volume, mute and output |
| `corsair-headset volume [0-100 \| +N \| -N] [--device ID] [--output ...] [--json]` | show the volume, or set it |
| `corsair-headset mute [on \| off \| toggle] [--device ID] [--output ...] [--json]` | show the mute, or switch it |
| `corsair-headset --simulator ...` | the same on a simulated headset and audio system, always both (also `CORSAIR_HEADSET_SIMULATOR=1`, or `=multi`; `0`, `false`, `no` or `off` mean the real devices, any other value is refused) |
| `corsair-headset --version` | the version |

Exit codes: `0` done, `2` usage, `3` no device (or not the one asked for), `4` the headset does not answer (off or
out of range), `5` not supported here (the volume on Linux), `6` invalid value, `7` no audio output (or the system
refused).

**Linux**: a normal user may not open USB HID devices. Install the udev rule once, then replug the receiver:

```bash
sudo cp packaging/linux/70-corsair-headset.rules /etc/udev/rules.d/
sudo udevadm control --reload-rules && sudo udevadm trigger
```

### As a Python library

`src/corsair_headset/` works on its own (it needs `hidapi`, and `comtypes` on Windows; put `src` on the Python path):

```python
from corsair_headset import discover, open_device

for info in discover():  # every receiver and cabled headset
    print(info.id, info.name)  # 0a6b-p1a2b3c4d5e HS80 (receiver)
headset = open_device()  # the first one, or open_device(info.id)
battery = headset.read_battery()
print(battery.connected, battery.percent, battery.charge_text)  # True 76 discharging
print(headset.read_volume())  # Volume(level=45, muted=False)
headset.set_volume(30)  # the system's output volume; returns the volume read back
headset.toggle_mute()
```

## Troubleshooting

- The plugin writes a log to `%APPDATA%\HotSpot\StreamDock\plugins\com.unotakashi.corsairheadset.sdPlugin\logs\plugin.log`.
- "no Corsair headset receiver ... found": no supported receiver is plugged in. The volume still works with
  "Default output device" or a picked output.
- `OFF` while the headset is on: wait for the next read (30 s) or press a "read again" key; check that the headset
  is paired with this receiver.
- `NO OUTPUT` with "Headset (automatic)": the system has no output device of the headset (it may be disabled in the
  sound settings). Pick the output in the action's settings.

## Development

The code is organised in layers (Clean Architecture): a pure `domain` (frames, request rules, device table,
output matching), an `application` layer (use cases and ports, the shared monitors), `adapters` (HID, audio,
simulator, pictures, Stream Dock, command line) and composition roots that wire them; a test enforces the
dependency rule. Tests are organised the same way and run without hardware, with branch coverage (at least 90 %).

See [docs/development.md](docs/development.md): set-up with [uv](https://docs.astral.sh/uv/), the layer map, tests,
the built-in simulator (`CORSAIR_HEADSET_SIMULATOR=1`, or `=multi` for several devices), building the plugin and the
command line, and releasing. Contributions are welcome: [CONTRIBUTING.md](CONTRIBUTING.md). AI coding agents: read
[AGENTS.md](AGENTS.md).

## Credits

- The protocol facts follow [Sapd/HeadsetControl](https://github.com/Sapd/HeadsetControl) and
  [jurkovic-nikola/OpenLinkHub](https://github.com/jurkovic-nikola/OpenLinkHub) (both GPL-3.0; consulted only, no
  code copied).
- The plugin runtime is derived from the Python SDK of
  [MiraboxSpace/StreamDock-Plugin-SDK](https://github.com/MiraboxSpace/StreamDock-Plugin-SDK) (MIT).

See [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

## License

[MIT](LICENSE). This project is unofficial and not affiliated with or endorsed by Corsair or MiraBox. Corsair, iCUE
and Stream Dock are trademarks of their respective owners.
