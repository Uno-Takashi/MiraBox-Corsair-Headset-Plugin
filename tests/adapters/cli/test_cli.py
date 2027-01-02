"""The command line (adapters/cli/app.py), in-process on the simulator, and once as a subprocess."""

import io
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from corsair_headset._version import VERSION
from corsair_headset.adapters.cli import app
from corsair_headset.adapters.simulator import SimulatedBus, multi_audio, multi_bus, single_audio
from corsair_headset.domain.errors import (
    AudioUnavailable,
    BadReply,
    HeadsetError,
    InvalidValue,
    NoReceiver,
    NotSupported,
)

ROOT = Path(__file__).resolve().parents[3]
HS_OUT = "{0.0.0.00000000}.{sim-hs80-1}"


def cli(*argv, bus=None, audio=None):
    out, err = io.StringIO(), io.StringIO()
    bus = bus if bus is not None else SimulatedBus.single()
    audio = audio if audio is not None else single_audio()
    code = app.main(list(argv), out, err, backend=bus, audio=audio)
    return code, out.getvalue(), err.getvalue()


def test_list():
    code, out, _ = cli("list")
    assert code == 0 and out == "0a6b-sSIM0A6B0001  HS80 (receiver)\n"
    code, out, _ = cli("list", "--json", bus=multi_bus())
    assert code == 0 and [d["connection"] for d in json.loads(out)] == ["receiver", "receiver", "cable"]
    code, out, _ = cli("list", bus=SimulatedBus())
    assert code == app.EXIT_NO_DEVICE and "no Corsair headset receiver" in out
    code, out, _ = cli("list", "--json", bus=SimulatedBus())
    assert code == app.EXIT_NO_DEVICE and json.loads(out) == []  # the same exit code as the plain list


def test_outputs():
    code, out, _ = cli("outputs")
    assert code == 0 and out.splitlines()[1].endswith("[default, headset]") and "[" not in out.splitlines()[0]
    code, out, _ = cli("outputs", "--json", bus=multi_bus(), audio=multi_audio())
    listed = json.loads(out)
    assert [(o["default"], o["headset"]) for o in listed] == [(True, False), (False, True), (False, False)]
    cable = app.HidGateway(multi_bus()).discover()[2]
    code, out, _ = cli("outputs", "--json", "--device", cable.id, bus=multi_bus(), audio=multi_audio())
    assert [o["headset"] for o in json.loads(out)] == [False, False, True]  # the cable's own output
    code, out, _ = cli("outputs", "--json", bus=SimulatedBus())  # no receiver: any headset's output
    assert code == 0 and [o["headset"] for o in json.loads(out)] == [False, True]


def test_status():
    code, out, _ = cli("status")
    assert code == 0
    assert out.splitlines() == [
        "HS80 (receiver)  0a6b-sSIM0A6B0001",
        "  battery  76 % (discharging)",
        "  volume   45 %",
        "  mute     off",
        "  output   Headset Earphone (CORSAIR HS80 RGB Wireless Gaming Headset)",
    ]
    code, out, _ = cli("status", "--json")
    s = json.loads(out)
    assert s["battery"]["percent"] == 76 and s["volume"] == 45 and s["muted"] is False
    assert s["device"]["model"] == "HS80" and s["output"]["id"] == HS_OUT and s["battery_error"] is None


def test_status_of_a_headset_that_is_off_or_missing():
    bus = multi_bus()
    second = app.HidGateway(bus).discover()[1]
    code, out, _ = cli("status", "--device", second.id, bus=bus, audio=multi_audio())
    assert code == app.EXIT_NO_ANSWER and "off or out of range" in out
    code, out, _ = cli("status", "--json", bus=SimulatedBus())
    s = json.loads(out)
    assert code == app.EXIT_NO_DEVICE and s["device"] is None and "no Corsair" in s["battery_error"]
    assert s["volume"] == 45  # any headset's output is still found
    code, out, _ = cli("status", "--device", "0a69-sNOPE")
    assert code == app.EXIT_NO_DEVICE and out.startswith("no device")


def test_status_without_a_volume():
    audio = single_audio()
    audio.unsupported = True
    code, out, _ = cli("status", audio=audio)
    assert code == 0 and "not available" in out.splitlines()[-1] or "no volume control" in out
    code, out, _ = cli("status", "--output", "gone")
    assert code == app.EXIT_NO_OUTPUT and "output gone is not there" in out


def test_volume():
    audio = single_audio()
    assert cli("volume", audio=audio)[1] == "volume: 45 %\n"
    assert cli("volume", "30", audio=audio)[1] == "volume: 30 %\n"
    assert cli("volume", "+5", audio=audio)[1] == "volume: 35 %\n"
    assert cli("volume", "-40", audio=audio)[1] == "volume: 0 %\n"
    assert cli("volume", "80%", audio=audio)[1] == "volume: 80 %\n"
    code, out, _ = cli("volume", "--json", "--output", "default", audio=audio)
    assert json.loads(out) == {
        "output": {"id": HS_OUT, "name": audio.devices[1].name, "default": True},
        "volume": 80,
        "muted": False,
    }
    audio.devices[1].muted = True
    assert cli("volume", audio=audio)[1] == "volume: 80 % (muted)\n"


def test_volume_refused():
    code, _, err = cli("volume", "101")
    assert code == app.EXIT_INVALID and "invalid value: volume 101 is not 0..100" in err
    code, _, err = cli("volume", "loud")
    assert code == app.EXIT_INVALID
    code, _, err = cli("volume", "--device", "0a69-sNOPE")
    assert code == app.EXIT_NO_DEVICE and "not connected" in err


