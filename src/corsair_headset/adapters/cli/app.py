"""`corsair-headset`: the command line. A second composition root: the same use cases as the plugin, wired to the
HID gateway over hidapi and the system's audio (or the simulator with --simulator / CORSAIR_HEADSET_SIMULATOR).

    corsair-headset list [--json]
    corsair-headset outputs [--device ID] [--json]
    corsair-headset status [--device ID] [--output auto|default|ID] [--json]
    corsair-headset volume [LEVEL | +N | -N] [--device ID] [--output ...] [--json]
    corsair-headset mute [on | off | toggle] [--device ID] [--output ...] [--json]
    corsair-headset --simulator ...           try it without a headset (CORSAIR_HEADSET_SIMULATOR=multi: several)
    corsair-headset --version

Exit codes: 0 done, 1 unexpected error, 2 usage, 3 no device, 4 the headset does not answer, 5 not supported here,
6 invalid value, 7 no audio output (or the audio system refused).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from collections.abc import Sequence
from typing import Any, TextIO

from ..._version import VERSION
from ...application import use_cases
from ...application.ports import AudioGateway
from ...domain.audio import AUTO, DEFAULT, LEVEL_MAX, LEVEL_MIN, Endpoint, Volume
from ...domain.battery import Battery
from ...domain.devices import DeviceInfo
from ...domain.errors import (
    AudioUnavailable,
    BadReply,
    HeadsetError,
    InvalidValue,
    NoReceiver,
    NotSupported,
)
from ..hid.gateway import HidBackend, HidGateway

PROG = "corsair-headset"
EXIT_ERROR, EXIT_USAGE, EXIT_NO_DEVICE, EXIT_NO_ANSWER, EXIT_NOT_SUPPORTED, EXIT_INVALID, EXIT_NO_OUTPUT = range(1, 8)


def exit_code(error: HeadsetError) -> int:
    if isinstance(error, NoReceiver):
        return EXIT_NO_DEVICE
    if isinstance(error, BadReply):
        return EXIT_NO_ANSWER
    if isinstance(error, NotSupported):
        return EXIT_NOT_SUPPORTED
    if isinstance(error, InvalidValue):
        return EXIT_INVALID
    if isinstance(error, AudioUnavailable):
        return EXIT_NO_OUTPUT
    return EXIT_ERROR


# --- parsing values ---------------------------------------------------------------------------------------


def output_setting(text: str) -> str:
    """--output: "auto" (the headset's output), "default", or an output id from `outputs`."""
    t = text.strip()
    return AUTO if t.lower() in ("", "auto") else DEFAULT if t.lower() == "default" else t


def parse_level(text: str, current: int | None = None) -> int:
    """ "45", "45%", or "+5" / "-5" from `current` (clamped to 0..100)."""
    t = text.strip().replace(" ", "").removesuffix("%")
    if not re.fullmatch(r"[+-]?\d+", t):
        raise InvalidValue(f"{text!r}: a volume 0..100, or +N / -N")
    if t[0] in "+-":
        if current is None:
            raise InvalidValue(f"{text!r}: no volume to change from")
        return min(max(current + int(t), LEVEL_MIN), LEVEL_MAX)
    level = int(t)
    if not LEVEL_MIN <= level <= LEVEL_MAX:
        raise InvalidValue(f"volume {level} is not 0..100")
    return level


def parse_mute(text: str) -> bool | None:
    """True (on), False (off) or None (toggle)."""
    t = text.strip().lower()
    if t in ("on", "1", "true", "yes"):
        return True
    if t in ("off", "0", "false", "no"):
        return False
    if t == "toggle":
        return None
    raise InvalidValue(f"{text!r}: on, off or toggle")


# --- formatting -------------------------------------------------------------------------------------------


def battery_text(battery: Battery) -> str:
    if not battery.connected:
        return "off or out of range (the headset does not answer)"
    if battery.percent is None:  # pragma: no cover - a connected reading always has a level
        return "unknown"
    return f"{battery.percent} % ({battery.charge_text})"


def device_json(d: DeviceInfo | None) -> dict[str, Any] | None:
    if d is None:
        return None
    return {"id": d.id, "name": d.name, "model": d.model, "connection": d.connection, "pid": d.pid}


def battery_json(b: Battery | None) -> dict[str, Any] | None:
    if b is None:
        return None
    return {
        "connected": b.connected,
        "percent": b.percent,
        "level": b.level,
        "charge_state": b.charge_state,
        "charge": b.charge_text,
        "charging": b.charging,
    }


def output_json(e: Endpoint | None) -> dict[str, Any] | None:
    return None if e is None else {"id": e.id, "name": e.name, "default": e.is_default}


def volume_json(e: Endpoint, v: Volume) -> dict[str, Any]:
    return {"output": output_json(e), "volume": v.level, "muted": v.muted}


def status_code(s: use_cases.Status) -> int:
    """0 when the battery and the volume were read (or there is no volume on this system)."""
    if s.battery_error is not None:
        return exit_code(s.battery_error)
    if s.battery is not None and not s.battery.connected:
        return EXIT_NO_ANSWER
    if s.volume_error is not None and not isinstance(s.volume_error, NotSupported):
        return exit_code(s.volume_error)
    return 0


def status_lines(s: use_cases.Status) -> list[str]:
    head = f"{s.device.name}  {s.device.id}" if s.device else "no device"
    rows = [("battery", battery_text(s.battery) if s.battery else str(s.battery_error))]
    if s.volume is not None and s.endpoint is not None:
        rows += [("volume", f"{s.volume.level} %"), ("mute", "on" if s.volume.muted else "off")]
        rows.append(("output", s.endpoint.name))
    else:
        rows.append(("volume", str(s.volume_error)))
    return [head] + [f"  {k:<8} {v}" for k, v in rows]


def status_json(s: use_cases.Status) -> dict[str, Any]:
    return {
        "device": device_json(s.device),
        "battery": battery_json(s.battery),
        "battery_error": None if s.battery_error is None else str(s.battery_error),
        "output": output_json(s.endpoint),
        "volume": s.volume.level if s.volume else None,
        "muted": s.volume.muted if s.volume else None,
        "volume_error": None if s.volume_error is None else str(s.volume_error),
    }


# --- commands ---------------------------------------------------------------------------------------------


def _device_for_audio(gateway: HidGateway, args: argparse.Namespace) -> DeviceInfo | None:
    """The device whose output "auto" picks: the one asked for (it must be there), else the first one, if any."""
    if args.device:
        return use_cases.find_device(gateway, args.device)
    try:
        devices = gateway.discover()
    except NoReceiver:
        return None
    return devices[0] if devices else None


def cmd_list(gateway: HidGateway, audio: AudioGateway, args: argparse.Namespace, out: TextIO) -> int:
    devices = use_cases.list_devices(gateway)
    if args.json:
        listed = [{"id": d.id, "name": d.name, "connection": d.connection, "pid": d.pid} for d in devices]
        print(json.dumps(listed, indent=2), file=out)
        return 0 if devices else EXIT_NO_DEVICE
    if not devices:
        print(use_cases.NO_DEVICE, file=out)
        return EXIT_NO_DEVICE
    for d in devices:
        print(f"{d.id}  {d.name}", file=out)
    return 0


def cmd_outputs(gateway: HidGateway, audio: AudioGateway, args: argparse.Namespace, out: TextIO) -> int:
    outputs = use_cases.list_outputs(audio, _device_for_audio(gateway, args))
    if args.json:
        listed = [{"id": o.id, "name": o.name, "default": o.is_default, "headset": o.headset} for o in outputs]
        print(json.dumps(listed, indent=2), file=out)
        return 0
    for o in outputs:
        marks = ", ".join(m for m, on in (("default", o.is_default), ("headset", o.headset)) if on)
        print(f"{o.id}  {o.name}" + (f"  [{marks}]" if marks else ""), file=out)
    return 0


def cmd_status(gateway: HidGateway, audio: AudioGateway, args: argparse.Namespace, out: TextIO) -> int:
    s = use_cases.read_status(gateway, audio, args.device, output_setting(args.output))
    if args.json:
        print(json.dumps(status_json(s), indent=2), file=out)
    else:
        print("\n".join(status_lines(s)), file=out)
    return status_code(s)


def cmd_volume(gateway: HidGateway, audio: AudioGateway, args: argparse.Namespace, out: TextIO) -> int:
    device, setting = _device_for_audio(gateway, args), output_setting(args.output)
    reading = use_cases.read_volume(audio, setting, device)
    if args.level is not None:
        level = parse_level(args.level, reading.volume.level)
        reading = use_cases.set_volume(audio, level, setting, device)
    if args.json:
        print(json.dumps(volume_json(reading.endpoint, reading.volume), indent=2), file=out)
    else:
        print(f"volume: {reading.volume.level} %" + (" (muted)" if reading.volume.muted else ""), file=out)
    return 0


def cmd_mute(gateway: HidGateway, audio: AudioGateway, args: argparse.Namespace, out: TextIO) -> int:
    device, setting = _device_for_audio(gateway, args), output_setting(args.output)
    if args.state is None:
        reading = use_cases.read_volume(audio, setting, device)
    else:
        reading = use_cases.set_mute(audio, parse_mute(args.state), setting, device)
    if args.json:
        print(json.dumps(volume_json(reading.endpoint, reading.volume), indent=2), file=out)
    else:
        print(f"mute: {'on' if reading.volume.muted else 'off'}", file=out)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog=PROG,
        description="Read the battery of Corsair wireless headsets (over their USB receiver) and read or change the "
        "volume of their audio output.",
        epilog="exit codes: 0 done, 2 usage, 3 no device, 4 no answer from the headset, 5 not supported here, "
        "6 invalid value, 7 no audio output",
    )
    parser.add_argument("--version", action="version", version=f"{PROG} {VERSION}")
    parser.add_argument(
        "--simulator",
        action="store_true",
        help="simulated devices and audio instead of the real ones, always both (CORSAIR_HEADSET_SIMULATOR=multi for "
        "several devices)",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    def common(p: argparse.ArgumentParser, output: bool = True) -> None:
        p.add_argument("--device", default="", help="a device id from `list` (default: the first device)")
        if output:
            p.add_argument(
                "--output",
                default="auto",
                help="auto (the headset's own output, default), default (the system's default output), or an id "
                "from `outputs`",
            )
        p.add_argument("--json", action="store_true", help="machine-readable output")

    p = sub.add_parser("list", help="the connected receivers and cabled headsets")
    p.add_argument("--json", action="store_true", help="machine-readable output")
    p.set_defaults(run=cmd_list)

    p = sub.add_parser("outputs", help="the audio output devices (the headset's marked)")
    common(p, output=False)
    p.set_defaults(run=cmd_outputs)

    p = sub.add_parser("status", help="battery, charge state, volume, mute and output of one headset")
    common(p)
    p.set_defaults(run=cmd_status)

    p = sub.add_parser("volume", help="show the volume, or set it (0..100, +N, -N)")
    p.add_argument("level", nargs="?", help="0..100, or +N / -N to change it")
    common(p)
    p.set_defaults(run=cmd_volume)

    p = sub.add_parser("mute", help="show the mute, or switch it (on, off, toggle)")
    p.add_argument("state", nargs="?", help="on, off or toggle")
    common(p)
    p.set_defaults(run=cmd_mute)
    return parser


def _error(err: TextIO, message: str, code: int) -> int:
    print(f"{PROG}: {message}", file=err)
    return code


def main(
    argv: Sequence[str] | None = None,
    out: TextIO | None = None,
    err: TextIO | None = None,
    backend: HidBackend | None = None,
    audio: AudioGateway | None = None,
) -> int:
    """Run the command line; returns the exit code (see the module docstring)."""
    out, err = out or sys.stdout, err or sys.stderr
    args = build_parser().parse_args(argv)
    if backend is None or audio is None:
        from ...library import SIMULATOR_ENV, SimulatorSetting, default_audio, default_backend

        environ = dict(os.environ)
        if args.simulator and environ.get(SIMULATOR_ENV, "").strip().lower() != "multi":
            environ[SIMULATOR_ENV] = "1"  # fully simulated, whatever was exported (never "hid-only": real audio)
        try:
            backend = backend or default_backend(environ)
            audio = audio or default_audio(environ)
        except SimulatorSetting as e:
            return _error(err, str(e), EXIT_USAGE)
    try:
        return args.run(HidGateway(backend), audio, args, out)
    except NoReceiver as e:
        return _error(err, f"{e}", EXIT_NO_DEVICE)
    except HeadsetError as e:
        prefix = {EXIT_NOT_SUPPORTED: "not supported: ", EXIT_INVALID: "invalid value: "}.get(exit_code(e), "")
        return _error(err, f"{prefix}{e}", exit_code(e))


def run() -> None:
    """Console entry point."""
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")  # output names in any language on any console
    sys.exit(main())
