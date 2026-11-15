"""Native Windows Qt screenshots/checks of the RAM-only calendar proposal."""
import argparse
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import sys

parser=argparse.ArgumentParser();parser.add_argument('--scale',choices=('1','2'),required=True)
parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
os.environ['QT_SCALE_FACTOR']=args.scale
from PySide6.QtCore import Qt,QPoint,QTimer,QRect,QDate
from PySide6.QtWidgets import QApplication,QMessageBox
from PySide6.QtTest import QTest
from preview import Preview,RowDelegate,key,title,TODAY

ROOT=Path(__file__).resolve().parents[2];out=args.output.resolve()
if not out.is_relative_to(ROOT/'.local/calendar-ui-v2') or out.exists():raise ValueError('Use new proposal-only output folder')
out.mkdir(parents=True);app=QApplication(sys.argv);app.setQuitOnLastWindowClosed(False)
report=dict(passed=False,synthetic_only=True,database_access=False,product_connected=False,
            qt_scale=args.scale,platform=app.platformName(),checks=[],screens=[],errors=[])
fixture=Path(__file__).with_name('baseline-fixture.json');before=hashlib.sha256(fixture.read_bytes()).hexdigest()


def check(value,name):
    report['checks'].append(dict(name=name,passed=bool(value)))
    if not value:raise AssertionError(name)


def settle():
    for _ in range(3):app.processEvents();QTest.qWait(20)


def contained(window,control):
    return control.isVisible() and window.rect().contains(QRect(control.mapTo(window,QPoint()),control.size()))


def capture(window,name):
    settle();pix=window.grab();check(pix.save(str(out/(name+'.png'))),'actual capture '+name)
    check(abs(pix.devicePixelRatio()-int(args.scale))<.01,'native process density '+name)
    report['screens'].append(dict(file=name+'.png',logical=[window.width(),window.height()],physical=[pix.width(),pix.height()],
        date=window.date.date().toString('yyyy-MM-dd'),mode=window.mode,
        selected_title=next((title(r) for r in window.rows if key(r)==window.selected),None)))


def controls(window):
    detail=window.details()[('month','week','day').index(window.mode)]
    for w in (window.new_button,window.date,window.previous,window.next,window.today_button,*window.mode_buttons,detail.edit,detail.delete):
        check(contained(window,w),'controls within '+window.mode+' '+(w.text() if hasattr(w,'text') else 'date'))
    check(detail.subject.geometry().bottom()<detail.when.geometry().top(),'title and date never overlap '+window.mode)
    check(detail.when.geometry().bottom()<detail.state.geometry().top(),'date and completion never overlap '+window.mode)
    check(detail.body.height()>=24,'detail body remains reachable '+window.mode)


def click_check(window,listing,item):
    listing.scrollToItem(item);settle()
    rect=listing.visualItemRect(item);point=RowDelegate.check_rect(rect).center()
    QTest.mouseClick(listing.viewport(),Qt.MouseButton.LeftButton,pos=point);settle()


