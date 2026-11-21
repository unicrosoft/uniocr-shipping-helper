"""Native Windows 100% synthetic date-control geometry and interaction checks."""
from pathlib import Path
import json,sys,ctypes
def audit(event,args):
    if event in ('sqlite3.connect','socket.connect'):raise RuntimeError('UI-only inspection')
sys.addaudithook(audit)
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'prototypes/workdori-date-center-v13'))
import app as ui
from PySide6.QtCore import Qt,QPoint,QDate
from PySide6.QtGui import QFont,QFontInfo
from PySide6.QtWidgets import QApplication,QDateEdit,QLineEdit,QTableWidget,QTableView,QStyleOptionSpinBox,QStyle
from PySide6.QtTest import QTest
from PIL import Image
ROOT=Path(__file__).resolve().parents[2];OUT=ROOT/'output/design/workdori-parts-v1-20261120';CAP=OUT/'native-date';CAP.mkdir(exist_ok=True)
app=QApplication([]);ui.load_fonts();f=QFont('Pretendard');f.setPixelSize(18);app.setFont(ui.tabular(f))
checks=[];measurements=[];environments=[]
CASES=['N02','N03','N08','N10','N11','N12','N13','N14','N15','N15-manual','N29']
def settle():
    for _ in range(3):app.processEvents();QTest.qWait(25)
def check(name,passed):
    checks.append(dict(name=name,passed=bool(passed)))
    if not passed:print('FAIL',name)
def setup(cls,case):
    s=cls();s.setWindowTitle('날짜 중앙 정렬 · 합성 검토');s.setWindowFlags(Qt.WindowType.Window|Qt.WindowType.FramelessWindowHint);s.move(0,0);s.show();s.setFixedSize(1920,1080)
    s.show_screen(case.split('-')[0])
    if case.endswith('manual'):s.pages['일정·업무'].widget(1).setCurrentIndex(1)
    for table in s.findChildren(QTableWidget):
        if table.isVisibleTo(s) and table.rowCount():table.selectRow(0)
    for edit in s.findChildren(QLineEdit):edit.deselect()
    s.setFocus();settle();return s
def visible_dates(s):return [d for d in s.findChildren(QDateEdit) if d.isVisibleTo(s)]
def rect(d):
    e=d.lineEdit();op=QStyleOptionSpinBox();d.initStyleOption(op)
    field=d.style().subControlRect(QStyle.ComplexControl.CC_SpinBox,op,QStyle.SubControl.SC_SpinBoxEditField,d)
    p=d.mapTo(d.window(),QPoint())
    return dict(outer=[p.x(),p.y(),d.width(),d.height()],editor=list(e.geometry().getRect()),minimum=e.minimumHeight(),field=list(field.getRect()),
        value=d.date().toString('yyyy-MM-dd'),format=d.displayFormat(),font=QFontInfo(e.font()).family(),horizontal=int(e.alignment() & Qt.AlignmentFlag.AlignHorizontal_Mask))
def ink(path):
    im=Image.open(path).convert('RGB');w,h=im.size
    text=[(x,y) for y in range(3,h-3) for x in range(18,min(w-35,140)) if max(im.getpixel((x,y)))<90]
    arrow=[(x,y) for y in range(5,h-5) for x in range(w-28,w-5) if max(im.getpixel((x,y)))<200]
    def bbox(points):return [min(x for x,y in points),min(y for x,y in points),max(x for x,y in points),max(y for x,y in points)] if points else None
    return dict(text=bbox(text),arrow=bbox(arrow),center=(h-1)/2)

