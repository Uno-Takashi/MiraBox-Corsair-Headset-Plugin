"""The shared monitors on the in-memory fakes: polling, publishing, sharing, serialised volume changes."""

import threading

import pytest

from corsair_headset.application.monitor import (
    BATTERY_KEY,
    VOLUME_KEY,
    BatteryMonitor,
    BatteryView,
    MonitorRegistry,
    View,
    VolumeMonitor,
    VolumeView,
    start_thread,
)
from corsair_headset.application.ports import NullLog
from corsair_headset.domain.audio import DEFAULT, Endpoint, Volume
from corsair_headset.domain.battery import OFF, Battery
from corsair_headset.domain.errors import AudioUnavailable, BadReply, NoReceiver, NotSupported
from tests.application.fakes import FakeAudio, FakeGateway, FakeScheduler, Jobs, RecordingLog
from tests.factories import CABLE_PRODUCT, SPEAKERS, headset_endpoint, make_device

RECEIVER = make_device(address=b"r")
CABLE = make_device(0x0A69, address=b"c", product=CABLE_PRODUCT)
ON = Battery(True, 760, 2)
HS = headset_endpoint(1)


def rig(*devices, audio=None):
    jobs, log = Jobs(), RecordingLog()
    gateway = FakeGateway(*(devices or ((RECEIVER, ON),)))
    audio = audio or FakeAudio(SPEAKERS, HS, levels={HS.id: Volume(45, False)})
    return MonitorRegistry(gateway, audio, jobs, log), gateway, audio, jobs, log


# --- the view ---


def test_the_view():
    v = View()
    assert (v.model, v.percent, v.charging, v.headset_off, v.level, v.muted) == (None, None, False, False, None, False)
    v = View(BatteryView(RECEIVER, Battery(True, 1000, 3)), VolumeView(HS, Volume(45, True)))
    assert (v.model, v.percent, v.charging, v.headset_off, v.level, v.muted) == ("HS80", 100, True, False, 45, True)
    assert View(BatteryView(RECEIVER, OFF)).headset_off
    pending = VolumeView(HS, Volume(45, False), pending_level=47)
    assert pending.shown == Volume(47, False) and pending.can_change and pending.pending
    assert VolumeView(HS, Volume(45, False), pending_muted=True).shown == Volume(45, True)
    assert not VolumeView(HS, Volume(45, False)).pending and VolumeView().shown is None
    assert not VolumeView(HS, Volume(45, False), supported=False).can_change
    assert not VolumeView(None, Volume(45, False)).can_change


def test_start_thread_runs_the_job():
    done = threading.Event()
    start_thread(done.set)
    assert done.wait(2)


# --- the battery ---


def test_the_first_subscriber_starts_polling_and_the_last_stops_it():
    registry, gateway, _, jobs, _ = rig()
    m, scheduler, seen = registry.battery(""), FakeScheduler(), []
    m.subscribe("a", seen.append, scheduler)
    assert seen == [BatteryView()] and f"{BATTERY_KEY}:first" in scheduler.intervals
    assert scheduler.intervals[m.poll_key][0] == 30_000
    jobs.run()
    assert seen[-1] == BatteryView(RECEIVER, ON) and m.has_reading()
    m.subscribe("b", seen.append, scheduler)  # has a reading: no second read
    assert not jobs.queue
    m.unsubscribe("a")
    assert m.poll_key in scheduler.intervals
    m.unsubscribe("b")
    m.unsubscribe("never")
    assert scheduler.intervals == {} and m.subscribers == ()


def test_a_poll_under_way_is_not_doubled():
    registry, gateway, _, jobs, _ = rig()
    m = registry.battery("")
    m.refresh()
    m.refresh()
    assert len(jobs.queue) == 1
    jobs.run()
    assert gateway.reads == [RECEIVER.id]


def test_no_receiver_and_odd_replies():
    registry, gateway, _, jobs, log = rig()
    m, seen = registry.battery(""), []
    m.subscribe("a", seen.append, FakeScheduler())
    jobs.run()
    gateway.set(RECEIVER, BadReply("no two reads agreed"))
    m.refresh()
    jobs.run()
    assert m.view() == BatteryView(RECEIVER, ON)  # an odd reply keeps the last reading
    gateway.fail = NoReceiver("unplugged")
    m.refresh()
    jobs.run()
    assert m.view() == BatteryView(error="unplugged")
    gateway.fail = None
    gateway.set(RECEIVER, BadReply("odd"))
    m.refresh()
    jobs.run()
    assert m.view() == BatteryView(error="odd")  # nothing to keep
    assert [kind for kind, _ in log.lines] == ["warning", "warning", "warning"]