windows=[]
try:
    check(app.platformName()=='windows','native Windows Qt')
    scenes=[('month-normal','baseline','month'),('month-many','density','month'),
            ('week-density','density','week'),('week-baseline','baseline','week'),
            ('day-baseline','baseline','day'),('day-long','long','day'),('day-empty','empty','day')]
    for theme in ('dark','light'):
        for name,scene,mode in scenes:
            w=Preview(theme,scene,mode);windows.append(w)
            w.setWindowFlag(Qt.WindowType.FramelessWindowHint);w.showFullScreen();settle()
            controls(w);capture(w,theme+'-'+name)
            check(w.grab().width()==1920 and w.grab().height()==1080,'1920x1080 screen '+theme+' '+name)
            if mode=='day' and scene=='long':
                check(w.day_detail.body.verticalScrollBar().maximum()>0,'long detail scrolls internally '+theme)
                check(w.day_detail.body.toPlainText()==next(r for r in w.rows if key(r)==w.selected)['event']['details'],'detail original not shortened '+theme)
                if args.scale=='1':
                    ratio=w.day_split.widget(0).width()/(w.day_split.widget(0).width()+w.day_split.widget(1).width())
                    check(.31<ratio<.39,'day initial list about 35 percent '+theme)
            if mode=='day' and scene=='empty':check(w.day_list.count()==0 and not w.day_detail.edit.isEnabled(),'empty date has no editable selection '+theme)
            if mode=='week':
                check(len(w.week.columns)==7 and len({v.parentWidget().y() for v in w.week.columns})==1,'seven horizontal columns '+theme+' '+scene)
                if scene=='density':
                    check([v.count() for v in w.week.columns]==[0,1,10,24,3,6,0],'0 1 10 24 schedules and mixed completion '+theme)
                    board=w.week.columns[3];other=w.week.columns[4];original=other.verticalScrollBar().value()
                    board.verticalScrollBar().setValue(board.verticalScrollBar().maximum());settle()
                    check(board.verticalScrollBar().value()>0 and other.verticalScrollBar().value()==original,'columns scroll independently '+theme)
                    old=board.verticalScrollBar().value();selected=w.selected;date=w.date.date()
                    w.change_mode('day');settle();w.change_mode('week');settle()
                    check(w.selected==selected and w.date.date()==date,'view switch keeps date and selected occurrence '+theme)
                    check(board.verticalScrollBar().value()==old,'view switch keeps per-column scroll '+theme)
            if mode=='month':
                values=[w.month.item(i//7,i%7).data(Qt.ItemDataRole.UserRole) for i in range(42)]
                check(any(v['date']==TODAY for v in values) and w.date.date()!=TODAY,'today and selected date distinct '+theme)
                check(any(v['date'].month()!=11 for v in values),'adjacent month remains available '+theme)
            w.hide();w.deleteLater();settle()
        for mode in ('month','week','day'):
            w=Preview(theme,'long',mode);windows.append(w);w.resize(640,480);w.show();settle()
            check(w.width()==640 and w.height()==480,'small logical window '+theme+' '+mode)
            controls(w)
            if mode=='week':
                check(w.week.horizontalScrollBar().maximum()>0 and len({v.parentWidget().y() for v in w.week.columns})==1,'small week horizontal scroll never wraps '+theme)
                w.week.horizontalScrollBar().setValue(w.week.horizontalScrollBar().maximum());settle()
                check(w.week.columns[-1].mapTo(w.week.viewport(),QPoint()).x()<w.week.viewport().width(),'last day reachable '+theme)
                w.week.horizontalScrollBar().setValue(0)
            capture(w,theme+'-small-'+mode)
            w.hide();w.deleteLater();settle()
    w=Preview('dark','baseline','day');windows.append(w);w.show();settle()
    listing=w.day_list
    order=[key(r) for r in w.rows]
    pending=[key(r) for r in w.on(w.date.date()) if not r['done']]
    check([key(listing.item(i).data(Qt.ItemDataRole.UserRole)) for i in range(len(pending))]==pending,'pending first preserves original peer order')
    target=next(listing.item(i) for i in range(listing.count()) if '일일 합성 업무 01' in listing.item(i).text())
    target_key=key(target.data(Qt.ItemDataRole.UserRole))
    row=next(r for r in w.rows if key(r)==target_key);other={key(r):deepcopy(r) for r in w.rows if key(r)!=key(row)}
    w.fail_next=True;click_check(w,listing,target)
    check(not row['done'] and '저장 실패' in w.status.text(),'failed save example retains previous state and selection')
    check(w.selected==key(row),'failed save keeps selected occurrence')
    target=next(listing.item(i) for i in range(listing.count()) if key(listing.item(i).data(Qt.ItemDataRole.UserRole))==key(row))
    click_check(w,listing,target)
    check(row['done'] and w.selected==key(row),'completion checked and still selectable')
    check(all(r==other[key(r)] for r in w.rows if key(r)!=key(row)),'other occurrence history never changes')
    target=next(listing.item(i) for i in range(listing.count()) if key(listing.item(i).data(Qt.ItemDataRole.UserRole))==key(row))
    click_check(w,listing,target);check(not row['done'],'completed occurrence can be unchecked')
    check([key(r) for r in w.rows]==order,'display sort never rewrites stored ordering')
    def cancel():
        box=app.activeModalWidget();check(isinstance(box,QMessageBox),'delete confirmation preview')
        check(box.defaultButton().text()=='취소','delete cancel default')
        box.defaultButton().click()
    before_rows=deepcopy(w.rows);QTimer.singleShot(40,cancel);w.day_detail.delete.click();settle()
    check(w.rows==before_rows,'delete preview never removes data')
    check(hashlib.sha256(fixture.read_bytes()).hexdigest()==before,'fixture file unchanged')
    import sqlite3
    try:sqlite3.connect(':memory:')
    except PermissionError:blocked=True
    else:blocked=False
    check(blocked,'prototype rejects every database connection')
    report['passed']=True
except Exception as exc:
    report['errors'].append(type(exc).__name__+': '+str(exc))
    if windows:windows[-1].grab().save(str(out/'failure.png'))
finally:
    (out/'result.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({'passed':report['passed'],'scale':args.scale,'screens':len(report['screens']),'checks':len(report['checks']),'errors':report['errors']},ensure_ascii=False))
sys.exit(0 if report['passed'] else 1)