for case in CASES:
    old=setup(ui.base.Surface,case);old_dates=visible_dates(old);before=[]
    old.grab().save(str(CAP/(case+'-before.png')))
    for i,d in enumerate(old_dates):
        path=CAP/(case+f'-{i}-before.png');d.grab().save(str(path));before.append(dict(metrics=rect(d),ink=ink(path)))
    baseline_focus=None;baseline_states={}
    if case=='N11':
        old.closing_dates[1].setFocus();settle();baseline_focus=rect(old.closing_dates[1])
        for state in ('readonly','disabled'):
            d=old.closing_dates[1]
            if state=='readonly':d.setReadOnly(True)
            else:d.setReadOnly(False);d.setEnabled(False)
            settle();baseline_states[state]=rect(d)
    old.close();old.deleteLater();settle()
    s=setup(ui.Surface,case);dates=visible_dates(s)
    dpi=ctypes.windll.user32.GetDpiForWindow;dpi.argtypes=[ctypes.c_void_p];dpi.restype=ctypes.c_uint
    environment=dict(platform=app.platformName(),dpi=int(dpi(int(s.winId()))),dpr=s.screen().devicePixelRatio(),screen=list(s.screen().geometry().getRect()),canvas=list(s.size().toTuple()))
    environments.append(dict(case=case,**environment));check(case+' Windows100 exact canvas',environment['platform']=='windows' and environment['dpi']==96 and environment['dpr']==1 and environment['canvas']==[1920,1080])
    check(case+' same number of date controls',len(dates)==len(before) and len(dates)>0)
    s.grab().save(str(CAP/(case+'-after.png')))
    for i,d in enumerate(dates):
        path=CAP/(case+f'-{i}-after.png');d.grab().save(str(path));after=rect(d);shape=ink(path);a=before[i]['metrics'];b=after
        label=case+f' date{i}'
        check(label+' outer height width and position unchanged',a['outer']==b['outer'])
        check(label+' horizontal editor metrics unchanged',(a['editor'][0],a['editor'][2],a['horizontal'])==(b['editor'][0],b['editor'][2],b['horizontal']))
        check(label+' values format and Pretendard unchanged',a['value']==b['value'] and a['format']==b['format']=='yyyy.MM.dd' and a['font']==b['font']=='Pretendard')
        check(label+' no inner 48px minimum',b['minimum']==0)
        check(label+' editor uses Qt style text rectangle',b['editor'][1]==b['field'][1] and b['editor'][3]==b['field'][3])
        center=lambda y,h:y+(h-1)/2
        check(label+' text area centered in entire field',abs(center(b['editor'][1],b['editor'][3])-(b['outer'][3]-1)/2)<.01)
        check(label+' rendered date naturally centered',shape['text'] is not None and abs((shape['text'][1]+shape['text'][3])/2-shape['center'])<=1.1)
        check(label+' arrow centered',shape['arrow'] is not None and abs((shape['arrow'][1]+shape['arrow'][3])/2-shape['center'])<=1.1)
        check(label+' arrow horizontal position unchanged',before[i]['ink']['arrow'][::2]==shape['arrow'][::2])
        measurements.append(dict(case=case,index=i,before=before[i],after=dict(metrics=after,ink=shape)))
    # Stress the inherited generic styler, which previously reset inner minima.
    for _ in range(3):s.apply_skin(s.stack.currentWidget());settle()
    check(case+' repeated style pass retains centering',all(rect(d)['editor'][1:4:2]==[rect(d)['field'][1],rect(d)['field'][3]] for d in dates))
    if case=='N02':
        check('readonly month compensating offset removed',s.month_display.textMargins().top()==s.month_display.textMargins().bottom()==0)
        s.month_display.grab().save(str(CAP/'N02-month-after.png'))
        month=s.month;day=s.day_input.date();s.month_next.click();settle();check('monthly navigation does not change daily date',s.day_input.date()==day)
        month=s.month;s.day_input.setDate(day.addDays(1));settle();check('daily edit does not change month',s.month==month)
    if case=='N11':
        d=s.closing_dates[1];original=d.date();outer=d.size().toTuple();d.setFocus();settle()
        focused=rect(d)
        check('focus keeps editor centered',abs(center(focused['editor'][1],focused['editor'][3])-(d.height()-1)/2)<.01)
        check('focused outer dimensions and position retained',focused['outer']==baseline_focus['outer']);d.grab().save(str(CAP/'focus-after.png'))
        d.setSelectedSection(QDateEdit.Section.DaySection);QTest.keyClick(d,Qt.Key.Key_Down);settle();check('keyboard day editing retained',d.date()==original.addDays(-1));d.setDate(original);s.setFocus();settle()
        QTest.mouseClick(d,Qt.MouseButton.LeftButton,pos=QPoint(d.width()-15,d.height()//2));settle();cal=d.calendarWidget();check('dropdown opens calendar',cal.isVisible())
        if cal.isVisible():
            # Adjacent-month cells can repeat the number 25. Use the calendar's
            # public selected date, then mouse-confirm its current cell.
            view=cal.findChild(QTableView,'qt_calendar_calendarview');view.setFocus()
            for _ in range(5):QTest.keyClick(view,Qt.Key.Key_Left)
            settle();wanted=original.addDays(-5)
            check('calendar targets intended month and day',cal.selectedDate()==wanted)
            QTest.mouseClick(view.viewport(),Qt.MouseButton.LeftButton,pos=view.visualRect(view.currentIndex()).center());settle()
            check('calendar choice changes only selected date',d.date()==wanted and s.closing_dates[0].date()==QDate(2026,11,1))
            check('existing unapplied-range print guard retained',not s.print_button.isEnabled());d.setDate(original);settle()
        for state in ('readonly','disabled'):
            if state=='readonly':d.setReadOnly(True)
            else:d.setReadOnly(False);d.setEnabled(False)
            settle();m=rect(d)
            check(state+' geometry centered without resize',m['outer']==baseline_states[state]['outer'] and abs(center(m['editor'][1],m['editor'][3])-(d.height()-1)/2)<.01 and m['editor'][1]>=0 and sum(m['editor'][1:4:2])<=d.height() and d.date()==original)
            d.grab().save(str(CAP/(state+'-after.png')))
        d.setEnabled(True);d.setReadOnly(False);settle()
    s.close();s.deleteLater();settle()

summary=dict(checks=checks,passed=sum(c['passed'] for c in checks),failed=sum(not c['passed'] for c in checks),environments=environments,measurements=measurements,
    technique='Only inner minimum and Qt style-driven relayout; no glyph translations or baseline offsets',
    not_verified=['125%/150%/200%','other PC','production EXE','real business DB','human IME/long-session usability'])
(OUT/'native-result.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8');print(json.dumps(dict(passed=summary['passed'],failed=summary['failed'],field_cases=len(measurements))))
raise SystemExit(1 if summary['failed'] else 0)
