"""Run the built command line against the simulator, and list the real outputs: a smoke test of the PyInstaller build.

    uv run python scripts/cli_smoke.py [path/to/corsair-headset[.exe]]

Needs no hardware. Fails if the binary does not start, PyInstaller left out a module, or an exit code is wrong. The
last check lists the system's real audio outputs (reads only): it shows that the frozen binary loads its audio
binding on Windows and macOS (a machine whose audio system refuses, exit 7, still passes unless the binding is
missing), and answers "not supported" (exit 5) on Linux.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NAME = "corsair-headset.exe" if sys.platform == "win32" else "corsair-headset"


def main() -> int:
    exe = (Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "dist" / NAME).resolve()
    if not exe.exists():
        print(f"{exe} not found: build it first (uv run pyinstaller --noconfirm cli.spec)", file=sys.stderr)
        return 2
    env = {k: v for k, v in os.environ.items() if k != "CORSAIR_HEADSET_SIMULATOR"}

    def run(*args: str) -> subprocess.CompletedProcess:
        return subprocess.run([str(exe), *args], capture_output=True, text=True, timeout=120, env=env)

    def cli(*args: str) -> subprocess.CompletedProcess:
        return run("--simulator", *args)

    real_outputs = 0 if sys.platform in ("win32", "darwin") else 5
    checks = [
        ("version", run("--version"), 0),
        ("list", cli("list", "--json"), 0),
        ("status", cli("status", "--json"), 0),
        ("volume", cli("volume", "30", "--json"), 0),
        ("refused", cli("volume", "101"), 6),
        ("mute", cli("mute", "on"), 0),
        ("outputs (real, read only)", run("outputs", "--json"), real_outputs),
    ]
    outputs = checks[6][1]
    if real_outputs == 0 and outputs.returncode == 7 and "audio binding missing" not in outputs.stderr:
        # The binding loaded, but this machine's audio system refused (a CI runner without audio): that is enough.
        print(f"note: the audio system answered: {outputs.stderr.strip()}")
        checks[6] = (checks[6][0], outputs, 7)
    failed = False
    for name, result, want in checks:
        ok = result.returncode == want
        failed |= not ok
        print(f"{'ok  ' if ok else 'FAIL'} {name}: exit {result.returncode} {result.stdout.strip()[:80]!r}")
        if not ok:
            print(result.stderr, file=sys.stderr)
    if not failed:
        assert json.loads(checks[1][1].stdout)[0]["name"] == "HS80 (receiver)"
        status = json.loads(checks[2][1].stdout)
        assert status["battery"]["percent"] == 76 and status["volume"] == 45
        assert json.loads(checks[3][1].stdout)["volume"] == 30
        if checks[6][1].returncode == 0 and real_outputs == 0:
            assert isinstance(json.loads(checks[6][1].stdout), list)
        print("command line smoke test: OK")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
