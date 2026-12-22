"""Run the end-to-end scenarios (tests/e2e/test_e2e.py) against the packaged exe instead of main.py.

    uv run python scripts/exe_smoke.py [path/to/CorsairHeadset.exe]   (CorsairHeadset on macOS and Linux)

1. The simulated receiver and audio system: turns the knob, presses it and the keys, lists devices and outputs.
2. The simulated receiver with the real audio system: a knob appears and the outputs are listed (reads only).
   This shows that the frozen exe loads its audio binding (comtypes on Windows, ctypes CoreAudio on macOS).

Needs no hardware. Fails if PyInstaller left out a module the plugin loads at run time.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import tests.e2e.test_e2e as e2e  # noqa: E402


def main() -> int:
    name = "CorsairHeadset.exe" if sys.platform == "win32" else "CorsairHeadset"
    exe = (Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "dist" / name).resolve()
    if not exe.exists():
        print(f"{exe} not found: build it first (uv run pyinstaller --noconfirm main.spec)", file=sys.stderr)
        return 2

    def command(port: int) -> list[str]:
        return [str(exe), *e2e.plugin_command(port)[2:]]

    e2e.scenario(command, cwd=exe.parent)
    print("exe end-to-end (simulated receiver and audio): OK")
    e2e.audio_check(command, cwd=exe.parent)
    print("exe audio binding (real audio system, read only): OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
