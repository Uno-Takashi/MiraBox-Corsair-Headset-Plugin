# The protocol: the battery over HID, the volume from the operating system

This is what `src/corsair_headset/` speaks: the HID side (the frames in `domain/bragi.py`, the rules in
`domain/gate.py` and `domain/devices.py`, the wire in `adapters/hid/`) and the audio side (`domain/audio.py`,
`adapters/audio/`).

## Sources

The HID side follows what two GPL-3.0 projects document about Corsair's "Bragi" protocol. They were read for the
facts below; **no code was copied** (see [THIRD_PARTY_NOTICES.md](../THIRD_PARTY_NOTICES.md)):

- [Sapd/HeadsetControl](https://github.com/Sapd/HeadsetControl): `lib/devices/corsair_virtuoso_xt.hpp` (the frames,
  the status codes, and that the battery level and the charge state are read without switching to software mode)
  and `lib/devices/corsair_void_v2w.hpp` (the same GETs, `0x0F` and `0x10`, and the charge values).
- [jurkovic-nikola/OpenLinkHub](https://github.com/jurkovic-nikola/OpenLinkHub): `src/devices/headsetdongle`,
  `src/devices/hs80rgbW` and `src/devices/hs80rgbWU` (the HS80 RGB Wireless receiver `0x0A6B`, the HS80 on its
  cable `0x0A69`, which answers for itself on target `0x08`, and charge state 3 = full).

The code was first written for the author's own (private) Room-Controller plugin and is re-licensed here under MIT.

**Checked** below means read on a real HS80 RGB Wireless behind its receiver (`1B1C:0A6B`) on Windows 11, with
iCUE 5 running (receiver firmware 5.9.130, headset firmware 5.7.44).

## Devices

| USB id | Device | Targets asked | Status |
|---|---|---|---|
| `1B1C:0A6B` | HS80 RGB Wireless receiver | `0x09` (the headset, relayed) | *checked* |
| `1B1C:0A69` | HS80 RGB Wireless on its USB cable | `0x08` (itself), then `0x09` | per OpenLinkHub; untested |

Only these two product ids are opened, and only their vendor collection: interface 3, usage page `0xFF42`, usage
`0x0001` (Windows and macOS report the usage; the libusb backend of hidapi on Linux reports 0, and then interface 3
decides). The same interface has a second vendor collection (usage `0x0002`, events) and a consumer control
collection; neither is opened. Other Corsair receivers (Virtuoso XT `0x0A64`, Virtuoso SE `0x0A3E`, Void) use the
same frames according to HeadsetControl, but are not in the table because they are untested.

Discovery only lists the HID collections (hidapi's `enumerate`); it sends nothing. The receiver's product string
("CORSAIR HS80 RGB Wireless Gaming Receiver") gives the model shown on the pictures (`HS80`).

## Frames

Numbered reports of 64 bytes, the report ID included, written with hidapi's `write` and read with `read`:

| Byte | Request (report `0x02`) | Reply (report `0x01`) |
|---|---|---|
| 0 | `0x02` report ID | `0x01` report ID |
| 1 | target: `0x09` the headset behind the receiver, `0x08` the device itself | source: `0x01` relayed from the headset, `0x00` from the device itself |
| 2 | command: `0x02` GET | command echo |
| 3 | property | status: `0x00` ok, `0x05` no such property |
| 4..7 | 0 | value, u32 little endian |
| 8..63 | 0 | 0 |

### Properties read

| Property | Meaning | Values | Checked |
|---|---|---|---|
| `0x0F` | battery level | tenths of a percent, 0..1000 (`0x02F8` = 760 = 76 %) | yes |
| `0x10` | charge state | 1 charging, 2 discharging, 3 full (0 not charging) | yes (2) |

**Nothing else is ever sent.** `domain/gate.py` lets only these frames through (every frame passes
`request_verdict` in `Transport.write`, and the simulator refuses anything else): report `0x02`, a GET of `0x0F` or
`0x10`, on target `0x08` or `0x09`, nothing after the property. In particular, no SET (`0x01`) of anything, and the
hardware / software mode (property `0x03`) is never touched: iCUE and OpenLinkHub switch the headset to software
mode before they change the lighting, and this project never does.

### Reading with iCUE running

Every program that has the receiver open sees every reply, and a reply does not say which property it answers.
iCUE talks to the headset all the time (lighting frames, command `0x06`, many per second, and its own GETs). So:

1. Before a request, the replies still queued are read away (`read` with a 1 ms timeout; a timeout of 0 blocks in
   hidapi), at most 64.
2. After the request, replies are read until one answers a GET from the expected source; others are skipped.
3. A value counts only when two reads in a row agree, and only when it can be an answer to that property (a level
   above 1000 or a charge state above 3 was meant for another request). An error status is read again the same
   way: a single one may be the answer to iCUE's own GET, so it only counts (no such property, or another error)
   when the same error comes twice in a row. At most four reads per property.
4. One request at a time per process (a process-wide lock).

The headset answered in 0.15 to 0.25 s here with iCUE busy; the library waits up to 1 s for each answer.

### A headset that is off

A headset that is switched off, asleep or out of range does not answer at all: the GET on `0x09` times out. The
reading then says `connected=False`; it costs one request and one timeout. The plugin shows "OFF" next to the
battery, the command line `off or out of range` (exit code 4). The receiver itself, asked on `0x08`, answers
"no such property" (it has no battery); for the HS80 on its cable, `0x08` is the headset and `0x09` is silent.

The plugin reads the battery every 30 seconds while a key or knob shows it.

## The volume

The volume shown and changed is the operating system's output volume and mute of the headset's audio device: the
headset's own volume wheel changes the same setting. Nothing is written to the headset for it.

### Which output

- **Headset (automatic)**: the output whose hardware id carries the USB ids of the device the action follows
  (`VID_1B1C&PID_0A6B` on Windows, `1B1C:0A6B` in a macOS model UID); with no receiver found, any device of the table.
  When no output has the ids, the name decides ("CORSAIR" and the model). The default output comes first. With two
  identical receivers, both outputs match: the default one (or the first) is taken.
- **Default output device**: the system's default output.
- **One output**: by its id (from the property inspector's list or `corsair-headset outputs`).

### Windows: Core Audio

`adapters/audio/windows_api.py` declares the COM interfaces statically with comtypes (no type-library generation, so
the frozen binaries need nothing more): `IMMDeviceEnumerator` (`EnumAudioEndpoints(eRender, DEVICE_STATE_ACTIVE)`,
`GetDefaultAudioEndpoint(eRender, eMultimedia)`, `GetDevice`), `IMMDevice` (`GetId`, `OpenPropertyStore`, `Activate`),
`IPropertyStore` and `IAudioEndpointVolume` (`GetMasterVolumeLevelScalar`, `GetMute`, `SetMasterVolumeLevelScalar`,
`SetMute`). Every COM call runs on one worker thread (multithreaded apartment). Tested on Windows 11 with the HS80
behind its receiver, from the Stream Dock knob with the user present: reading, setting the level, muting and
unmuting, and following the headset's own volume wheel.

| Property key | Meaning | Checked |
|---|---|---|
| `{A45C254E-DF1C-4EFD-8020-67D146A850E0},14` | `PKEY_Device_FriendlyName`: "Headset Earphone (CORSAIR HS80 RGB Wireless Gaming Headset)" (localised: "ヘッドセット イヤフォン (...)" on Japanese Windows) | yes |
| `{B3F8FA53-0004-438E-9003-51A46E139BFC},2` | the audio device's instance path, `{1}.USB\VID_1B1C&PID_0A6B&MI_00\6&28E18D9&1&0000`; not in the SDK headers, set on every endpoint of Windows 10 and 11 | yes |

The volume scalar (0.0..1.0) is shown in whole percent, as Windows' own volume UI does (`round(scalar * 100)`).

### macOS: CoreAudio

`adapters/audio/macos.py` calls CoreAudio through ctypes: the devices of the system object (`dev#`) with output
streams (`stm#` on the output scope), named by `lnam`, identified by their UID (`uid `), with the model UID (`muid`,
which carries the USB vendor and product ids) as the hardware id; the default output (`dOut`); the volume scalar
(`volm`) and the mute (`mute`) of the main element on the output scope, or of channels 1 and 2 when the device has
them per channel (read: the mean; set: both). **Not yet tested on a Mac**: it follows Apple's headers and is
unit-tested with a fake CoreAudio library.

### Linux

The command line reads the battery; the volume is reported as not supported (exit code 5).

## Untested on hardware

The HS80 on its USB cable (`0x0A69`), two receivers at once, macOS (the HID side and CoreAudio), and Linux (the HID
side through hidapi's libusb backend). Reports are welcome (see CONTRIBUTING.md).