def test_mute():
    audio = single_audio()
    assert cli("mute", audio=audio)[1] == "mute: off\n"
    assert cli("mute", "on", audio=audio)[1] == "mute: on\n"
    assert cli("mute", "toggle", audio=audio)[1] == "mute: off\n"
    assert json.loads(cli("mute", "yes", "--json", audio=audio)[1])["muted"] is True
    assert cli("mute", "0", audio=audio)[1] == "mute: off\n"
    assert cli("mute", "loud")[0] == app.EXIT_INVALID


def test_the_output_follows_the_device_asked_for():
    bus, audio = multi_bus(), multi_audio()
    cable = app.HidGateway(bus).discover()[2]
    code, out, _ = cli("volume", "--device", cable.id, "--json", bus=bus, audio=audio)
    assert json.loads(out)["volume"] == 30 and json.loads(out)["muted"] is True


def test_volume_without_a_receiver_or_on_linux():
    class Unlisted:
        def enumerate(self):
            raise OSError("no access")

        def open(self, path):  # pragma: no cover - never opened
            raise OSError

    code, out, _ = cli("volume", bus=Unlisted())
    assert code == 0 and out == "volume: 45 %\n"
    audio = single_audio()
    audio.unsupported = True
    code, _, err = cli("volume", audio=audio)
    assert code == app.EXIT_NOT_SUPPORTED and err.startswith("corsair-headset: not supported:")


def test_exit_codes():
    assert app.exit_code(NoReceiver("x")) == 3
    assert app.exit_code(BadReply("x")) == 4
    assert app.exit_code(InvalidValue("x")) == 6
    assert app.exit_code(NotSupported("x")) == 5
    assert app.exit_code(AudioUnavailable("x")) == 7
    assert app.exit_code(HeadsetError("x")) == 1
    audio = single_audio()
    audio.fail = AudioUnavailable("refused")
    code, _, err = cli("mute", "on", audio=audio)
    assert code == app.EXIT_NO_OUTPUT and "refused" in err


def test_parsers():
    assert app.output_setting(" Auto ") == "" and app.output_setting("DEFAULT") == "default"
    assert app.output_setting("{id}") == "{id}"
    with pytest.raises(HeadsetError, match="no volume to change from"):
        app.parse_level("+5")


def test_usage_and_version(capsys):
    with pytest.raises(SystemExit) as e:
        app.main(["--version"])
    assert e.value.code == 0 and f"corsair-headset {VERSION}" in capsys.readouterr().out
    with pytest.raises(SystemExit) as e:
        app.main(["nothing"])
    assert e.value.code == app.EXIT_USAGE


def test_the_simulator_flag_and_the_entry_point(monkeypatch, capsys):
    monkeypatch.delenv("CORSAIR_HEADSET_SIMULATOR", raising=False)
    monkeypatch.setattr(sys, "argv", ["corsair-headset", "--simulator", "list"])
    with pytest.raises(SystemExit) as e:
        app.run()
    assert e.value.code == 0 and "HS80 (receiver)" in capsys.readouterr().out


def test_the_environment_chooses_the_simulator(monkeypatch):
    monkeypatch.setenv("CORSAIR_HEADSET_SIMULATOR", "multi")
    out = io.StringIO()
    assert app.main(["list"], out, io.StringIO()) == 0 and len(out.getvalue().splitlines()) == 3


def test_simulator_always_simulates_the_audio_too(monkeypatch):
    """An exported CORSAIR_HEADSET_SIMULATOR=hid-only must not let `--simulator volume 30` change the real volume."""
    from corsair_headset import library

    def real_audio(platform=None):
        raise AssertionError("the real audio system was used")

    monkeypatch.setattr(library, "system_audio", real_audio)
    for exported in ("hid-only", "multi", "0", "anything"):
        monkeypatch.setenv("CORSAIR_HEADSET_SIMULATOR", exported)
        out = io.StringIO()
        assert app.main(["--simulator", "volume"], out, io.StringIO()) == 0
        assert out.getvalue().startswith("volume: ")


def test_the_entry_point_on_a_plain_stream(monkeypatch):
    monkeypatch.setenv("CORSAIR_HEADSET_SIMULATOR", "1")
    stream = io.StringIO()  # no reconfigure()
    monkeypatch.setattr(sys, "stdout", stream)
    monkeypatch.setattr(sys, "argv", ["corsair-headset", "volume"])
    with pytest.raises(SystemExit) as e:
        app.run()
    assert e.value.code == 0 and stream.getvalue() == "volume: 45 %\n"


def test_as_a_subprocess():
    env = {**os.environ, "CORSAIR_HEADSET_SIMULATOR": "multi"}
    result = subprocess.run(
        [sys.executable, "cli.py", "status", "--json"], cwd=ROOT, env=env, capture_output=True, text=True, timeout=60
    )
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["battery"]["percent"] == 76


def test_an_unknown_simulator_value_is_a_usage_error(monkeypatch):
    monkeypatch.setenv("CORSAIR_HEADSET_SIMULATOR", "mutli")
    err = io.StringIO()
    assert app.main(["status"], io.StringIO(), err) == app.EXIT_USAGE
    assert "CORSAIR_HEADSET_SIMULATOR" in err.getvalue() and "mutli" in err.getvalue()
