"""The `AudioGateway` port on Windows: the render endpoints of Core Audio and their endpoint volume.

Every COM call runs on one worker thread of its own (COM is initialised there once, multithreaded apartment),
so the plugin's pollers and event handlers never touch COM objects themselves. The COM interfaces come from
`windows_api` (comtypes, static definitions), loaded by the worker on its first call; `load_api` can be replaced,
which is how the tests run this module with fake COM objects on any system.

The endpoint list is kept for `list_ttl` seconds (the volume is read twice a second, the list rarely changes),
and the IAudioEndpointVolume of each endpoint is kept until a call on it fails (the device was unplugged).
"""

from __future__ import annotations

import queue
import threading
import time
from collections.abc import Callable
from typing import Any

from ...domain.audio import Endpoint, Volume, level_of, scalar_of
from ...domain.errors import AudioUnavailable, HeadsetError, NoOutput


def load_api() -> Any:
    """The comtypes binding (imports comtypes: call it on the worker thread only)."""
    from . import windows_api

    windows_api.initialize_thread()
    return windows_api


class WindowsAudio:
    def __init__(self, load_api: Callable[[], Any] = load_api, timeout: float = 5.0, list_ttl: float = 2.0):
        self._load_api = load_api
        self.timeout = timeout
        self.list_ttl = list_ttl
        self._jobs: queue.Queue = queue.Queue()
        self._start_lock = threading.Lock()
        self._thread: threading.Thread | None = None
        # worker thread only:
        self._api: Any = None
        self._enumerator: Any = None
        self._load_error: Exception | None = None
        self._volumes: dict[str, Any] = {}
        self._listed: tuple[float, list[Endpoint]] | None = None

    # --- the worker thread ---
    def _work(self) -> None:
        try:
            self._api = self._load_api()
            self._enumerator = self._api.create_enumerator()
        except ImportError as e:
            self._load_error = AudioUnavailable(f"audio binding missing: {e}")
        except Exception as e:
            self._load_error = AudioUnavailable(f"Core Audio is not available: {e}")
        while True:
            job, done, box = self._jobs.get()
            try:
                if self._load_error is not None:
                    raise self._load_error
                box.append((True, job()))
            except Exception as e:
                box.append((False, e))
            done.set()

    def _call[T](self, job: Callable[[], T], what: str) -> T:
        """Run `job` on the worker thread and return its result; its exceptions become AudioUnavailable."""
        with self._start_lock:
            if self._thread is None:
                self._thread = threading.Thread(target=self._work, name="core-audio", daemon=True)
                self._thread.start()
        done, box = threading.Event(), []
        self._jobs.put((job, done, box))
        if not done.wait(self.timeout):
            raise AudioUnavailable(f"{what}: Core Audio did not answer in {self.timeout:g} s")
        ok, value = box[0]
        if ok:
            return value
        if isinstance(value, HeadsetError):
            raise value
        raise AudioUnavailable(f"{what}: {value}") from value

    def _list(self) -> list[Endpoint]:
        now = time.monotonic()
        if self._listed is not None and now - self._listed[0] < self.list_ttl:
            return self._listed[1]
        api, enumerator = self._api, self._enumerator
        try:
            default = api.device_id(enumerator.GetDefaultAudioEndpoint(api.E_RENDER, api.E_MULTIMEDIA))
        except Exception:
            default = None  # no output at all
        collection = enumerator.EnumAudioEndpoints(api.E_RENDER, api.DEVICE_STATE_ACTIVE)
        endpoints = []
        for i in range(collection.GetCount()):
            device = collection.Item(i)
            endpoint_id = api.device_id(device)
            store = device.OpenPropertyStore(api.STGM_READ)
            name = api.read_string(store, api.PKEY_DEVICE_FRIENDLY_NAME) or endpoint_id
            path = api.read_string(store, api.PKEY_DEVICE_PATH) or ""
            endpoints.append(Endpoint(endpoint_id, name, path, endpoint_id == default))
        self._listed = (now, endpoints)
        return endpoints

    def _volume(self, endpoint_id: str) -> Any:
        volume = self._volumes.get(endpoint_id)
        if volume is None:
            try:
                device = self._enumerator.GetDevice(endpoint_id)
            except Exception as e:
                raise NoOutput(f"output {endpoint_id} is not there ({e})") from e
            volume = self._volumes[endpoint_id] = self._api.activate_volume(device)
        return volume

    def _on[T](self, endpoint_id: str, job: Callable[[Any], T]) -> T:
        """Run `job` on the endpoint's volume interface; forget the interface (and the list) when it fails."""
        volume = self._volume(endpoint_id)
        try:
            return job(volume)
        except Exception:
            self._volumes.pop(endpoint_id, None)
            self._listed = None
            raise

    # --- the port ---
    def outputs(self) -> list[Endpoint]:
        return self._call(self._list, "listing the outputs")

    def read_volume(self, endpoint_id: str) -> Volume:
        def job(v: Any) -> Volume:
            return Volume(level_of(v.GetMasterVolumeLevelScalar()), bool(v.GetMute()))

        return self._call(lambda: self._on(endpoint_id, job), "reading the volume")

    def set_level(self, endpoint_id: str, level: int) -> None:
        scalar = scalar_of(level)
        self._call(lambda: self._on(endpoint_id, lambda v: v.SetMasterVolumeLevelScalar(scalar, None)), "volume")

    def set_muted(self, endpoint_id: str, muted: bool) -> None:
        self._call(lambda: self._on(endpoint_id, lambda v: v.SetMute(1 if muted else 0, None)), "mute")
