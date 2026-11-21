"""Same-state screenshots before and after the shared-part extraction."""
from pathlib import Path
import sys,json
ROOT=Path(__file__).resolve().parents[2];OUT=ROOT/'output/design/workdori-parts-v1-20261120'
def audit(event,args):
 if event in ('sqlite3.connect','socket.connect'):raise RuntimeError('UI-only test')
sys.addaudithook(audit)
sys.path.insert(0,str(ROOT/'prototypes/workdori-date-center-v13'));import app as ui
from PySide6.QtWidgets import QApplication,QPushButton,QTableWidget
from PySide6.QtGui import QFont
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
app=QApplication([]);ui.load_fonts();f=QFont('Pretendard');f.setPixelSize(18);app.setFont(ui.tabular(f))
phase=sys.argv[1];dest=OUT/phase;dest.mkdir(exist_ok=True);checks=[]
def settle():
 for _ in range(3):app.processEvents();QTest.qWait(20)
for code in ui.SCREENS:
 s=ui.Surface();s.setWindowFlags(Qt.WindowType.Window|Qt.WindowType.FramelessWindowHint);s.show();s.setFixedSize(1920,1080);s.show_screen(code);settle()
 for t in s.findChildren(QTableWidget):
  if t.isVisibleTo(s) and t.rowCount():t.selectRow(0)
 if s.dialog:
  QApplication.setActiveWindow(s.dialog);s.dialog.activateWindow();s.dialog.findChild(QPushButton,'closeDialog').setFocus()
 else:QApplication.setActiveWindow(s);s.activateWindow();s.setFocus()
 settle()
 files=[(code,s)]
 if s.dialog:files.append((code+'-dialog',s.dialog))
 for name,w in files:
  im=w.grab().toImage();im.save(str(dest/(name+'.png')))
  if phase=='after':
   from PySide6.QtGui import QImage
   checks.append(dict(name=name+' identical pixels',passed=im==QImage(str(OUT/'before'/(name+'.png')))))
 if s.dialog:s.dialog.reject();settle()
 s.editor_dirty=s.comment_dirty=False;s.close();s.deleteLater();settle()
if phase=='after':
 (OUT/'pixel-result.json').write_text(json.dumps({'checks':checks,'passed':sum(c['passed'] for c in checks),'failed':sum(not c['passed'] for c in checks),'platform':app.platformName(),'scale':1},indent=2),encoding='utf-8')
 print('passed',sum(c['passed'] for c in checks),'failed',[c['name'] for c in checks if not c['passed']])
else:print('baseline',len(list(dest.glob('*.png'))))
