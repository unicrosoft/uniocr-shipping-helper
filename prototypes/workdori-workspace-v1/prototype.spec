# UI-only packaging. No application modules, models or business files.
from pathlib import Path

prototype = Path(SPECPATH)
project = prototype.parents[1]
a = Analysis([str(prototype/'workspace.py')], pathex=[str(prototype)],
    binaries=[], datas=[], hiddenimports=[], hookspath=[], hooksconfig={}, runtime_hooks=[],
    excludes=['PySide6.QtNetwork', 'PySide6.QtWebEngineCore', 'PySide6.QtWebEngineWidgets', 'tkinter'],
    noarchive=False, optimize=0)
# Qt6Core imports the unversioned Windows ICU API. The developer PATH also has
# Poppler's ICU78, whose suffixed exports are incompatible (20 missing imports).
# Use the Windows system ICU already used by source Qt; never bundle Poppler ICU.
a.binaries = [entry for entry in a.binaries if Path(entry[0]).name.lower() not in {'icuuc.dll', 'icudt78.dll'}]
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], name='Workdori-UI-Prototype-01',
    icon=str(project/'src/uni_ocr/assets/uniocr.ico'), debug=False,
    bootloader_ignore_signals=False, strip=False, upx=True, console=False)