def test_the_headset_off_is_logged_once_and_its_return_too():
    registry, gateway, _, jobs, log = rig((RECEIVER, OFF))
    m = registry.battery("")
    m.subscribe("a", lambda v: None, FakeScheduler())
    jobs.run()
    m.refresh()
    jobs.run()
    assert m.view().battery == OFF and len(log.lines) == 1 and "does not answer" in log.lines[0][1]
    gateway.set(RECEIVER, ON)
    m.refresh()
    jobs.run()
    m.refresh()
    jobs.run()
    assert log.lines[1:] == [("info", "HS80 (receiver): battery 76 %, discharging")]


def test_a_reading_is_shared_with_monitors_of_the_same_device():
    registry, gateway, _, jobs, _ = rig((RECEIVER, ON), (CABLE, OFF))
    first, by_id, other = registry.battery(""), registry.battery(RECEIVER.id), registry.battery(CABLE.id)
    scheduler = FakeScheduler()
    for m in (first, by_id, other):
        m.subscribe("k", lambda v: None, scheduler)
    jobs.run()
    gateway.set(RECEIVER, Battery(True, 500, 1))
    first.refresh()
    jobs.run()
    assert by_id.view().battery.percent == 50  # shared
    assert other.view().battery == OFF  # another device
    by_id.unsubscribe("k")
    gateway.set(RECEIVER, Battery(True, 400, 1))
    first.refresh()
    jobs.run()
    assert by_id.view().battery.percent == 50  # nobody shows it: not taken
    assert registry.battery("") is first


# --- the volume ---


def test_the_volume_is_read_often_and_published_when_it_changes():
    registry, _, audio, jobs, _ = rig()
    m, seen, scheduler = registry.volume("", ""), [], FakeScheduler()
    m.subscribe("a", seen.append, scheduler)
    assert scheduler.intervals[f"{VOLUME_KEY}:first|auto"][0] == 500
    jobs.run()
    assert seen == [VolumeView(), VolumeView(HS, Volume(45, False))]
    m.refresh()
    jobs.run()
    assert len(seen) == 2  # unchanged: not published again
    audio.volumes[HS.id] = Volume(60, False)  # the headset's wheel
    m.refresh()
    jobs.run()
    assert seen[-1].volume == Volume(60, False)
    assert registry.volume("", "") is m


def test_the_volume_follows_the_device_the_battery_monitor_found():
    cable_out = headset_endpoint(2, pid=0x0A69)
    audio = FakeAudio(HS, cable_out, levels={cable_out.id: Volume(30, True)})
    registry, gateway, _, jobs, _ = rig((RECEIVER, OFF), (CABLE, ON), audio=audio)
    battery, volume = registry.battery(""), registry.volume("", "")
    volume.refresh()
    jobs.run()
    assert volume.view().endpoint == HS  # no device yet: any headset output
    battery.refresh()
    jobs.run()
    volume.refresh()
    jobs.run()
    assert battery.device() == CABLE and volume.view().endpoint == cable_out


def test_volume_errors():
    registry, _, audio, jobs, log = rig()
    m = registry.volume("", "gone")
    m.refresh()
    jobs.run()
    assert m.view().no_output and m.view().error == "output gone is not there"
    audio.fail = AudioUnavailable("refused")
    m.refresh()
    jobs.run()
    assert m.view() == VolumeView(error="refused")
    audio.fail = NotSupported("linux")
    m.refresh()
    jobs.run()
    assert m.view() == VolumeView(error="linux", supported=False)
    assert len(log.lines) == 2  # not supported is not a problem worth logging
    audio.fail = None
    m2 = registry.volume("", DEFAULT)
    m2.refresh()
    jobs.run()
    assert m2.view().no_output


