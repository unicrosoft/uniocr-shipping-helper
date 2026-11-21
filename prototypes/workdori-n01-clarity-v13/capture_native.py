"""N01 synthetic native-Windows 100% capture and narrow UI checks."""
from pathlib import Path
import sys,json,ctypes,copy
def audit(event,args):
    if event in ('sqlite3.connect','socket.connect'):raise RuntimeError('Business DB/network access forbidden')
sys.addaudithook(audit)
import app as ui
from PySide6.QtCore import Qt,QPoint,QRect
from PySide6.QtGui import QFont,QFontInfo,QFontMetricsF
from PySide6.QtWidgets import QApplication,QStyleOptionViewItem,QStyle
from PySide6.QtTest import QTest
ROOT=Path(__file__).resolve().parents[2];OUT=ROOT/'output/design/workdori-n01-clarity-v13-20261119'
application=QApplication([]);ui.load_fonts();font=QFont('Pretendard');font.setPixelSize(18);application.setFont(ui.tabular(font))
checks=[];env={};shots={}
def check(name,passed):
    checks.append(dict(name=name,passed=bool(passed)))
    if not passed:print('FAIL',name)
def settle():
    for _ in range(3):application.processEvents();QTest.qWait(40)
def shown(cls):
    s=cls();s.setWindowTitle('N01 홈 · 합성 디자인 검토');s.setWindowFlags(Qt.WindowType.Window|Qt.WindowType.FramelessWindowHint)
    s.move(0,0);s.show();s.setFixedSize(1920,1080);s.show_screen('N01');s.home_shipments.selectRow(3);settle();return s
def records(table):return [[table.item(r,c).text() for c in range(table.columnCount())] for r in range(table.rowCount())]
raw=copy.deepcopy(ui.base.h.SHIPMENTS);dispatch=copy.deepcopy(ui.base.h.DISPATCH)
before=shown(ui.base.Surface);old_rows=records(before.home_shipments)
old_proof=next(t for t in before.pages['홈'].findChildren(ui.base.QTableWidget) if t.columnCount()==2)
proof_rows=records(old_proof)
colors=[[before.home_shipments.item(r,c).background().color().rgba() for c in range(4)] for r in range(len(old_rows))]
before.grab().save(str(OUT/'N01-before.png'));before.close();before.deleteLater();settle()
s=shown(ui.Surface);t=s.home_shipments;p=s.home_proofs;screen=s.screen()
dpi_api=ctypes.windll.user32.GetDpiForWindow;dpi_api.argtypes=[ctypes.c_void_p];dpi_api.restype=ctypes.c_uint
env=dict(platform=application.platformName(),screen_geometry=list(screen.geometry().getRect()),device_pixel_ratio=screen.devicePixelRatio(),
    logical_dpi=screen.logicalDotsPerInch(),window_dpi=int(dpi_api(int(s.winId()))),canvas=list(s.size().toTuple()))
check('native Windows platform',env['platform']=='windows')
check('Windows 100 percent DPI',env['window_dpi']==96 and env['device_pixel_ratio']==1 and round(env['logical_dpi'])==96)
check('1920x1080 physical screen',env['screen_geometry'][2:]==[1920,1080])
check('1920x1080 canvas',s.size().toTuple()==(1920,1080))
check('Pretendard retained',QFontInfo(t.font()).family()=='Pretendard' and t.font().pixelSize()==18)
check('schedule header approved',t.horizontalHeaderItem(0).text()=='예정 시각')
check('raw time values retained',[t.item(r,0).data(ui.RAW_TIME_ROLE) for r in range(t.rowCount())]==[r[0] for r in old_rows])
check('three explicit loading references',[e['kind'] for e in s.time_evidence]==['loading','visit','loading','loading','unknown','unknown','unknown'])
check('visit range unchanged',t.item(1,0).text()=='10:00~11:00\n방문 예정')
check('unknown kind not labeled loading or unloading',all(t.item(r,0).text().endswith('구분 미확인') for r in (4,5)))
check('explicit undetermined time is 미정',t.item(6,0).text()=='미정')
check('other shipment fields unchanged',all([t.item(r,c).text() for c in range(1,4)]==old_rows[r][1:] for r in range(t.rowCount())))
check('status colors preserved',colors==[[t.item(r,c).background().color().rgba() for c in range(4)] for r in range(t.rowCount())])
check('urgent star retained',t.item(0,1).text().startswith('★'))
check('proof header order',[p.horizontalHeaderItem(c).text() for c in range(3)]==['거래처명','출고일','확인 내용'])
check('proof rows and content preserved',[[p.item(r,0).text(),p.item(r,2).text()] for r in range(p.rowCount())]==proof_rows)
check('both actual shipping dates unknown',[p.item(r,1).text() for r in range(p.rowCount())]==['미확인','미확인'])
check('missing date has explicit no-fallback help',all('예정일' in p.item(r,1).toolTip() and '대신하지' in p.item(r,1).toolTip() for r in range(p.rowCount())))
for value,expected in [('2026-11-12','2026.11.12'),('2024-02-29','2024.02.29'),('2026-02-29','미확인'),('20261112','미확인'),('2026-11-12T16:00:00','미확인'),('', '미확인'),(None,'미확인')]:
    check('date format '+str(value),ui.actual_day_caption(value)==expected)
check('known date text fits reserved column',QFontMetricsF(p.font()).horizontalAdvance('2026.11.12')+32<=p.columnWidth(1))
check('all proof headers align with cells',all(p.horizontalHeaderItem(c).textAlignment()==p.item(0,c).textAlignment() for c in range(3)))
delegate=t.itemDelegate();option=QStyleOptionViewItem();option.initFrom(t);option.rect=t.visualItemRect(t.item(3,0))
normal=delegate.paint_font(option,False);selected=delegate.paint_font(option,True)
check('normal400 selected600 retained',int(normal.weight())==400 and int(selected.weight())==600)
size=t.visualItemRect(t.item(3,0));t.selectRow(4);settle();check('selection does not move row geometry',t.visualItemRect(t.item(3,0))==size);t.selectRow(3);settle()
s.grab().save(str(OUT/'N01-after.png'))
for name,table in [('shipment',t),('proof',p)]:
    table.grab().save(str(OUT/(name+'-detail.png')))
    check(name+' table wholly inside canvas',s.rect().contains(QRect(table.mapTo(s,QPoint()),table.size())))
check('proof date click retains existing explicit navigation',s.current_nav=='홈')
QTest.mouseClick(p.viewport(),Qt.MouseButton.LeftButton,pos=p.visualItemRect(p.item(0,1)).center());settle()
check('proof date click opens same existing proof tab',s.current_nav=='출고' and s.shipping_tabs.currentIndex()==2)
check('source fixtures not changed',ui.base.h.SHIPMENTS==raw and ui.base.h.DISPATCH==dispatch)
evidence=s.time_evidence;s.close();settle();check('test window closed normally',not s.isVisible())
summary=dict(environment=env,checks=checks,passed=sum(c['passed'] for c in checks),failed=sum(not c['passed'] for c in checks),
    time_evidence=evidence,actual_shipping_dates=['미확인','미확인'],
    not_verified=['human IME and mouse usability','125%/150%','other PC','actual business DB','production EXE','real shipping-date integration'])
(OUT/'native-result.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(dict(environment=env,passed=summary['passed'],failed=summary['failed']),ensure_ascii=False))
raise SystemExit(1 if summary['failed'] else 0)
