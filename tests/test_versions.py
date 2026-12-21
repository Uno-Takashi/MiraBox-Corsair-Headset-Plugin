"""One version everywhere: pyproject.toml, the plugin's manifest.json and corsair_headset._version."""

import json
import tomllib
from pathlib import Path

from corsair_headset import __version__

ROOT = Path(__file__).resolve().parents[1]


def test_versions_agree():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]["version"]
    manifest = json.loads((ROOT / "com.unotakashi.corsairheadset.sdPlugin" / "manifest.json").read_text("utf-8"))
    assert __version__ == project == manifest["Version"]
