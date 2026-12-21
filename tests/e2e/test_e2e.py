"""End to end: the real plugin process (main.py) against a fake MiraBox Stream Dock.

`scenario` runs on the simulated receiver and audio system (CORSAIR_HEADSET_SIMULATOR=1): it turns the knob, presses
it and the keys, and asks for the property inspector's lists. `audio_check` runs on the simulated receiver with the
real audio system (=hid-only) and only reads: it shows that the audio binding loads and answers (on Linux it answers
that the volume is not supported). scripts/exe_smoke.py runs both against the packaged CorsairHeadset.exe.
"""

from __future__ import annotations

import asyncio
import json
import os
import subprocess
import sys
from pathlib import Path

import websockets

ROOT = Path(__file__).resolve().parents[2]
PREFIX = "com.unotakashi.corsairheadset."
BINDING_MISSING = "audio binding missing"


def plugin_command(port: int) -> list[str]:
    """How to start the plugin; exe_smoke.py replaces this to start the exe instead."""
    return [
        sys.executable,
        "main.py",
        "-port",
        str(port),
        "-pluginUUID",
        "plugin-uuid",
        "-registerEvent",
        "registerPlugin",
        "-info",
        "{}",
    ]


class FakeStreamDock:
    """The WebSocket server side of Stream Dock, for one plugin process."""

    def __init__(self):
        self.received: asyncio.Queue = asyncio.Queue()
        self.connected = asyncio.Event()
        self.ws = None
        self.register = None

    async def handler(self, ws):
        self.ws = ws
        self.register = json.loads(await ws.recv())
        self.connected.set()
        async for message in ws:
            await self.received.put(json.loads(message))

    async def send(self, event, action, context, payload):
        message = {"event": event, "action": PREFIX + action, "context": context, "payload": payload}
        await self.ws.send(json.dumps(message))

    async def expect(self, predicate, timeout=15):
        async with asyncio.timeout(timeout):
            while True:
                message = await self.received.get()
                if predicate(message):
                    return message

    def image(self, context):
        return lambda m: m["event"] == "setImage" and m.get("context") == context

    def answer(self, context, key):
        return lambda m: m["event"] == "sendToPropertyInspector" and m.get("context") == context and key in m["payload"]


async def run_plugin(command, cwd: Path, simulator: str, steps) -> None:
    dock = FakeStreamDock()
    async with websockets.serve(dock.handler, "127.0.0.1", 0) as server:
        port = server.sockets[0].getsockname()[1]
        env = {**os.environ, "CORSAIR_HEADSET_SIMULATOR": simulator}
        proc = subprocess.Popen(command(port), cwd=cwd, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            async with asyncio.timeout(30):
                await dock.connected.wait()
            assert dock.register == {"event": "registerPlugin", "uuid": "plugin-uuid"}
            await steps(dock)
        finally:
            if dock.ws is not None:
                await dock.ws.close()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()


async def simulated_steps(dock: FakeStreamDock) -> None:
    await dock.send("willAppear", "knob", "k", {"settings": {}, "controller": "Knob"})
    await dock.expect(dock.image("k"))  # the picture before or after the first reading
    await dock.send("willAppear", "key", "y", {"settings": {"press": "mute"}, "controller": "Keypad"})
    await dock.expect(dock.image("y"))
    await asyncio.sleep(0.5)

    # turn the knob: the simulated output goes from 45 to 46 %; press it: muted; press the key: unmuted
    await dock.send("dialRotate", "knob", "k", {"ticks": 1})
    await dock.expect(dock.image("k"))
    await asyncio.sleep(0.5)
    await dock.send("dialUp", "knob", "k", {})
    await dock.expect(dock.image("k"))
    await asyncio.sleep(0.5)
    await dock.send("keyUp", "key", "y", {"settings": {"press": "mute"}})
    await dock.expect(dock.image("y"))

    # the property inspector asks for its lists
    await dock.send("sendToPlugin", "knob", "k", {"request": "listDevices"})
    listed = await dock.expect(dock.answer("k", "devices"))
    assert [d["name"] for d in listed["payload"]["devices"]] == ["HS80 (receiver)"]
    await dock.send("sendToPlugin", "knob", "k", {"request": "listOutputs"})
    outputs = (await dock.expect(dock.answer("k", "outputs")))["payload"]
    assert outputs["error"] is None and [o["name"] for o in outputs["outputs"] if o["headset"]] == [
        "Headset Earphone (CORSAIR HS80 RGB Wireless Gaming Headset)"
    ]

    # a "volume up" key on that device, by its id, on the default output
    device = listed["payload"]["devices"][0]["id"]
    settings = {"press": "up", "device": device, "output": "default", "step": "5"}
    await dock.send("willAppear", "key", "u", {"settings": settings, "controller": "Keypad"})
    await dock.expect(dock.image("u"))
    await asyncio.sleep(0.5)
    await dock.send("keyUp", "key", "u", {"settings": settings})
    await dock.expect(dock.image("u"))


async def audio_steps(dock: FakeStreamDock) -> None:
    """Read only: a knob appears and the outputs are listed. Nothing is turned or pressed."""
    await dock.send("willAppear", "knob", "k", {"settings": {}, "controller": "Knob"})
    await dock.expect(dock.image("k"))
    await dock.send("sendToPlugin", "knob", "k", {"request": "listOutputs"})
    payload = (await dock.expect(dock.answer("k", "outputs")))["payload"]
    error = payload["error"] or ""
    assert BINDING_MISSING not in error and "No module" not in error, error
    if sys.platform in ("win32", "darwin") and error:
        print(f"note: the audio system answered: {error}")


def scenario(command=plugin_command, cwd: Path = ROOT) -> None:
    asyncio.run(run_plugin(command, cwd, "1", simulated_steps))


def audio_check(command=plugin_command, cwd: Path = ROOT) -> None:
    asyncio.run(run_plugin(command, cwd, "hid-only", audio_steps))


def test_plugin_end_to_end():
    scenario()


def test_plugin_with_the_real_audio_system_reads_only():
    audio_check()
