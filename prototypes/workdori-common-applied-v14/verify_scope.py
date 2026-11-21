from pathlib import Path
import sys,json,hashlib,ctypes,shutil
root=Path.cwd();out=root/'output/design/workdori-common-applied-20261120';before=json.loads((out/'before.json').read_text(encoding='utf-8'));sys.path.insert(0,str(root/'scripts'));from module_manifest import manifest
changed=[p for p,h in before['previous'].items() if hashlib.sha256((root/p).read_bytes()).hexdigest()!=h]
assert [Path(p).as_posix() for p in changed]==['prototypes/workdori_prompt_compact/dialogs.py'],changed
assert manifest(root)==before['product']
sys.path.insert(0,str(root/'prototypes/workdori-common-applied-v14'));import app as ui
from PySide6.QtWidgets import QApplication
app=QApplication([]);ui.load_fonts();s=ui.Surface();s.show();app.processEvents();dpi=ctypes.windll.user32.GetDpiForWindow;dpi.argtypes=[ctypes.c_void_p];dpi.restype=ctypes.c_uint
env={'platform':app.platformName(),'dpi':dpi(int(s.winId())),'dpr':s.screen().devicePixelRatio(),'screen':list(s.screen().size().toTuple()),'canvas':list(s.size().toTuple())};assert env=={'platform':'windows','dpi':96,'dpr':1.0,'screen':[1920,1080],'canvas':[1920,1080]};s.close()
shutil.copyfile(root/'output/design/workdori-prompt-compact-20261120/test-result.json',out/'compact-regression-result.json')
report={'product_unchanged':True,'previous_files':len(before['previous']),'changed_existing_file':changed,'approved_prompt_refactor':'Shared style/layout controller extracted; old source archived in source-before; narrow 47 checks passed with original dimensions','environment':env,'not_verified':['other scales','responsive layout','other PC','official EXE','business data']}
(out/'scope-result.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(report,ensure_ascii=False))
