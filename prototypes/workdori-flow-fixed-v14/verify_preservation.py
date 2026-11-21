"""Compare unaffected screens and dialog contracts with the retained prototype."""
from pathlib import Path
import sys,json
ROOT=Path(__file__).resolve().parents[2];OUT=ROOT/'output/design/workdori-flow-fixes-20261120'
def audit(event,args):
    if event in ('sqlite3.connect','socket.connect'):raise RuntimeError('Synthetic UI only')
sys.addaudithook(audit)
import app as ui
from PySide6.QtWidgets import QApplication,QDateEdit
from PySide6.QtGui import QFont
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
app=QApplication([]);ui.load_fonts();font=QFont('Pretendard');font.setPixelSize(18);app.setFont(ui.tabular(font));checks=[]
def settle():
    for _ in range(5):app.processEvents();QTest.qWait(10)
def check(name,ok):checks.append(dict(name=name,passed=bool(ok)))
def sig(d):return (d.windowTitle(),d.message.text(),[(key,b.text(),b.isEnabled()) for key,b in d.buttons.items()]) if d else None
def snapshot(cls,code):
    s=cls();s.setWindowFlags(Qt.WindowType.FramelessWindowHint);s.resize(1920,1080);s.show();s.show_screen(code);settle()
    image=s.grab().toImage();dialog=sig(s.dialog)
    dates=[(d.date().toString('yyyy-MM-dd'),d.displayFormat()) for d in s.findChildren(QDateEdit)]
    if code in ('N02','N05'):
        name='before' if cls is ui.base.Surface else 'after';folder=OUT/'comparison';folder.mkdir(exist_ok=True);image.save(str(folder/(code+'-'+name+'.png')))
    if s.dialog:s.dialog.reject();settle()
    s.editor_dirty=s.comment_dirty=False;s.close();s.deleteLater();settle();return image,dialog,dates
for code in ui.SCREENS:
    old,old_dialog,old_dates=snapshot(ui.base.Surface,code);new,new_dialog,new_dates=snapshot(ui.Surface,code)
    # N04 now shows only the selected record; N06 starts an edited record. Their data binding was explicitly changed.
    if code not in ('N04','N06'):check(code+' unaffected full-size canvas unchanged',old==new)
    check(code+' existing dialog wording and button contract unchanged',old_dialog==new_dialog)
    check(code+' date values and display formats unchanged',old_dates==new_dates)
    print(code,flush=True)
result={'platform':app.platformName(),'method':'offscreen 1920x1080 widget comparison; not desktop screenshots','checks':checks,'passed':sum(c['passed'] for c in checks),'failed':sum(not c['passed'] for c in checks)}
(OUT/'preservation-result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps({k:result[k] for k in ('passed','failed')}));raise SystemExit(bool(result['failed']))
