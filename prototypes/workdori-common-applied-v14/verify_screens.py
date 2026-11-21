"""All 29 native Windows screens: data/geometry preservation and live part usage."""
from pathlib import Path
import sys,json,hashlib,ctypes
ROOT=Path(__file__).resolve().parents[2];OUT=ROOT/'output/design/workdori-common-applied-20261120';OUT.mkdir(exist_ok=True)
def audit(event,args):
 if event in ('sqlite3.connect','socket.connect'):raise RuntimeError('UI prototype only')
sys.addaudithook(audit)
import app as ui
from PySide6.QtCore import Qt,QPoint
from PySide6.QtGui import QFont,QImage
from PySide6.QtWidgets import QApplication,QPushButton,QDateEdit,QLineEdit,QPlainTextEdit,QComboBox,QCheckBox,QTableWidget,QCalendarWidget,QWidget
from PySide6.QtTest import QTest
from workdori_ui_v14 import CalendarPopup
from PIL import Image
app=QApplication([]);ui.load_fonts();f=QFont('Pretendard');f.setPixelSize(18);app.setFont(ui.tabular(f));checks=[];scenes=[]
def settle():
 for _ in range(4):app.processEvents();QTest.qWait(20)
def check(name,ok):
 checks.append({'name':name,'passed':bool(ok)})
 if not ok:print('FAIL',name,flush=True)
def popup_descendant(w):
 p=w
 while p is not None:
  if isinstance(p,QCalendarWidget):return True
  p=p.parentWidget()
 return False
def inputs(root):
 result=[]
 for w in root.findChildren(QWidget):
  if popup_descendant(w):continue
  if isinstance(w,QDateEdit):result.append(('date',w.date().toString('yyyy-MM-dd'),w.minimumDate().toString('yyyy-MM-dd'),w.maximumDate().toString('yyyy-MM-dd'),w.displayFormat(),w.isEnabled()))
  elif isinstance(w,QLineEdit):result.append(('line',w.text(),w.isReadOnly(),w.isEnabled()))
  elif isinstance(w,QPlainTextEdit):result.append(('memo',w.toPlainText(),w.isReadOnly(),w.isEnabled()))
  elif isinstance(w,QComboBox):result.append(('combo',tuple(w.itemText(i) for i in range(w.count())),w.currentIndex(),w.isEnabled()))
  elif isinstance(w,QCheckBox):result.append(('check',w.text(),w.isChecked(),w.isEnabled()))
 return result
def dialog_signature(d):return (d.windowTitle(),d.message.text(),[(k,b.text(),b.isEnabled()) for k,b in d.buttons.items()]) if d else None
def setup(cls,code):
 s=cls();s.setWindowFlags(Qt.WindowType.Window|Qt.WindowType.FramelessWindowHint);s.move(0,0);s.show();s.setFixedSize(1920,1080);s.show_screen(code);settle()
 for t in s.findChildren(QTableWidget):
  if t.isVisibleTo(s) and not popup_descendant(t) and t.rowCount():t.selectRow(0)
 for d in s.findChildren(QDateEdit):d.lineEdit().deselect()
 if s.dialog:s.dialog.activateWindow();s.dialog.findChild(QPushButton,'closeDialog').setFocus()
 else:s.activateWindow();s.setFocus()
 settle();return s
def capture(s,folder,code):
 folder.mkdir(exist_ok=True);s.grab().save(str(folder/(code+'.png')))
 if s.dialog:
  s.dialog.grab().save(str(folder/(code+'-dialog.png')))
  im=Image.open(folder/(code+'.png')).convert('RGB');part=Image.open(folder/(code+'-dialog.png')).convert('RGB');p=s.dialog.mapToGlobal(QPoint())-s.mapToGlobal(QPoint());im.paste(part,(p.x(),p.y()));im.save(folder/(code+'-composed.png'))
def clean(s):
 if s.dialog:s.dialog.reject();settle()
 s.editor_dirty=s.comment_dirty=False;s.close();s.deleteLater();settle()
for code in ui.SCREENS:
 old=setup(ui.base.Surface,code);before_inputs=inputs(old.stack.currentWidget());before_dialog=dialog_signature(old.dialog)
 dates=[d for d in old.findChildren(QDateEdit) if d.isVisibleTo(old)];before_dates=[(d.geometry().getRect(),d.lineEdit().geometry().getRect(),d.date()) for d in dates];capture(old,OUT/'before',code);clean(old)
 new=setup(ui.Surface,code);capture(new,OUT/'after',code);check(code+' main screen pixels unchanged',QImage(str(OUT/'before'/(code+'.png')))==QImage(str(OUT/'after'/(code+'.png'))));check(code+' input values conditions unchanged',before_inputs==inputs(new.stack.currentWidget()));check(code+' prompt wording actions unchanged',before_dialog==dialog_signature(new.dialog))
 dates=[d for d in new.findChildren(QDateEdit) if d.isVisibleTo(new)];check(code+' date fields geometry values unchanged',before_dates==[(d.geometry().getRect(),d.lineEdit().geometry().getRect(),d.date()) for d in dates]);check(code+' all created date popups adopted',all(isinstance(d.calendarWidget(),CalendarPopup) for d in new.findChildren(QDateEdit)))
 if new.dialog:
  d=new.dialog;check(code+' prompt adopted',hasattr(d,'_content_presentation'));check(code+' prompt content visible',d.message.height()>=d.message.heightForWidth(d.message.width()));check(code+' prompt inside canvas',d.width()<=1920 and d.height()<=1080)
 scenes.append({'code':code,'title':ui.SCREENS[code][1],'date_fields':len(dates),'dialog_size':list(new.dialog.size().toTuple()) if new.dialog else None});clean(new)
 print(code,'checked',flush=True)
report={'checks':checks,'passed':sum(c['passed'] for c in checks),'failed':sum(not c['passed'] for c in checks),'scenes':scenes,'platform':app.platformName(),'scale':1,'capture_method':'native Qt widget grab; dialogs composited at their actual relative coordinates on separate review pages'}
(OUT/'screens-result.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8');print('TOTAL',report['passed'],report['failed']);raise SystemExit(bool(report['failed']))
