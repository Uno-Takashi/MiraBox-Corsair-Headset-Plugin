"""The shared monitors: one battery poller per device setting, one volume poller per output setting.

The battery is read over HID, slowly (`BatteryMonitor.poll_interval`, 30 s), because iCUE talks to the same
receiver all the time and a headset that is off costs one timeout per read. The volume is a cheap local call to
the audio system, read often (`VolumeMonitor.poll_interval`, 0.5 s), so a knob follows the headset's own volume
wheel. Changes are serialised: a burst of requests (a fast knob spin) is shown at once and written as one change
of the last value. A change sets only what was asked for (the level, or the mute), against what the system has
at that moment, so a mute press never sets back a level the wheel changed since the last poll. A poll that began
before a change was asked for or written is dropped. A subscriber that raises is logged and skipped: it never
stops the polling or the writer.

The `MonitorRegistry` keeps one monitor per setting and hands each key or knob a `Subscription` that combines
the two into one `View`. A fresh battery reading is passed on to the other battery monitors that show the same
device (a knob on "" and a key on that device's id stay in step without a second read). Everything goes
through the ports: the gateways, the scheduler, the task runner and the log.
"""

from __future__ import annotations

import threading
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from typing import Any

from ..domain.audio import AUTO, Endpoint, Volume
from ..domain.battery import Battery
from ..domain.devices import DeviceInfo
from ..domain.errors import HeadsetError, NoOutput, NoReceiver, NotSupported
from ..domain.volume import stepped
from . import use_cases
from .ports import AudioGateway, HeadsetGateway, Log, NullLog, Scheduler, TaskRunner
from .use_cases import DeviceSummary, OutputSummary

BATTERY_KEY = "corsair-headset-battery"
VOLUME_KEY = "corsair-headset-volume"

ResultCallback = Callable[[bool], None]


@dataclass(frozen=True)
class BatteryView:
    device: DeviceInfo | None = None  # the device read last (kept while the reads fail)
    battery: Battery | None = None  # the last reading
    error: str | None = None  # why there is no reading (no receiver, the device is not connected)


@dataclass(frozen=True)
class VolumeView:
    endpoint: Endpoint | None = None  # the output read last
    volume: Volume | None = None  # its last reading
    pending_level: int | None = None  # a level asked for and not yet read back
    pending_muted: bool | None = None  # a mute state asked for and not yet read back
    error: str | None = None  # why there is no reading (no such output, the system refused)
    supported: bool = True  # False: no volume on this system (or this output has no volume control)
    no_output: bool = False  # the output the setting refers to is not there

    @property
    def pending(self) -> bool:
        return self.pending_level is not None or self.pending_muted is not None

    @property
    def shown(self) -> Volume | None:
        """The volume to show: what was asked for, else the system's."""
        if self.volume is None:
            return None
        level = self.volume.level if self.pending_level is None else self.pending_level
        muted = self.volume.muted if self.pending_muted is None else self.pending_muted
        return Volume(level, muted)

    @property
    def can_change(self) -> bool:
        return self.supported and self.endpoint is not None and self.shown is not None


@dataclass(frozen=True)
class View:
    """What a key or knob is shown: the battery side and the volume side."""

    battery: BatteryView = field(default_factory=BatteryView)
    volume: VolumeView = field(default_factory=VolumeView)

    @property
    def model(self) -> str | None:
        return self.battery.device.model if self.battery.device else None

    @property
    def percent(self) -> int | None:
        return self.battery.battery.percent if self.battery.battery else None

    @property
    def charging(self) -> bool:
        return bool(self.battery.battery and self.battery.battery.on_power)

    @property
    def headset_off(self) -> bool:
        """The receiver answers, the headset does not (off, asleep or out of range)."""
        return bool(self.battery.battery and not self.battery.battery.connected)

    @property
    def level(self) -> int | None:
        shown = self.volume.shown
        return shown.level if shown else None

    @property
    def muted(self) -> bool:
        shown = self.volume.shown
        return bool(shown and shown.muted)


def start_thread(job: Callable[[], None]) -> None:
    """The default task runner: a daemon thread per job."""
    threading.Thread(target=job, daemon=True).start()


