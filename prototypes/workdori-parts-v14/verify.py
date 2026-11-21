"""Native 100% review and narrow regression checks for the two v1.4 parts."""
from pathlib import Path
import sys,json,hashlib,ctypes
ROOT=Path(__file__).resolve().parents[2];OUT=ROOT/'output/design/workdori-parts-v14-20261120';CAP=OUT/'captures';CAP.mkdir(exist_ok=True)
sys.path.insert(0,str(ROOT/'prototypes'));sys.path.insert(0,str(ROOT/'scripts'))
def audit(event,args):
 if event in ('sqlite3.connect','socket.connect'):raise RuntimeError('UI-only validation')
sys.addaudithook(audit)
from workdori_ui_v14 import CalendarPopup,install_calendar,Prompt
from workdori_ui import date_edit as old_date_edit
from workdori_ui.dialogs import Prompt as OldPrompt
from workdori_ui.theme import stylesheet,COLORS as C
from workdori_ui.assets import load_fonts,tabular
from workdori_ui.dates import align_dates
from workdori_ui.layout import normalize_layout
from workdori_ui.presentation import apply_typography
from PySide6.QtCore import Qt,QDate,QPoint
from PySide6.QtGui import QFont,QFontInfo
from PySide6.QtWidgets import QApplication,QWidget,QToolButton,QPushButton,QLabel,QTableView,QSpinBox
from PySide6.QtTest import QTest
from PySide6.QtCore import qVersion
from module_manifest import manifest
app=QApplication([]);load_fonts();f=QFont('Pretendard');f.setPixelSize(18);app.setFont(tabular(f));checks=[];measure=[];TODAY=QDate(2026,11,20)
host=QWidget();host.setStyleSheet(stylesheet());host.setWindowFlags(Qt.WindowType.Window|Qt.WindowType.FramelessWindowHint);host.resize(1000,700);host.move(100,100);host.show()
def settle():
 for _ in range(3):app.processEvents();QTest.qWait(20)
def check(name,ok):
 checks.append({'name':name,'passed':bool(ok)})
 if not ok:print('FAIL',name)
def grab(name,w):settle();w.grab().save(str(CAP/(name+'.png')))
def cal(*,selected=QDate(2026,11,30),disabled=False):
 c=CalendarPopup(today_provider=lambda:TODAY);c.setSelectedDate(selected);c.setCurrentPage(2026,11);c.setEnabled(not disabled);c.show();settle();return c
