# -*- mode: python ; coding: utf-8 -*-
# PyInstaller build of the command line: uv run pyinstaller --noconfirm cli.spec
# -> dist/corsair-headset on Linux and macOS, dist/corsair-headset.exe on Windows (build on each system: PyInstaller
# does not cross-compile). The `hid` module comes from the hidapi wheel, which carries its native code (and, on
# Linux, the shared libraries it links against, which PyInstaller collects); it and the audio adapters are imported
# lazily, hence the hidden imports. The command line needs neither Pillow nor the WebSocket client.

import sys

hidden = [
    'hid',
    'corsair_headset.adapters.audio.windows',
    'corsair_headset.adapters.audio.macos',
    'corsair_headset.adapters.audio.unsupported',
]
if sys.platform == 'win32':
    hidden += ['comtypes', 'corsair_headset.adapters.audio.windows_api']

a = Analysis(
    ['cli.py'],
    pathex=['src'],
    binaries=[],
    datas=[],
    hiddenimports=hidden,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['tkinter', 'PIL', 'websocket', 'websockets'],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='corsair-headset',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    runtime_tmpdir=None,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