class _Poller:
    """Subscribers, the polling interval and publishing, shared by both monitors."""

    poll_interval = 1.0  # seconds
    key_prefix = "corsair-headset"

    def __init__(self, name: str, run_in_background: TaskRunner, log: Log | None):
        self.name = name
        self._run = run_in_background
        self._log = log or NullLog()
        self._lock = threading.Lock()
        self._subscribers: dict[str, Callable[[Any], None]] = {}
        self._scheduler: Scheduler | None = None
        self._view: Any = None
        self._busy = False
        self._last_logged: str | None = None

    @property
    def poll_key(self) -> str:
        return f"{self.key_prefix}:{self.name}"

    @property
    def subscribers(self) -> tuple[str, ...]:
        with self._lock:
            return tuple(self._subscribers)

    def view(self) -> Any:
        with self._lock:
            return self._view

    def has_reading(self) -> bool:  # pragma: no cover - overridden
        return True

    def refresh(self) -> None:  # pragma: no cover - overridden
        raise NotImplementedError

    def subscribe(self, key: str, callback: Callable[[Any], None], scheduler: Scheduler) -> None:
        """Get every new view; the first subscriber starts the polling on `scheduler`."""
        with self._lock:
            first = not self._subscribers
            self._subscribers[key] = callback
            view = self._view
        if first:  # before the first view: a key that cannot be drawn must not keep the polling from starting
            self._scheduler = scheduler
            scheduler.set_interval(self.poll_key, self.poll_interval * 1000, self.refresh)
        self._show(key, callback, view)
        if first or not self.has_reading():
            self.refresh()

    def unsubscribe(self, key: str) -> None:
        with self._lock:
            had = self._subscribers.pop(key, None) is not None
            scheduler = self._scheduler if had and not self._subscribers else None
            if scheduler is not None:
                self._scheduler = None
        if scheduler is not None:  # the last one left: stop polling
            scheduler.clear_interval(self.poll_key)

    def _publish(self) -> None:
        with self._lock:
            view, callbacks = self._view, list(self._subscribers.items())
        for key, callback in callbacks:
            self._show(key, callback, view)

    def _show(self, key: str, callback: Callable[[Any], None], view: Any) -> None:
        try:
            callback(view)
        except Exception as e:  # one key that cannot be drawn or sent must not stop the others or the poller
            self._log.error(f"showing {key}: {e!r}")

    def _set(self, view: Any) -> None:
        """Store a new view and publish it if it changed (the volume is read twice a second)."""
        with self._lock:
            changed = view != self._view
            self._view = view
        if changed:
            self._publish()

    def _log_once(self, message: str) -> None:
        if message != self._last_logged:  # the headset is off for hours: do not log the same thing every poll
            self._log.warning(message)
            self._last_logged = message

    def _start(self) -> bool:
        """Claim the poll; False when one is under way (its result is just as fresh)."""
        with self._lock:
            if self._busy:
                return False
            self._busy = True
            return True

    def _done(self) -> None:
        with self._lock:
            self._busy = False


class BatteryMonitor(_Poller):
    """The battery of the device a setting refers to ("" = the first device found, or a device id)."""

    poll_interval = 30.0
    key_prefix = BATTERY_KEY

    def __init__(
        self,
        device_id: str,
        gateway: HeadsetGateway,
        run_in_background: TaskRunner = start_thread,
        registry: MonitorRegistry | None = None,
        log: Log | None = None,
    ):
        super().__init__(device_id or "first", run_in_background, log)
        self.device_id = device_id
        self.gateway = gateway
        self._registry = registry
        self._view = BatteryView()

    def has_reading(self) -> bool:
        return self.view().battery is not None

    def device(self) -> DeviceInfo | None:
        return self.view().device

    def follows(self, device: DeviceInfo) -> bool:
        shown = self.device()
        return shown is not None and shown.id == device.id

    def accept(self, reading: use_cases.BatteryReading) -> None:
        """A fresh reading of this monitor's device, made by another monitor."""
        if self.subscribers:
            self._set(BatteryView(reading.device, reading.battery))

    def refresh(self) -> None:
        """Read the battery in the background and publish the result."""
        if not self._start():
            return

        def job() -> None:
            name = self.device_id or "the first device"
            try:
                reading = use_cases.read_battery(self.gateway, self.device_id)
            except NoReceiver as e:
                self._log_once(f"cannot read {name}: {e}")
                view = BatteryView(error=str(e))
            except Exception as e:  # an odd reply: keep what is shown, try again next time
                self._log_once(f"cannot read {name}: {e}")
                old = self.view()
                view = BatteryView(old.device, old.battery, None if old.battery else str(e))
            else:
                battery = reading.battery
                if battery.connected:
                    if self._last_logged:
                        self._log.info(f"{reading.device.name}: battery {battery.percent} %, {battery.charge_text}")
                    self._last_logged = None
                else:
                    self._log_once(f"{reading.device.name}: the headset does not answer (off, asleep or out of range)")
                view = BatteryView(reading.device, battery)
                if self._registry is not None:
                    self._registry.share(self, reading)
            finally:
                self._done()
            self._set(view)

        self._run(job)