# Original actual popup, under the same existing parent theme and font.
d=old_date_edit(QDate(2026,11,30).toPython());d.setParent(host);d.move(24,24);d.setFixedSize(240,48);d.show();settle();align_dates(d);host.setFocus();grab('date-before',d)
QTest.mouseClick(d,Qt.MouseButton.LeftButton,pos=QPoint(d.width()-16,d.height()//2));settle();grab('calendar-before',d.calendarWidget());d.calendarWidget().hide()
for name,selected,disabled in [('normal',QDate(2026,11,30),False),('selected',QDate(2026,11,25),False),('today',TODAY,False),('disabled',QDate(2026,11,30),True)]:
 c=cal(selected=selected,disabled=disabled);grab('calendar-'+name,c)
 view=c.findChild(QTableView,'qt_calendar_calendarview');prev=c.findChild(QToolButton,'qt_calendar_prevmonth');nxt=c.findChild(QToolButton,'qt_calendar_nextmonth')
 check(name+' calendar date retained',c.selectedDate()==selected);check(name+' palette excludes purple header','#800080' not in c.styleSheet() and C['selected'] in c.styleSheet());check(name+' Pretendard 18px',QFontInfo(c.font()).family()=='Pretendard' and c.font().pixelSize()==18)
 check(name+' 48px nav buttons',prev.height()==nxt.height()==48);check(name+' Lucide icons',not prev.icon().isNull() and not nxt.icon().isNull() and prev.arrowType()==Qt.ArrowType.NoArrow)
 check(name+' weekday/header fit',all(w.geometry().left()>=0 and w.geometry().right()<c.width() for w in c.findChildren(QToolButton) if w.isVisibleTo(c)))
 measure.append({'name':name,'size':list(c.size().toTuple()),'selected':selected.toString('yyyy-MM-dd'),'today_fixture':TODAY.toString('yyyy-MM-dd')})
 c.close();c.deleteLater();settle()
c=cal();normal=c.cell_style(QDate(2026,11,19));today=c.cell_style(TODAY);selected=c.cell_style(QDate(2026,11,30));check('normal today selected have distinct states',not normal['today'] and today['today'] and today['border']==C['blue'] and selected['background']==C['blue'] and selected['foreground']=='#FFFFFF')
nxt=c.findChild(QToolButton,'qt_calendar_nextmonth');prev=c.findChild(QToolButton,'qt_calendar_prevmonth');value=c.selectedDate();nxt.click();settle();check('next month uses Qt navigation',(c.yearShown(),c.monthShown())==(2026,12));prev.click();settle();check('previous month returns without changing selection',c.monthShown()==11 and c.selectedDate()==value)
view=c.findChild(QTableView,'qt_calendar_calendarview');view.setFocus();QTest.keyClick(view,Qt.Key.Key_Left);settle();check('keyboard date selection preserved',c.selectedDate()==value.addDays(-1))
c.setEnabled(False);value=c.selectedDate();QTest.keyClick(view,Qt.Key.Key_Left);nxt.click();settle();check('disabled calendar ignores keyboard and nav',c.selectedDate()==value and c.monthShown()==11);c.close();c.deleteLater()
# Actual QDateEdit attachment: unchanged value, range, format and signals.
d.setDateRange(QDate(2020,1,1),QDate(2030,12,31));signals=[];d.dateChanged.connect(lambda value:signals.append(value));before=(d.date(),d.minimumDate(),d.maximumDate(),d.displayFormat(),d.size())
popup=install_calendar(d,today_provider=lambda:TODAY);settle();after=(d.date(),d.minimumDate(),d.maximumDate(),d.displayFormat(),d.size());check('popup install preserves value range format size',before==after);check('popup install emits no date change',not signals);check('install is idempotent',install_calendar(d) is popup)
d.lineEdit().deselect();host.setFocus();grab('date-after',d)
for h in (44,48):
 d.setFixedSize(240,h);settle();align_dates(d);settle();e=d.lineEdit();check(f'height {h} date editor centered',abs(e.y()+(e.height()-1)/2-(d.height()-1)/2)<.01)
d.setFixedSize(240,48);QTest.mouseClick(d,Qt.MouseButton.LeftButton,pos=QPoint(d.width()-16,24));settle();check('real date popup opens v14',popup.isVisible() and isinstance(d.calendarWidget(),CalendarPopup));grab('calendar-attached',popup)
view=popup.findChild(QTableView,'qt_calendar_calendarview');view.setFocus();QTest.keyClick(view,Qt.Key.Key_Left);settle();wanted=QDate(2026,11,29);check('keyboard in popup selects intended day',popup.selectedDate()==wanted)
QTest.mouseClick(view.viewport(),Qt.MouseButton.LeftButton,pos=view.visualRect(view.currentIndex()).center());settle();check('mouse confirm updates date input',d.date()==wanted and not popup.isVisible());check('date storage format retained',d.date().toString('yyyy-MM-dd')=='2026-11-29' and d.displayFormat()=='yyyy.MM.dd')
# Range constraints remain Qt-owned.
d.setDateRange(QDate(2026,11,10),QDate(2026,11,30));check('outside min max renders disabled',not popup.cell_style(QDate(2026,11,9))['enabled']);popup.setSelectedDate(QDate(2026,12,1));check('range prevents invalid selection',popup.selectedDate()<=d.maximumDate())
ACTIONS=(('계속 편집','continue'),('저장하고 이동','save'))
BODY='저장하지 않은 변경 사항이 있습니다.\n변경 내용을 저장하고 이동할까요?'
ERROR='저장 실패 안내 예시\n저장할 폴더에 쓸 수 없습니다. 입력 내용은 유지됩니다.\n폴더의 쓰기 가능 여부를 확인한 후 다시 시도해 주세요.'
def prompt(cls,state):
 p=cls(host,'저장하지 못했습니다' if state=='error' else '변경 사항 확인',ERROR if state=='error' else BODY,ACTIONS)
 if cls is OldPrompt:
  p.resize(800,320);p.setStyleSheet(stylesheet())
  for w in [p,*p.findChildren(QWidget)]:normalize_layout(w)
  for b in p.findChildren(QPushButton):b.setFixedSize(48,48) if b.objectName()=='closeDialog' else b.setMinimumHeight(48)
 p.buttons['save'].setEnabled(state!='disabled');p.open();settle();apply_typography(p,calendar_type=());p.activateWindow()
 if state=='focus':p.buttons['save'].setFocus(Qt.FocusReason.TabFocusReason)
 else:p.setFocus()
 settle();return p
old=prompt(OldPrompt,'normal');grab('dialog-before',old)
measure.append({'prompt':'before','title_px':next(w for w in old.findChildren(QLabel) if w.property('role')=='section').font().pixelSize(),'body_px':old.message.font().pixelSize(),'buttons':{k:{'px':b.font().pixelSize(),'weight':b.font().weight(),'height':b.height()} for k,b in old.buttons.items()}});old.reject();settle()
for state in ('normal','focus','disabled','error'):
 p=prompt(Prompt,state);grab('dialog-'+state,p)
 title=p.findChild(QLabel,'promptTitle14');body=p.message
 measure.append({'prompt':state,'title_px':title.font().pixelSize(),'body_px':body.font().pixelSize(),'buttons':{k:{'px':b.font().pixelSize(),'weight':b.font().weight(),'height':b.height()} for k,b in p.buttons.items()}})
 close=p.findChild(QPushButton,'closeDialog');check(state+' close label size retained',close.text()=='×' and close.width()>=48 and close.height()>=48)
 check(state+' title 22 600',title.font().pixelSize()==22 and title.font().weight()==600);check(state+' body 18 400',body.font().pixelSize()==18 and body.font().weight()==400)
 check(state+' button 18 600 height48',all(b.font().pixelSize()==18 and b.font().weight()==600 and b.height()>=48 for b in p.buttons.values()))
 check(state+' exact body labels order',body.text()==(ERROR if state=='error' else BODY) and list(p.buttons)==['continue','save'] and [b.text() for b in p.buttons.values()]==[a[0] for a in ACTIONS])
 check(state+' actions not clipped',all(b.width()>=b.fontMetrics().horizontalAdvance(b.text())+32+b.iconSize().width()*(not b.icon().isNull()) for b in p.buttons.values()))
 check(state+' buttons layout order',p.buttons['continue'].mapTo(p,QPoint()).x()<p.buttons['save'].mapTo(p,QPoint()).x())
 if state=='focus':check('save keyboard focus visible',p.buttons['save'].hasFocus())
 if state=='disabled':p.buttons['save'].click();check('disabled save leaves dialog open',p.isVisible() and p.choice is None)
 p.reject();settle();check(state+' close does not choose action',p.choice is None)
for key in ('continue','save'):
 p=prompt(Prompt,'normal');p.buttons[key].click();settle();check(key+' exact explicit result',p.choice==key and p.result()==p.DialogCode.Accepted)
p=prompt(Prompt,'normal');p.findChild(QPushButton,'closeDialog').click();settle();check('x reject behavior unchanged',p.choice is None and p.result()==p.DialogCode.Rejected)
p=prompt(Prompt,'normal');QTest.keyClick(p,Qt.Key.Key_Escape);settle();check('escape still rejects',p.choice is None and not p.isVisible())
# Enter and Tab retain the old dialog's native routing and focus order.
enter_results=[];tab_orders=[]
for cls in (OldPrompt,Prompt):
 p=prompt(cls,'focus');QTest.keyClick(p.buttons['save'],Qt.Key.Key_Return);settle();enter_results.append((p.choice,p.result()));p.reject();settle()
 p=prompt(cls,'normal');p.findChild(QPushButton,'closeDialog').setFocus();order=[]
 for _ in range(3):
  w=app.focusWidget();order.append(w.text() if isinstance(w,QPushButton) else type(w).__name__);QTest.keyClick(w,Qt.Key.Key_Tab);settle()
 tab_orders.append(order);p.reject();settle()
check('Enter result matches original',enter_results[0]==enter_results[1] and enter_results[1][0]=='save')
check('Tab order matches original',tab_orders[0]==tab_orders[1]==['×','계속 편집','저장하고 이동'])
# Longer existing-shaped messages and labels are still fully visible.
p=Prompt(host,'변경 사항 확인',BODY+'\n합성 추가 안내를 확인해 주세요. '*8,ACTIONS);p.open();settle();check('long body fits current prompt',p.message.height()>=p.message.heightForWidth(p.message.width()));p.reject();settle()
dpi=ctypes.windll.user32.GetDpiForWindow;dpi.argtypes=[ctypes.c_void_p];dpi.restype=ctypes.c_uint;check('Windows100 environment',app.platformName()=='windows' and dpi(int(host.winId()))==96 and host.screen().devicePixelRatio()==1 and host.screen().size().toTuple()==(1920,1080))
before=json.loads((OUT/'before.json').read_text(encoding='utf-8'));check('product unchanged',manifest(ROOT)==before['product']);check('previous prototypes and common parts preserved',all(hashlib.sha256((ROOT/p).read_bytes()).hexdigest()==h for p,h in before['previous'].items()))
report={'checks':checks,'passed':sum(c['passed'] for c in checks),'failed':sum(not c['passed'] for c in checks),'qt':qVersion(),'platform':app.platformName(),'dpi':dpi(int(host.winId())),'calendar_measurements':measure,'captures':len(list(CAP.glob('*.png'))),'today_fixture':'2026-11-20 (presentation fixture, no system clock change)','not_verified':['other display scales','other PCs','production EXE','real data']}
(OUT/'test-result.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8');host.close();print(json.dumps({k:report[k] for k in ('passed','failed','qt','captures')}));raise SystemExit(bool(report['failed']))