def test_turning_and_muting_are_serialised():
    registry, _, audio, jobs, _ = rig()
    m, seen, results = registry.volume("", ""), [], []
    m.subscribe("a", seen.append, FakeScheduler())
    assert not m.move(1, 2) and not m.toggle_mute()  # nothing read yet
    jobs.run()
    assert m.move(1, 2, results.append)
    assert m.move(1, 2, results.append)  # a fast spin: shown at once, written once
    assert m.view().shown == Volume(48, False) and seen[-1].pending_level == 48
    m.refresh()  # no reading while writing
    jobs.run()
    assert audio.changes == [(HS.id, "level", 48)] and results == [True, True]
    assert m.view() == VolumeView(HS, Volume(48, False))
    assert m.toggle_mute(results.append)
    jobs.run()
    assert audio.volumes[HS.id] == Volume(48, True) and results[-1] is True
    assert not m.move(0, 2)


def test_a_volume_poll_under_way_is_not_doubled_and_nothing_changes_without_a_reading():
    registry, _, audio, jobs, _ = rig()
    m = registry.volume("", "")
    assert not m.change(level=10)  # nothing read yet
    m.refresh()
    m.refresh()
    assert len(jobs.queue) == 1
    jobs.run()
    assert audio.reads == 1


def test_null_log():
    log = NullLog()
    log.info("a")
    log.warning("b")
    log.error("c")


def test_asking_for_what_is_there_writes_nothing():
    registry, _, audio, jobs, _ = rig()
    m = registry.volume("", "")
    m.refresh()
    jobs.run()
    assert m.change(level=45) and not jobs.queue and audio.changes == []


def test_a_value_asked_for_while_writing_is_written_next():
    registry, _, audio, jobs, _ = rig()
    m, results = registry.volume("", ""), []
    m.refresh()
    jobs.run()
    m.change(level=50, on_result=results.append)
    original = audio.set_level

    def slow(endpoint_id, level):
        original(endpoint_id, level)
        if level == 50:
            m.change(level=60, on_result=results.append)  # the knob turned again meanwhile

    audio.set_level = slow
    jobs.run()
    assert [c[2] for c in audio.changes] == [50, 60] and results == [True, True]


def test_a_mute_asked_for_while_writing_is_written_next():
    registry, _, audio, jobs, _ = rig()
    m = registry.volume("", "")
    m.refresh()
    jobs.run()
    m.change(muted=True)
    original = audio.set_muted

    def slow(endpoint_id, muted):
        original(endpoint_id, muted)
        if muted:
            m.change(muted=False)  # pressed again meanwhile

    audio.set_muted = slow
    jobs.run()
    assert audio.changes == [(HS.id, "muted", True), (HS.id, "muted", False)] and not m.view().pending


def test_a_failed_change_shows_the_last_reading_and_reports_it():
    registry, _, audio, jobs, log = rig()
    m, results = registry.volume("", ""), []
    m.refresh()
    jobs.run()
    audio.fail_writes = AudioUnavailable("device invalidated")
    m.change(muted=True, on_result=results.append)
    jobs.run()
    assert results == [False] and m.view().shown == Volume(45, False)
    assert log.lines[-1] == ("error", f"volume of {HS.name}: device invalidated")


def test_a_read_that_finishes_while_writing_is_dropped():
    registry, _, audio, jobs, _ = rig()
    m = registry.volume("", "")
    m.refresh()
    jobs.run()
    m.refresh()  # a read is queued...
    m.change(level=10)  # ...and a change starts before it runs
    audio.volumes[HS.id] = Volume(99, False)
    jobs.queue[0]()  # the read: dropped, the writer reads back itself
    assert m.view().pending_level == 10
    jobs.run()
    assert m.view().volume == Volume(10, False)


def test_a_failing_subscriber_does_not_stop_the_writer_or_the_polling():
    """A subscriber that raises (setImage on a closed socket) must not leave the writer marked as running."""
    registry, _, audio, jobs, log = rig()
    m, calls = registry.volume("", ""), []

    def failing(view):
        calls.append(view)
        if len(calls) == 4:  # the write loop's publish
            raise RuntimeError("send failed")

    m.subscribe("k", failing, FakeScheduler())
    jobs.run()
    assert m.move(1, 2)
    jobs.run()
    assert audio.changes == [(HS.id, "level", 46)] and not m._writing
    assert ("error", f"showing k: {RuntimeError('send failed')!r}") in log.lines
    audio.volumes[HS.id] = Volume(70, False)  # the headset's wheel
    m.refresh()
    jobs.run()
    assert m.view().shown == Volume(70, False)  # polling goes on
    assert m.move(1, 2)
    jobs.run()
    assert audio.changes[-1] == (HS.id, "level", 72)


