# -*- mode: python ; coding: utf-8 -*-
# PyInstaller build of the plugin executable: uv run pyinstaller --noconfirm main.spec
# The name must match CodePathWin / CodePathMac in com.unotakashi.corsairheadset.sdPlugin/manifest.json.
# `hid` and the audio adapters are imported lazily, hence the hidden imports; on Windows the audio adapter needs
# comtypes, with the interfaces declared statically in adapters/audio/windows_api.py (no generated modules).

import sys

hidden = [
    'hid',
    'PIL.ImageFont',
    'corsair_headset.adapters.audio.windows',
    'corsair_headset.adapters.audio.macos',
    'corsair_headset.adapters.audio.unsupported',
]
if sys.platform == 'win32':
    hidden += ['comtypes', 'corsair_headset.adapters.audio.windows_api']

a = Analysis(
    ['main.py'],
    pathex=['src'],
    binaries=[],
    datas=[],
    hiddenimports=hidden,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['tkinter'],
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
    name='CorsairHeadset',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    runtime_tmpdir=None,
    # No console window on Windows. On macOS a windowed one-file build is deprecated by PyInstaller (it
    # wants an .app bundle); Stream Dock starts the binary itself, so no Terminal window opens there either.
    console=sys.platform != 'win32',
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
