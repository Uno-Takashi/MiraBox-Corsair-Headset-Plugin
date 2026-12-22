"""The composition roots: the library facade (corsair_headset, library) and the plugin (corsair_headset.main)."""

import threading

import corsair_headset
from corsair_headset import library
from corsair_headset import main as plugin_main
from corsair_headset.adapters.audio.unsupported import UnsupportedAudio
from corsair_headset.adapters.hid.gateway import HidapiBackend, HidGateway
from corsair_headset.adapters.simulator import SimulatedAudio, SimulatedBus, shared_audio, shared_bus, single_audio
from corsair_headset.adapters.streamdock.runtime.plugin import Plugin
from corsair_headset.domain.audio import Volume


def test_the_public_api():
    for name in ("discover", "open_device", "outputs", "Headset", "Battery", "Volume", "NoReceiver", "DEVICES"):
        assert name in corsair_headset.__all__ and hasattr(corsair_headset, name)
    bus, audio = SimulatedBus.single(), single_audio()
    [info] = corsair_headset.discover(bus)
    headset = corsair_headset.open_device(info.id, bus, audio)
    assert isinstance(headset, corsair_headset.Headset) and isinstance(headset.gateway, HidGateway)
    assert headset.read_battery().percent == 76 and headset.read_volume() == Volume(45, False)
    assert [e.is_default for e in corsair_headset.outputs(audio)] == [False, True]


def test_the_backend_and_audio_choice():
    assert isinstance(library.default_backend({}), HidapiBackend)
    assert library.default_backend({library.SIMULATOR_ENV: "multi"}) is shared_bus("multi")
    assert library.default_audio({library.SIMULATOR_ENV: "1"}) is shared_audio("1")
    assert isinstance(library.default_audio({}, "linux"), UnsupportedAudio)
    assert isinstance(library.default_audio({library.SIMULATOR_ENV: "hid-only"}, "linux"), UnsupportedAudio)
    assert library.default_backend({library.SIMULATOR_ENV: "hid-only"}) is shared_bus("1")


def test_only_known_scenario_names_turn_the_simulator_on():
    for off in ("", "0", "false", "no", "off", " OFF "):
        assert isinstance(library.default_backend({library.SIMULATOR_ENV: off}), HidapiBackend), off
        assert isinstance(library.default_audio({library.SIMULATOR_ENV: off}, "linux"), UnsupportedAudio), off
    for on in ("1", "multi", " Multi "):
        assert isinstance(library.default_backend({library.SIMULATOR_ENV: on}), SimulatedBus), on
        assert isinstance(library.default_audio({library.SIMULATOR_ENV: on}, "linux"), SimulatedAudio), on


def test_the_defaults_come_from_the_environment(monkeypatch):
    monkeypatch.setenv(library.SIMULATOR_ENV, "1")
    assert isinstance(library.gateway().backend, SimulatedBus)
    assert isinstance(library.default_audio(), SimulatedAudio)
    assert library.open_device().model == "HS80"
    assert library.outputs()[1].is_default


def test_build_plugin_wires_the_registry_into_the_actions():
    bus, audio = SimulatedBus.single(), single_audio()
    plugin = plugin_main.build_plugin(0, "uuid", "registerPlugin", backend=bus, audio=audio, connect=False)
    assert isinstance(plugin, Plugin)
    action = plugin._create_action("com.unotakashi.corsairheadset.knob", "k", {}, plugin)
    assert action.registry.gateway.backend is bus and action.registry.audio is audio
    assert plugin._create_action("com.unotakashi.corsairheadset.nope", "x", {}, plugin) is None


def test_parse_args():
    args = plugin_main.parse_args(["-port", "1", "-pluginUUID", "u", "-registerEvent", "r", "-info", "{}"])
    assert (args.port, args.pluginUUID, args.registerEvent) == (1, "u", "r")


def test_main_runs_until_the_connection_closes(monkeypatch):
    built = []

    class FakePlugin:
        stopped = threading.Event()

    FakePlugin.stopped.set()  # Stream Dock closes the connection at once

    def fake_build(port, uuid, event, backend=None, audio=None, connect=True):
        built.append((port, uuid, event))
        return FakePlugin()

    monkeypatch.setattr(plugin_main, "build_plugin", fake_build)
    plugin_main.main(["-port", "5", "-pluginUUID", "u", "-registerEvent", "r", "-info", "{}"], startup_delay=0)
    assert built == [(5, "u", "r")]


def test_main_ends_when_the_connection_is_refused_before_it_is_watched(monkeypatch):
    """Stream Dock refuses (or drops) the connection before main() could set a close handler."""
    import websocket

    monkeypatch.setattr(websocket.WebSocketApp, "run_forever", lambda self: None)
    monkeypatch.setenv("CORSAIR_HEADSET_SIMULATOR", "1")
    t = threading.Thread(
        target=plugin_main.main,
        args=(["-port", "1", "-pluginUUID", "u", "-registerEvent", "r", "-info", "{}"],),
        kwargs={"startup_delay": 0},
        daemon=True,
    )
    t.start()
    t.join(5)
    assert not t.is_alive()


def test_an_unknown_simulator_value_is_refused_rather_than_using_the_real_hardware():
    import pytest

    for typo in ("true", "mutli", "hid_only", "yes"):
        with pytest.raises(library.SimulatorSetting, match=typo):
            library.default_backend({library.SIMULATOR_ENV: typo})
        with pytest.raises(library.SimulatorSetting):
            library.default_audio({library.SIMULATOR_ENV: typo}, "linux")


def test_the_plugin_refuses_to_start_with_an_unknown_simulator_value(monkeypatch):
    import pytest

    errors = []
    monkeypatch.setenv("CORSAIR_HEADSET_SIMULATOR", "mutli")
    monkeypatch.setattr(plugin_main.Logger, "error", classmethod(lambda cls, m: errors.append(m)))
    monkeypatch.setattr(plugin_main, "Plugin", lambda *a, **k: pytest.fail("connected anyway"))
    with pytest.raises(SystemExit) as e:
        plugin_main.main(["-port", "1", "-pluginUUID", "u", "-registerEvent", "r", "-info", "{}"], startup_delay=0)
    assert e.value.code == 2 and "mutli" in errors[0]
