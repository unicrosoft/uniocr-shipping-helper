# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_data_files
from PyInstaller.utils.hooks import collect_submodules
from PyInstaller.utils.hooks import collect_all
from pathlib import Path

datas = [('assets/uniocr.ico','assets'), ('models/ch_PP-OCRv5_det_mobile.onnx', 'models'),
         ('models/korean_PP-OCRv5_rec_mobile.onnx', 'models'),
         ('models/manifest.json', 'models'), ('THIRD_PARTY', 'THIRD_PARTY')]
binaries = []
hiddenimports = []
datas += collect_data_files('rapidocr')
hiddenimports += collect_submodules('rapidocr')
tmp_ret = collect_all('pypdfium2_raw')
datas += tmp_ret[0]; binaries += tmp_ret[1]; hiddenimports += tmp_ret[2]


a = Analysis(
    ['app.py'],
    pathex=[str(Path(SPECPATH).parents[1] / 'libraries' / name / 'src')
            for name in ('uniocr', 'uni-data', 'uni-ui', 'uni-desktop')],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['PySide6.QtWebEngineCore', 'PySide6.QtWebEngineWidgets', 'PySide6.QtNetwork', 'tkinter'],
    noarchive=False,
    optimize=0,
)
# Qt uses the Windows ICU API. A developer tool's PATH can cause PyInstaller
# to bundle Poppler's incompatible ICU under the same DLL name. Use OS ICU.
a.binaries = [entry for entry in a.binaries
              if Path(entry[0]).name.lower() not in {'icuuc.dll', 'icudt78.dll'}]
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='UniOCR',
    icon='assets/uniocr.ico',
    version='assets/ShippingHelper.version',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