class VolumeMonitor(_Poller):
    """The volume of the output a setting refers to, and the changes asked for it.

    `output`: "" = the headset's own output (of the device the battery monitor of `device_id` found, else of any
    headset in the device table), "default" = the system's default output, or an output id.
    """

    poll_interval = 0.5
    key_prefix = VOLUME_KEY

    def __init__(
        self,
        device_id: str,
        output: str,
        audio: AudioGateway,
        run_in_background: TaskRunner = start_thread,
        device: Callable[[], DeviceInfo | None] = lambda: None,
        log: Log | None = None,
    ):
        super().__init__(f"{device_id or 'first'}|{output or 'auto'}", run_in_background, log)
        self.device_id = device_id
        self.output = output
        self.audio = audio
        self._device = device
        self._view = VolumeView()
        self._want_level: int | None = None  # asked for, not yet written
        self._want_muted: bool | None = None
        self._callbacks: list[ResultCallback] = []
        self._writing = False
        self._generation = 0  # counts changes asked for and written: a poll that began before one is dropped

    def has_reading(self) -> bool:
        return self.view().volume is not None

    def refresh(self) -> None:
        """Read the volume in the background and publish it when it changed."""
        with self._lock:
            if self._writing:
                return  # the writer reads back itself
            generation = self._generation
        if not self._start():
            return

        def job() -> None:
            try:
                reading = use_cases.read_volume(self.audio, self.output, self._device())
            except NotSupported as e:
                view = VolumeView(error=str(e), supported=False)
            except NoOutput as e:
                self._log_once(f"cannot read the volume of {self.name}: {e}")
                view = VolumeView(error=str(e), no_output=True)
            except Exception as e:  # the system refused
                self._log_once(f"cannot read the volume of {self.name}: {e}")
                view = VolumeView(error=str(e))
            else:
                self._last_logged = None
                view = VolumeView(reading.endpoint, reading.volume)
            finally:
                self._done()
            self._store(view, generation)

        self._run(job)

    def _store(self, view: VolumeView, generation: int) -> None:
        """Keep a poll's view, unless a change was asked for or written since the poll began (that one is newer)."""
        with self._lock:
            if self._writing or generation != self._generation:
                return
            changed = view != self._view
            self._view = view
        if changed:
            self._publish()

    # --- changing the volume ---
    def change(
        self, level: int | None = None, muted: bool | None = None, on_result: ResultCallback | None = None
    ) -> bool:
        """Ask for a level and / or a mute state; only what is given is changed. Returns False when it cannot be
        changed (no output, no reading).

        `on_result(ok)` runs once the change was read back (or failed).
        """
        with self._lock:
            view = self._view
            shown = view.shown
            if not view.can_change or shown is None:
                return False
            same = (level is None or level == shown.level) and (muted is None or muted == shown.muted)
            if same and not view.pending:
                return True  # already there: nothing to write
            if level is not None:
                self._want_level = level
            if muted is not None:
                self._want_muted = muted
            if on_result is not None:
                self._callbacks.append(on_result)
            self._generation += 1
            self._view = replace(view, pending_level=self._want_level, pending_muted=self._want_muted)
            start = not self._writing
            self._writing = True
        if start:
            self._run(self._write_loop)  # before publishing: a failing subscriber cannot keep it from starting
        self._publish()
        return True

    def move(self, ticks: int, step: int, on_result: ResultCallback | None = None) -> bool:
        """Turn the volume `ticks` steps of `step` percent up (positive) or down; the mute stays as it is."""
        shown = self.view().shown
        if ticks == 0 or shown is None:
            return False
        return self.change(level=stepped(shown.level, ticks, step), on_result=on_result)

    def toggle_mute(self, on_result: ResultCallback | None = None) -> bool:
        """Switch the mute; the level stays as it is."""
        shown = self.view().shown
        if shown is None:
            return False
        return self.change(muted=not shown.muted, on_result=on_result)

    def _write_loop(self) -> None:
        done = False
        try:
            while True:
                with self._lock:
                    level, muted, endpoint = self._want_level, self._want_muted, self._view.endpoint
                    if (level is None and muted is None) or endpoint is None:
                        self._writing = False
                        done = True
                        return
                try:
                    volume, ok = use_cases.apply_volume(self.audio, endpoint, level, muted), True
                except Exception as e:
                    self._log.error(f"volume of {endpoint.name}: {e}")
                    volume, ok = None, False
                with self._lock:
                    if self._want_level == level:  # nobody asked for another level meanwhile
                        self._want_level = None
                    if self._want_muted == muted:
                        self._want_muted = None
                    callbacks: list[ResultCallback] = []
                    if self._want_level is None and self._want_muted is None:
                        callbacks, self._callbacks = self._callbacks, []
                    self._generation += 1
                    old = self._view
                    self._view = replace(
                        old,
                        volume=volume or old.volume,
                        pending_level=self._want_level,
                        pending_muted=self._want_muted,
                    )
                self._publish()
                for callback in callbacks:
                    try:
                        callback(ok)
                    except Exception as e:
                        self._log.error(f"after the volume change: {e!r}")
        finally:
            if not done:  # something unexpected: never leave the writer running, nor a change half asked for
                with self._lock:
                    self._writing = False
                    self._want_level = self._want_muted = None
                    callbacks, self._callbacks = self._callbacks, []
                    self._view = replace(self._view, pending_level=None, pending_muted=None)
                try:
                    self._publish()  # keys stop showing the dropped change
                except Exception:  # already failing: the original error is the one to raise
                    pass
                for callback in callbacks:
                    try:
                        callback(False)
                    except Exception:
                        pass


