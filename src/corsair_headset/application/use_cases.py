"""The use cases: find devices, read the battery, find an output, read and change its volume. Only through ports."""

from __future__ import annotations

from dataclasses import dataclass

from ..domain.audio import AUTO, Endpoint, Volume, check_level, choose_output, describe_output, headset_outputs
from ..domain.battery import Battery
from ..domain.devices import DeviceInfo, numbered_names, resolve
from ..domain.errors import BadReply, DeviceNotFound, HeadsetError, NoOutput, NoReceiver
from .ports import AudioGateway, HeadsetGateway

NO_DEVICE = "no Corsair headset receiver (1B1C:0A6B) or cabled HS80 (1B1C:0A69) found"


@dataclass(frozen=True)
class DeviceSummary:
    """A device as a menu or a list shows it."""

    id: str
    name: str  # numbered when two devices have the same name
    connection: str = ""  # "receiver" or "cable"
    pid: int = 0


@dataclass(frozen=True)
class OutputSummary:
    """An output device as a menu or a list shows it."""

    id: str
    name: str
    is_default: bool = False
    headset: bool = False  # the output "Headset (automatic)" picks


@dataclass(frozen=True)
class BatteryReading:
    device: DeviceInfo
    battery: Battery


@dataclass(frozen=True)
class VolumeReading:
    endpoint: Endpoint
    volume: Volume


@dataclass(frozen=True)
class Status:
    """Everything about one headset: what could be read, and why the rest could not."""

    device: DeviceInfo | None = None
    battery: Battery | None = None
    battery_error: HeadsetError | None = None
    endpoint: Endpoint | None = None
    volume: Volume | None = None
    volume_error: HeadsetError | None = None


# --- devices and the battery ---


def list_devices(gateway: HeadsetGateway) -> list[DeviceSummary]:
    """The connected devices for a menu; identical names get a number."""
    devices = gateway.discover()
    return [
        DeviceSummary(d.id, name, d.connection, d.pid) for d, name in zip(devices, numbered_names(devices), strict=True)
    ]


def find_device(gateway: HeadsetGateway, device_id: str = "") -> DeviceInfo:
    """The device a setting refers to ("" = the first one). Raises NoReceiver or DeviceNotFound."""
    devices = gateway.discover()
    if not devices:
        raise NoReceiver(NO_DEVICE)
    device = resolve(devices, device_id)
    if device is None:
        raise DeviceNotFound(f"device {device_id} is not connected")
    return device


def read_battery(gateway: HeadsetGateway, device_id: str = "") -> BatteryReading:
    """The battery of the device a setting refers to.

    "" (the first device found) reads the devices in order and returns the first headset that answers (a
    receiver whose headset is off, then the HS80 on its cable, for example), else the first one that did not.
    Raises NoReceiver, DeviceNotFound or BadReply.
    """
    if device_id:
        device = find_device(gateway, device_id)
        return BatteryReading(device, gateway.read_battery(device))
    devices = gateway.discover()
    if not devices:
        raise NoReceiver(NO_DEVICE)
    off: BatteryReading | None = None
    failures: list[NoReceiver | BadReply] = []
    for device in devices:
        try:
            battery = gateway.read_battery(device)
        except (NoReceiver, BadReply) as e:
            failures.append(e)
            continue
        if battery.connected:
            return BatteryReading(device, battery)
        off = off or BatteryReading(device, battery)
    if off is not None:
        return off
    raise failures[0]  # every device failed


# --- outputs and the volume ---


def list_outputs(audio: AudioGateway, device: DeviceInfo | None = None) -> list[OutputSummary]:
    """The output devices for a menu, the headset's own output marked."""
    endpoints = audio.outputs()
    headset = {e.id for e in headset_outputs(endpoints, device)}
    return [OutputSummary(e.id, e.name, e.is_default, e.id in headset) for e in endpoints]


def find_output(audio: AudioGateway, setting: str = AUTO, device: DeviceInfo | None = None) -> Endpoint:
    """The output an `output` setting refers to. Raises NoOutput, NotSupported or AudioUnavailable."""
    endpoint = choose_output(audio.outputs(), setting, device)
    if endpoint is None:
        raise NoOutput(f"{describe_output(setting)} is not there")
    return endpoint


def read_volume(audio: AudioGateway, setting: str = AUTO, device: DeviceInfo | None = None) -> VolumeReading:
    endpoint = find_output(audio, setting, device)
    return VolumeReading(endpoint, audio.read_volume(endpoint.id))


def apply_volume(
    audio: AudioGateway, endpoint: Endpoint, level: int | None = None, muted: bool | None = None
) -> Volume:
    """Set the level and / or the mute of `endpoint`, only the ones given and only where they differ from what the
    system has now (read first), and read them back."""
    if level is not None:
        check_level(level)
    now = audio.read_volume(endpoint.id)
    if level is not None and now.level != level:
        audio.set_level(endpoint.id, level)
    if muted is not None and now.muted != muted:
        audio.set_muted(endpoint.id, muted)
    return audio.read_volume(endpoint.id)


def set_volume(audio: AudioGateway, level: int, setting: str = AUTO, device: DeviceInfo | None = None) -> VolumeReading:
    """Set the volume (0..100 %), keeping the mute as it is. Returns what was read back."""
    check_level(level)
    endpoint = find_output(audio, setting, device)
    return VolumeReading(endpoint, apply_volume(audio, endpoint, level=level))


def set_mute(
    audio: AudioGateway, muted: bool | None, setting: str = AUTO, device: DeviceInfo | None = None
) -> VolumeReading:
    """Mute (True), unmute (False) or switch (None) the output, keeping the level. Returns what was read back."""
    endpoint = find_output(audio, setting, device)
    want = not audio.read_volume(endpoint.id).muted if muted is None else muted
    return VolumeReading(endpoint, apply_volume(audio, endpoint, muted=want))


# --- everything ---


def read_status(gateway: HeadsetGateway, audio: AudioGateway, device_id: str = "", setting: str = AUTO) -> Status:
    """The battery of a device and the volume of its output; each part says why it could not be read."""
    device = battery = battery_error = endpoint = volume = volume_error = None
    try:
        reading = read_battery(gateway, device_id)
        device, battery = reading.device, reading.battery
    except HeadsetError as e:
        battery_error = e  # still show the volume of the output the setting follows
    try:
        v = read_volume(audio, setting, device)
        endpoint, volume = v.endpoint, v.volume
    except HeadsetError as e:
        volume_error = e
    return Status(device, battery, battery_error, endpoint, volume, volume_error)
