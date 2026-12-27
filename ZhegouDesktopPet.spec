# -*- mode: python ; coding: utf-8 -*-

import json
from pathlib import Path


def theme_data(directory):
    """按清单收录运行资源，排除本地试作主题和旧帧。"""
    manifest = json.loads((directory / 'animations.json').read_text(encoding='utf-8'))
    names = {'animations.json'}
    if (directory / 'theme.json').is_file():
        names.add('theme.json')
    for clip in manifest.values():
        names.update(clip['frames'])
    return [(str(directory / name), str((directory / name).parent)) for name in sorted(names)]


assets = Path('assets/local/zhegou')
release_data = theme_data(assets) + theme_data(assets / 'themes/winter')
release_data += theme_data(assets / 'themes/chef')

a = Analysis(
    ['main.py'],
    pathex=[],
    binaries=[],
    datas=release_data,
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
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
    name='ZhegouDesktopPet',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