class Subscription:
    """One key or knob following a battery monitor and a volume monitor, as one `View`."""

    def __init__(self, key: str, battery: BatteryMonitor, volume: VolumeMonitor, callback: Callable[[View], None]):
        self.key = key
        self.battery = battery
        self.volume = volume
        self._callback = callback
        self.closed = False

    def view(self) -> View:
        return View(self.battery.view(), self.volume.view())

    def start(self, scheduler: Scheduler) -> None:
        self.battery.subscribe(self.key, self._on_battery, scheduler)
        self.volume.subscribe(self.key, self._on_volume, scheduler)

    def _on_battery(self, view: BatteryView) -> None:
        if not self.closed:  # a late view of a setting this key no longer shows is dropped
            self._callback(View(view, self.volume.view()))

    def _on_volume(self, view: VolumeView) -> None:
        if not self.closed:
            self._callback(View(self.battery.view(), view))

    def refresh(self) -> None:
        self.battery.refresh()
        self.volume.refresh()

    def close(self) -> None:
        self.closed = True
        self.battery.unsubscribe(self.key)
        self.volume.unsubscribe(self.key)


class MonitorRegistry:
    """One battery monitor per device setting, one volume monitor per output setting, and the lists for menus."""

    def __init__(
        self,
        gateway: HeadsetGateway,
        audio: AudioGateway,
        run_in_background: TaskRunner = start_thread,
        log: Log | None = None,
    ):
        self.gateway = gateway
        self.audio = audio
        self._run = run_in_background
        self._log = log or NullLog()
        self._lock = threading.Lock()
        self._batteries: dict[str, BatteryMonitor] = {}
        self._volumes: dict[tuple[str, str], VolumeMonitor] = {}

    def battery(self, device_id: str = "") -> BatteryMonitor:
        with self._lock:
            m = self._batteries.get(device_id)
            if m is None:
                m = self._batteries[device_id] = BatteryMonitor(device_id, self.gateway, self._run, self, self._log)
            return m

    def volume(self, device_id: str = "", output: str = AUTO) -> VolumeMonitor:
        battery = self.battery(device_id)
        with self._lock:
            m = self._volumes.get((device_id, output))
            if m is None:
                m = VolumeMonitor(device_id, output, self.audio, self._run, battery.device, self._log)
                self._volumes[(device_id, output)] = m
            return m

    def subscription(self, key: str, device_id: str, output: str, callback: Callable[[View], None]) -> Subscription:
        """A subscription for one key or knob; call `start(scheduler)` on it, and `close()` when it goes."""
        return Subscription(key, self.battery(device_id), self.volume(device_id, output), callback)

    def share(self, source: BatteryMonitor, reading: use_cases.BatteryReading) -> None:
        with self._lock:
            others = [m for m in self._batteries.values() if m is not source]
        for m in others:
            if m.follows(reading.device):
                m.accept(reading)

    def list_devices(self, callback: Callable[[list[DeviceSummary]], None]) -> None:
        """Find the connected devices in the background and hand them to `callback` (empty when that fails)."""

        def job() -> None:
            try:
                devices = use_cases.list_devices(self.gateway)
            except Exception as e:
                self._log.warning(f"cannot list devices: {e}")
                devices = []
            callback(devices)

        self._run(job)

    def list_outputs(self, device_id: str, callback: Callable[[list[OutputSummary], str | None], None]) -> None:
        """List the output devices in the background: `callback(outputs, error)` (error None when it worked)."""

        def job() -> None:
            try:
                outputs, error = use_cases.list_outputs(self.audio, self.battery(device_id).device()), None
            except HeadsetError as e:
                outputs, error = [], str(e)
            except Exception as e:
                self._log.warning(f"cannot list outputs: {e}")
                outputs, error = [], str(e)
            callback(outputs, error)

        self._run(job)
