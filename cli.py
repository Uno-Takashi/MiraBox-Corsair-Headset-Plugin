"""Entry point of the `corsair-headset` command line (PyInstaller: cli.spec) and of `python cli.py`.

The command line itself is src/corsair_headset/adapters/cli/app.py.
"""

from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "src"))

from corsair_headset.adapters.cli.app import run  # noqa: E402

if __name__ == "__main__":
    run()