def test_a_failing_result_callback_is_logged():
    registry, _, audio, jobs, log = rig()
    m = registry.volume("", "")
    m.refresh()
    jobs.run()

    def broken(ok):
        raise RuntimeError("alert failed")

    m.change(level=10, on_result=broken)
    jobs.run()
    assert audio.volumes[HS.id] == Volume(10, False) and not m._writing
    assert log.lines[-1][0] == "error" and "alert failed" in log.lines[-1][1]


def test_the_writer_is_never_left_marked_as_running():
    registry, _, audio, jobs, _ = rig()
    m = registry.volume("", "")
    m.refresh()
    jobs.run()

    class Exploding:
        def error(self, message):
            raise SystemError("the log is gone")

    m._log = Exploding()
    audio.fail_writes = AudioUnavailable("refused")
    m.change(level=10)
    try:
        jobs.run()
    except SystemError:
        pass
    assert not m._writing


def test_a_mute_press_keeps_a_level_changed_meanwhile():
    """The wheel moved 45 -> 60 after the last poll; a mute press must not set the level back."""
    registry, _, audio, jobs, _ = rig()
    m = registry.volume("", "")
    m.refresh()
    jobs.run()
    audio.volumes[HS.id] = Volume(60, False)
    assert m.toggle_mute()
    jobs.run()
    assert audio.volumes[HS.id] == Volume(60, True) and audio.changes == [(HS.id, "muted", True)]


def test_turning_keeps_a_mute_set_elsewhere_meanwhile():
    """Muted from the keyboard after the last poll; a knob tick must not unmute."""
    registry, _, audio, jobs, _ = rig()
    m = registry.volume("", "")
    m.refresh()
    jobs.run()
    audio.volumes[HS.id] = Volume(45, True)
    assert m.move(1, 2)
    jobs.run()
    assert audio.volumes[HS.id] == Volume(46, True) and audio.changes == [(HS.id, "level", 46)]


def test_a_poll_that_read_before_a_change_does_not_overwrite_its_read_back():
    registry, _, audio, jobs, _ = rig()
    m = registry.volume("", "")
    m.refresh()
    jobs.run()
    original = audio.read_volume
    raced = []

    def read_volume(endpoint_id):
        value = original(endpoint_id)  # the poll reads 45...
        if not raced:
            raced.append(True)
            m.change(level=10)  # ...then a knob tick is asked for and written before the poll stores
            jobs.queue.pop()()
        return value

    audio.read_volume = read_volume
    m.refresh()
    jobs.run()
    assert m.view().volume == Volume(10, False) and m.view().shown == Volume(10, False)


def test_a_volume_monitor_alone():
    jobs = Jobs()
    m = VolumeMonitor("", "", FakeAudio(HS), jobs)
    m.refresh()
    jobs.run()
    assert m.view().endpoint == HS and m.name == "first|auto"
    b = BatteryMonitor("", FakeGateway((RECEIVER, ON)), jobs)
    b.refresh()
    jobs.run()
    assert b.view().battery == ON


# --- subscriptions and lists ---


def test_a_subscription_combines_both_monitors():
    registry, _, audio, jobs, _ = rig()
    seen = []
    sub = registry.subscription("k", "", "", seen.append)
    sub.start(FakeScheduler())
    jobs.run()
    assert seen[-1] == View(BatteryView(RECEIVER, ON), VolumeView(HS, Volume(45, False))) == sub.view()
    sub.refresh()
    assert len(jobs.queue) == 2
    jobs.run()
    sub.close()
    audio.volumes[HS.id] = Volume(10, False)
    sub.volume.refresh()
    jobs.run()
    assert seen[-1].volume.volume == Volume(45, False)  # closed: nothing more
    assert sub.battery.subscribers == () and sub.volume.subscribers == ()


def test_late_views_after_close_are_dropped():
    registry, _, _, jobs, _ = rig()
    seen = []
    sub = registry.subscription("k", "", "", seen.append)
    sub.start(FakeScheduler())
    sub.close()
    count = len(seen)
    sub._on_battery(BatteryView())
    sub._on_volume(VolumeView())
    assert len(seen) == count


