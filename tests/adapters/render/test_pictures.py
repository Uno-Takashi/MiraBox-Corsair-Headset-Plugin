"""The pictures (adapters/render): sizes, the white-only look, and that every state draws something different."""

import base64
import io

from PIL import Image

from corsair_headset.adapters.render import KEY_SIZE, KNOB_SIZE, Picture, data_url, draw_key, draw_knob

STATES = [
    Picture("HS80", 45, percent=76),
    Picture("HS80", 100, percent=100, charging=True),
    Picture("HS80", 0, percent=1),
    Picture("HS80", 45, muted=True, percent=76),
    Picture("HS80", 45, headset_off=True),
    Picture("HS80", 20, percent=0, charging=True),
    Picture("Headset", None, note="NO OUTPUT"),
    Picture("Headset", None),
    Picture("A very long headset label", 45, percent=76),
    Picture("HS80", 46, percent=76, caption="VOLUME UP"),
]


def colours(img: Image.Image) -> set[tuple[int, int, int]]:
    data = img.tobytes()  # RGBA
    return {(data[i], data[i + 1], data[i + 2]) for i in range(0, len(data), 4) if data[i + 3] > 0}


def is_grey(rgb: tuple[int, int, int]) -> bool:
    return max(rgb) - min(rgb) <= 2


def test_knob_pictures():
    images = [draw_knob(p) for p in STATES]
    assert all(img.size == KNOB_SIZE and img.mode == "RGBA" for img in images)
    assert images[0].getpixel((2, 2))[3] == 0  # transparent: the control bar shows through
    assert all(is_grey(c) for img in images for c in colours(img))  # white only
    assert len({img.tobytes() for img in images}) == len(images)


def test_key_pictures():
    images = [draw_key(p) for p in STATES]
    assert all(img.size == KEY_SIZE for img in images)
    assert images[0].getpixel((2, 2)) == (0, 0, 0, 255)  # a black face
    assert all(is_grey(c) for img in images for c in colours(img))
    assert len({img.tobytes() for img in images}) == len(images)


def test_data_url():
    url = data_url(draw_knob(STATES[0]))
    assert url.startswith("data:image/png;base64,")
    img = Image.open(io.BytesIO(base64.b64decode(url.split(",", 1)[1])))
    assert img.size == KNOB_SIZE
