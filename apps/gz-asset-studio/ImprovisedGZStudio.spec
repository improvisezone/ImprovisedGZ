# -*- mode: python ; coding: utf-8 -*-
import os
from PyInstaller.utils.hooks import collect_all

datas = [('vendor/deca', 'deca'), ('resources', 'resources')]
# Package the loader DLL that ships in this repo (loader/xinput9_1_0.dll), or
# the ModDev build output when built from a full ModDev checkout.
_loader_dll = os.path.normpath(os.path.join(SPECPATH, '..', '..', 'loader', 'xinput9_1_0.dll'))
if not os.path.isfile(_loader_dll):
    _loader_dll = os.path.normpath(os.path.join(SPECPATH, '..', 'gz-mod-loader', 'dist', 'xinput9_1_0.dll'))
if os.path.isfile(_loader_dll):
    datas.append((_loader_dll, 'gz-mod-loader'))
# ApexPredator goes inside the single-file exe and is unpacked next to the
# other bundled files at start. It is not in this repo: download it separately
# and set APEXPREDATOR_DIR (build-studio.ps1 does this for you).
_apex = os.environ.get('APEXPREDATOR_DIR', '').strip()
if not _apex:
    _apex = os.path.normpath(os.path.join(SPECPATH, '..', '..', 'tools', 'apexpredator'))
if not os.path.isfile(os.path.join(_apex, 'ApexPredator.exe')):
    raise SystemExit('ApexPredator not found in ' + _apex + ' (set APEXPREDATOR_DIR or pass -ApexPredatorDir to build-studio.ps1)')
datas.append((_apex, 'apexpredator'))
binaries = []
hiddenimports = []
tmp_ret = collect_all('numba')
datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]
tmp_ret = collect_all('llvmlite')
datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]
tmp_ret = collect_all('numpy')
datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]
hiddenimports += ['gz_backends', 'gz_mods', 'gz_pack', 'gz_scripts', 'gz_graph', 'gz_graph_editor']


a = Analysis(
    ['gz_asset_studio.py'],
    pathex=['vendor'],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['matplotlib', 'pandas', 'tzdata', 'IPython', 'pytest'],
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
    name='ImprovisedGZStudio',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
