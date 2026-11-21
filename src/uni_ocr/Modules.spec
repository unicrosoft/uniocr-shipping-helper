# -*- mode: python ; coding: utf-8 -*-
import os
from pathlib import Path
from PyInstaller.utils.hooks import collect_all, collect_data_files, collect_submodules

app = Path(SPECPATH)
entries = {'menu': ('workdori_entry.py', 'Workdori'),
           'ocr': ('ocr_entry.py', 'UniOCR-module'),
           'shipping': ('shipping_entry.py', 'ShippingHelper-module')}
mode = os.environ.get('UNI_MODULE_BUILD', 'menu')
if mode not in entries:
    raise ValueError('Unknown module build')
entry, name = entries[mode]
datas = [(str(app/'assets/uniocr.ico'), 'assets'),
         (str(app/'models/ch_PP-OCRv5_det_mobile.onnx'), 'models'),
         (str(app/'models/korean_PP-OCRv5_rec_mobile.onnx'), 'models'),
         (str(app/'models/manifest.json'), 'models'),
         (str(app/'THIRD_PARTY'), 'THIRD_PARTY')]
if mode=='menu':
    datas.append((str(app/'assets/workdori.ico'),'assets'))
    # The design package is resolved from current source, not an older installed
    # wheel. Fonts, SVGs and their redistribution notices travel together.
    datas.append((str(app.parents[1]/'libraries/uni-ui/src/uni_ui/design/resources'),
                  'uni_ui/design/resources'))
datas += collect_data_files('rapidocr')
pdf = collect_all('pypdfium2_raw')
datas += pdf[0]
legacy_probes = [p.stem for p in app.glob('*verification.py')
                 if p.stem not in ('module_verification', 'capture_verification')]
a = Analysis([str(app/entry)],
    pathex=[str(app), *[str(app.parents[1]/'libraries'/part/'src')
        for part in ('uniocr', 'uni-data', 'uni-ui', 'uni-desktop')]],
    binaries=pdf[1], datas=datas,
    hiddenimports=collect_submodules('rapidocr')+pdf[2],
    hookspath=[], hooksconfig={}, runtime_hooks=[],
    excludes=['app', 'shipping_app', *legacy_probes, 'PySide6.QtWebEngineCore',
              'PySide6.QtWebEngineWidgets', 'PySide6.QtNetwork', 'tkinter'],
    noarchive=False, optimize=0)
a.binaries = [entry for entry in a.binaries
              if Path(entry[0]).name.lower() not in {'icuuc.dll', 'icudt78.dll'}]
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], name=name,
    icon=str(app/('assets/workdori.ico' if mode=='menu' else 'assets/uniocr.ico')), version=str(app/'assets/ShippingHelper.version' if mode=='shipping' else app/'assets/Modules.version'),
    debug=False, bootloader_ignore_signals=False, strip=False, upx=True,
    upx_exclude=[], runtime_tmpdir=None, console=False, disable_windowed_traceback=False,
    argv_emulation=False, target_arch=None, codesign_identity=None, entitlements_file=None)
