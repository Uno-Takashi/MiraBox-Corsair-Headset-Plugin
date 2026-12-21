"""The presenter: View -> Picture."""

from corsair_headset.adapters.render import draw_key
from corsair_headset.adapters.streamdock import presenter
from corsair_headset.application.monitor import BatteryView, View, VolumeView
from corsair_headset.domain.audio import Volume
from corsair_headset.domain.battery import OFF, Battery
from tests.factories import headset_endpoint, make_device

HS = headset_endpoint(1)
DEVICE = make_device()
ON = Battery(True, 760, 2)
LEVEL = Volume(45, False)


def view(battery=ON, volume=LEVEL, **volume_view):
    return View(BatteryView(DEVICE, battery), VolumeView(HS, volume, **volume_view))


def test_a_reading():
    p = presenter.picture(view())
    assert (p.label, p.volume, p.muted, p.percent, p.charging, p.headset_off, p.note) == (
        "HS80",
        45,
        False,
        76,
        False,
        False,
        "",
    )


def test_labels():
    assert presenter.picture(view(), "headset").label == "Headset"
    assert presenter.picture(view(), "model").label == "HS80"
    assert presenter.picture(View()).label == "Headset"  # no device yet


def test_charging_muted_pending_and_off():
    assert presenter.picture(view(Battery(True, 1000, 3))).charging  # full on the cable: the bolt
    assert presenter.picture(view(volume=Volume(45, True))).muted
    assert presenter.picture(view(pending=Volume(47, False))).volume == 47
    p = presenter.picture(view(OFF))
    assert p.headset_off and p.percent is None


def test_notes():
    assert presenter.picture(View()).note == ""  # nothing read yet
    assert presenter.picture(View(volume=VolumeView(error="x", no_output=True))).note == "NO OUTPUT"
    assert presenter.picture(View(volume=VolumeView(error="linux", supported=False))).note == "NO VOLUME"
    assert presenter.picture(View(volume=VolumeView(error="refused"))).note == "AUDIO ERROR"


def test_image_url_with_a_caption():
    url = presenter.image_url(draw_key, view(), "model", "VOLUME UP")
    assert url.startswith("data:image/png;base64,") and url != presenter.image_url(draw_key, view(), "model")