def test_list_devices_and_outputs():
    registry, gateway, audio, jobs, log = rig()
    got = []
    registry.list_devices(got.append)
    registry.list_outputs("", lambda outputs, error: got.append((outputs, error)))
    jobs.run()
    assert [d.name for d in got[0]] == ["HS80 (receiver)"]
    outputs, error = got[1]
    assert error is None and [o.headset for o in outputs] == [False, True]
    gateway.fail = RuntimeError("usb")
    audio.fail = NotSupported("linux")
    registry.list_devices(got.append)
    registry.list_outputs("", lambda outputs, error: got.append((outputs, error)))
    jobs.run()
    assert got[2] == [] and got[3] == ([], "linux")
    audio.fail = RuntimeError("boom")
    registry.list_outputs("", lambda outputs, error: got.append((outputs, error)))
    jobs.run()
    assert got[4] == ([], "boom") and log.lines[-1] == ("warning", "cannot list outputs: boom")


def test_endpoint_ids_are_strings():
    assert isinstance(Endpoint("a", "b").id, str)


def test_a_failing_first_view_still_starts_the_polling():
    registry, _, _, jobs, log = rig()
    m, scheduler = registry.volume("", ""), FakeScheduler()

    def boom(view):
        raise RuntimeError("setImage on a closed socket")

    m.subscribe("k1", boom, scheduler)
    assert m.poll_key in scheduler.intervals and log.lines[-1][0] == "error"
    jobs.run()
    assert m.view().volume == Volume(45, False)


def test_a_writer_that_died_leaves_no_leftover_change():
    registry, _, audio, jobs, _ = rig()
    m = registry.volume("", "")
    m.refresh()
    jobs.run()
    results = []

    class Exploding:
        def error(self, message):
            raise SystemError("the log is gone")

        warning = info = error

    good_log = m._log
    m._log = Exploding()
    audio.fail_writes = AudioUnavailable("refused")

    def raising(ok):
        raise RuntimeError("alert failed too")

    m.change(level=10, on_result=raising)
    m.change(level=10, on_result=results.append)
    with pytest.raises(SystemError):
        jobs.run()
    assert results == [False] and not m.view().pending and m._want_level is None
    m._log, audio.fail_writes = good_log, None
    assert m.toggle_mute()
    jobs.run()
    assert audio.changes == [(HS.id, "muted", True)]  # not the level 10 nobody asks for any more


def test_keys_stop_showing_a_change_the_dead_writer_dropped():
    """The key must not keep showing the abandoned level ("10, pending") after the writer died."""
    registry, _, audio, jobs, _ = rig()
    m, seen, broken = registry.volume("", ""), [], []
    m.subscribe("k", seen.append, FakeScheduler())
    jobs.run()

    def drawing_fails_too(view):
        if broken:
            raise RuntimeError("setImage on a closed socket")

    m.subscribe("other", drawing_fails_too, FakeScheduler())

    class Exploding:
        def error(self, message):
            raise SystemError("the log is gone")

        warning = info = error

    good_log = m._log
    m._log = Exploding()
    audio.fail_writes = AudioUnavailable("refused")
    m.change(level=10)
    broken.append(True)
    assert seen[-1].shown == Volume(10, False) and seen[-1].pending
    with pytest.raises(SystemError, match="the log is gone"):  # the original error is still raised
        jobs.run()
    m._log, audio.fail_writes = good_log, None
    assert seen[-1].shown == Volume(45, False) and not seen[-1].pending


def test_a_failing_key_and_a_failing_log_do_not_keep_the_view_from_the_keys_after_them():
    """The failing key is subscribed first: the keys after it still see that the dead writer's change is gone."""
    registry, _, audio, jobs, _ = rig()
    m, seen, broken = registry.volume("", ""), [], []

    def drawing_fails(view):
        if broken:
            raise RuntimeError("setImage on a closed socket")

    m.subscribe("first", drawing_fails, FakeScheduler())
    m.subscribe("k", seen.append, FakeScheduler())
    jobs.run()

    class Exploding:
        def error(self, message):
            raise SystemError("the log is gone")

        warning = info = error

    good_log = m._log
    m._log = Exploding()
    audio.fail_writes = AudioUnavailable("refused")
    m.change(level=10)
    broken.append(True)
    with pytest.raises(SystemError, match="the log is gone"):
        jobs.run()
    m._log, audio.fail_writes = good_log, None
    assert seen[-1].shown == Volume(45, False) and not seen[-1].pending
