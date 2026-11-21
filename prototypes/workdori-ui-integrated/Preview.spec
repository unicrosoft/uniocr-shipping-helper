from pathlib import Path
import sys
from PyInstaller.utils.hooks import collect_submodules
here=Path(SPECPATH);root=here.parents[1]
steps={3:'workdori-reference-step3',5:'workdori-pallet-step5',6:'workdori-closing-step6',
       7:'workdori-calendar-step7',8:'workdori-journal-step8',9:'workdori-ocr-step9',10:'workdori-settings-step10'}
paths=[str(here),str(root/'libraries/uni-ui/src'),*[str(root/'prototypes'/v) for v in steps.values()]]
sys.path[:0]=paths
data=[(str(root/'libraries/uni-ui/src/uni_ui/design/resources'),'uni_ui/design/resources')]
for step,name in steps.items():
    folder=root/'prototypes'/name
    for filename in ('fixtures.py','memory_demo.py'):
        if (folder/filename).is_file():data.append((str(folder/filename),'preview_steps/'+str(step)))
data.append((str(root/'prototypes/workdori-calendar-step7/calendar_ui/assets'),'calendar_ui/assets'))
hidden=[]
for package in ('reference_ui','pallet_ui','closing_ui','calendar_ui','journal_ui','ocr_preview_ui','settings_preview_ui'):
    hidden+=collect_submodules(package)
a=Analysis([str(here/'app.py')],pathex=paths,datas=data,hiddenimports=hidden,
    excludes=['sqlite3','rapidocr','onnxruntime','PySide6.QtWebEngineCore','PySide6.QtWebEngineWidgets','PySide6.QtNetwork','tkinter'],
    hookspath=[],hooksconfig={},runtime_hooks=[],noarchive=False,optimize=0)
# Same established Qt packaging boundary as the production Modules.spec.
# Build-host Poppler ICU DLLs shadow Windows ICU exports and prevent QtCore loading.
a.binaries=[entry for entry in a.binaries if Path(entry[0]).name.lower() not in {'icuuc.dll','icudt78.dll'}]
pyz=PYZ(a.pure)
exe=EXE(pyz,a.scripts,a.binaries,a.datas,[],name='Workdori-UI-Review',console=False,
        icon=str(root/'src/uni_ocr/assets/workdori.ico'),upx=False)
