"""Synthetic native Windows UI review. No production module or storage connection."""
import argparse
from copy import deepcopy
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import sys

parser=argparse.ArgumentParser();parser.add_argument('--scale',choices=('1','2'),required=True)
parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
os.environ['QT_SCALE_FACTOR']=args.scale
from PySide6.QtCore import Qt,QPoint,QRect,QDate,QTimer
from PySide6.QtGui import QFont
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication,QMessageBox
from preview import Preview,RowDelegate,key,title,fixture

HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[1];out=args.output.resolve()
if not out.is_relative_to(ROOT/'.local/calendar-ui-v3') or out.exists():raise ValueError('Use a new prototype-only output directory')
out.mkdir(parents=True);app=QApplication(sys.argv);app.setQuitOnLastWindowClosed(False)
fixture_path=HERE/'baseline-fixture.json';fixture_hash=hashlib.sha256(fixture_path.read_bytes()).hexdigest()
report=dict(passed=False,synthetic_only=True,product_connected=False,database_opened=False,
            scale=args.scale,platform=app.platformName(),checks=[],screens=[],measurements=[],errors=[])
windows=[]


def settle():
    for _ in range(3):app.processEvents();QTest.qWait(20)


def check(value,name,group='layout'):
    report['checks'].append(dict(group=group,name=name,passed=bool(value)))
    if not value:raise AssertionError(name)


def new_window(theme,scene,mode,small=False):
    w=Preview(theme,scene,mode);windows.append(w)
    if small:w.resize(640,480);w.show()
    else:w.setWindowFlag(Qt.WindowType.FramelessWindowHint);w.showFullScreen()
    settle();return w


def close(w):w.hide();w.deleteLater();settle()


def controls(w):
    d=w.details()[('month','week','day').index(w.mode)]
    buttons=[w.new_button,w.date,w.previous,w.next,w.today_button,*w.mode_buttons,d.edit,d.delete]
    if w.mode=='week':buttons.append(d.fold)
    for b in buttons:
        check(b.isVisible() and w.rect().contains(QRect(b.mapTo(w,QPoint()),b.size())),'visible control '+w.mode+' '+b.accessibleName())
    if d.body.isVisible():
        check(d.body.height()>=28,'independent document area '+w.mode)
        check(d.body.verticalScrollBar().isEnabled(),'detail scrollbar accessible '+w.mode)


def capture(w,name,reference=False):
    settle()
    if not reference:controls(w)
    pix=w.grab();check(pix.save(str(out/(name+'.png'))),'native screenshot '+name,'capture')
    check(abs(pix.devicePixelRatio()-int(args.scale))<.01,'native Qt device scale '+name,'capture')
    if 'small' not in name:check((pix.width(),pix.height())==(1920,1080),'1920 x 1080 physical '+name,'capture')
    report['screens'].append(dict(file=name+'.png',reference=reference,theme=w.theme,mode=w.mode,
        logical=[w.width(),w.height()],physical=[pix.width(),pix.height()],date=w.date.date().toString('yyyy-MM-dd'),
        selected=list(w.selected) if w.selected else None))


def find_item(listing,target_key):
    return next(listing.item(i) for i in range(listing.count()) if key(listing.item(i).data(Qt.ItemDataRole.UserRole))==target_key)


def row_click(listing,item,checkbox=False):
    rect=listing.visualItemRect(item)
    point=RowDelegate.check_rect(rect).center() if checkbox else QPoint(rect.x()+max(60,rect.width()//2),rect.center().y())
    QTest.mouseClick(listing.viewport(),Qt.MouseButton.LeftButton,pos=point);settle()


try:
    check(app.platformName()=='windows','native Windows backend','isolation')
    for theme in ('dark','light'):
        # Same 514 synthetic occurrences as the previously captured actual 0.2.22 EXE.
        for mode in ('month','week','day'):
            w=new_window(theme,'baseline',mode);capture(w,theme+'-baseline-'+mode);close(w)
        w=new_window(theme,'density','month')
        check(w.month_list.count()==24,'month has 24 occurrences','month')
        if args.scale=='1':
            sizes=w.month_side.sizes();ratio=sizes[0]/sum(sizes)
            check(.57<ratio<.63,'month initial list 60 detail 40','month')
            report['measurements'].append(dict(name='month_60_40',theme=theme,sizes=sizes,ratio=ratio))
        capture(w,theme+'-month-many');close(w)
        w=new_window(theme,'long','month');capture(w,theme+'-month-long')
        bar=w.month_list.verticalScrollBar();bar.setValue(bar.maximum());settle();list_scroll=bar.value()
        w.month_detail.body.verticalScrollBar().setValue(w.month_detail.body.verticalScrollBar().maximum());settle()
        check(bar.value()==list_scroll,'month list and detail scroll independently','month')
        check(w.month_detail.body.verticalScrollBar().value()>0,'month long document scrolls','month')
        capture(w,theme+'-month-long-body');close(w)
        w=new_window(theme,'long','week');columns=[(v.parentWidget().x(),v.parentWidget().width()) for v in w.week.columns]
        body_scroll=w.week_detail.body.verticalScrollBar();body_scroll.setValue(min(200,body_scroll.maximum()));settle();value=body_scroll.value()
        w.week_detail.fold.click();settle()
        check(not w.week_detail.expanded and not w.week_detail.body.isVisible(),'week collapsed summary','week')
        check(w.week_detail.summary.full_text==title(w.week_detail.row),'collapsed full title retained as tooltip','week')
        capture(w,theme+'-week-collapsed')
        w.week_detail.fold.click();settle()
        check(columns==[(v.parentWidget().x(),v.parentWidget().width()) for v in w.week.columns],'fold does not change seven column widths or order','week')
        check(body_scroll.value()==value,'fold keeps document scroll','week')
        check(w.week_detail.body.width()<=860 and w.week.height()>=w.views.height()*.55,'bounded readable detail leaves calendar area','week')
        body_scroll.setValue(0);capture(w,theme+'-week-expanded')
        body_scroll.setValue(min(300,body_scroll.maximum()));capture(w,theme+'-week-expanded-body')
        check(len(w.week.columns)==7 and len({v.parentWidget().y() for v in w.week.columns})==1,'seven columns one row','week')
        a=w.week.columns[3];b=w.week.columns[4];previous=b.verticalScrollBar().value()
        a.verticalScrollBar().setValue(a.verticalScrollBar().maximum());settle()
        check(a.verticalScrollBar().value()>0 and b.verticalScrollBar().value()==previous,'day columns independent vertical scroll','week');close(w)
        for scene,suffix in (('long','long'),('density','mixed'),('empty','empty')):
            w=new_window(theme,scene,'day')
            if scene=='long':
                row=next(r for r in w.rows if key(r)==w.selected);item=find_item(w.day_list,w.selected)
                font=QFont('Malgun Gothic');font.setPixelSize(14)
                lines=RowDelegate.title_lines(title(row),font,w.day_list.visualItemRect(item).width()-48,2)
                check(len(lines)==2 and lines[-1].endswith('…'),'day list clamps to two title lines','day')
                check(title(row) in item.toolTip(),'day tooltip preserves full title','day')
                text=w.day_detail.body.toPlainText()
                check(title(row) in text and row['event']['details'].strip() in text,'detail retains entire title and body','day')
                check(w.day_detail.body.verticalScrollBar().maximum()>0,'long title and body share independent detail scroll','day')
                if args.scale=='1':
                    sizes=w.day_split.sizes();ratio=sizes[0]/sum(sizes)
                    check(.32<ratio<.38,'day 35 65 initial ratio','day')
                    report['measurements'].append(dict(name='day_35_65',theme=theme,sizes=sizes,ratio=ratio))
            if scene=='empty':check(w.selected is None and not w.day_detail.edit.isEnabled() and not w.day_detail.delete.isEnabled(),'empty date valid no selection','day')
            capture(w,theme+'-day-'+suffix);close(w)
        for mode,expanded in (('month',True),('week',True),('week',False),('day',True)):
            w=new_window(theme,'long',mode,small=True)
            if mode=='week' and not expanded:w.week_detail.fold.click();settle()
            check((w.width(),w.height())==(640,480),'minimum logical size '+mode,'responsive')
            if mode=='week':
                check(w.week.horizontalScrollBar().maximum()>0,'small week uses horizontal scroll','responsive')
                check(len({v.parentWidget().y() for v in w.week.columns})==1,'small week never wraps','responsive')
                w.week.horizontalScrollBar().setValue(w.week.horizontalScrollBar().maximum());settle()
                check(w.week.columns[-1].mapTo(w.week.viewport(),QPoint()).x()<w.week.viewport().width(),'Sunday remains reachable','responsive')
                w.week.horizontalScrollBar().setValue(0)
            capture(w,theme+'-small-'+mode+('-collapsed' if not expanded else ''));close(w)

        # Native mouse tests of select-only and check-only regions.
        w=new_window(theme,'long','day');listing=w.day_list;bar=listing.verticalScrollBar()
        bar.setValue(max(1,bar.maximum()//2));settle()
        visible=[listing.item(i) for i in range(listing.count()) if listing.visualItemRect(listing.item(i)).top()>=0 and listing.visualItemRect(listing.item(i)).bottom()<listing.viewport().height()]
        a,b=visible[:2];row_a=a.data(Qt.ItemDataRole.UserRole);row_b=b.data(Qt.ItemDataRole.UserRole)
        states={key(r):(r['done'],r['completed_at']) for r in w.rows};fills=[v.fill_count for v in w.listings()]
        row_click(listing,a)
        check(w.selected==key(row_a),'title click selects row','selection')
        check(states=={key(r):(r['done'],r['completed_at']) for r in w.rows},'title selection never changes completion','selection')
        check(fills==[v.fill_count for v in w.listings()],'selection updates detail without rebuilding lists','month')
        scroll=bar.value();selection=w.selected;original_b=next(r for r in w.rows if key(r)==key(row_b));old_b=deepcopy(original_b)
        event_snapshots={key(r):deepcopy(r['event']) for r in w.rows}
        capture(w,theme+'-check-scroll-before')
        row_click(listing,b,checkbox=True)
        check(original_b['done']!=old_b['done'] and w.selected==selection,'checkbox changes only target completion, not selection','selection')
        check(bar.value()==scroll and scroll>0,'completion keeps exact scroll offset','scroll')
        check(all((r['done'],r['completed_at'])==states[key(r)] for r in w.rows if key(r)!=key(row_b)),'other occurrence completion timestamps untouched','preservation')
        check(event_snapshots=={key(r):r['event'] for r in w.rows},'titles bodies and recurrence untouched by completion','preservation')
        capture(w,theme+'-check-scroll-after')
        item_b=find_item(listing,key(row_b));listing.scrollToItem(item_b);settle()
        row_click(listing,item_b,checkbox=True)
        check(not original_b['done'] and w.selected==selection,'completed occurrence can be unchecked without selecting it','selection')
        # Failure example must not mutate a state or claim success.
        item_b=find_item(listing,key(row_b));listing.scrollToItem(item_b);settle();before_failure=deepcopy(w.rows);scroll=bar.value()
        w.fail_next=True;row_click(listing,item_b,checkbox=True)
        check(w.rows==before_failure and w.selected==selection and bar.value()==scroll,'save failure keeps rows selection and scroll','protection')
        check('저장 실패' in w.status.text() and w.status.property('failed'),'save failure shown explicitly','protection')
        # The old date is scrolled, then a new date must start at zero with no ghost selection.
        bar.setValue(bar.maximum());settle();capture(w,theme+'-date-scroll-before')
        w.date.setDate(QDate(2026,11,13));settle()
        check(all(v.verticalScrollBar().value()==0 for v in w.listings()),'new date resets every list to its start','scroll')
        check(not w.status.property('failed'),'new navigation message does not retain failure styling','protection')
        check(w.selected is None and listing.count()==3 and not w.day_detail.edit.isEnabled(),'new date clears absent selection','selection')
        capture(w,theme+'-date-scroll-reset')
        w.date.setDate(QDate(2026,11,12));settle()
        check(bar.value()==0,'returning date also starts from top','scroll')
        item=find_item(listing,(1305,'2026-11-12'));listing.scrollToItem(item);settle();row_click(listing,item)
        selection=w.selected;bar.setValue(min(80,bar.maximum()));scroll=bar.value()
        w.change_mode('month');settle();w.change_mode('week');settle();w.change_mode('day');settle()
        check(w.selected==selection and w.date.date()==QDate(2026,11,12),'view changes preserve possible date and occurrence','selection')
        check(bar.value()==scroll,'same day view return preserves scroll','scroll')
        # UI-only data refresh after a returned edit/delete result, not repeat-rule implementations.
        row=next(r for r in w.rows if key(r)==selection);row['event']['title']+=' · 시안 수정 결과'
        values=w.scroll_values();w.refresh();w.restore_scroll(values);settle()
        check(w.selected==selection and '시안 수정 결과' in w.day_detail.body.toPlainText(),'returned edit keeps selected occurrence','selection')
        w.rows=[r for r in w.rows if key(r)!=selection];w.refresh();settle()
        check(w.selected is None and not w.day_detail.edit.isEnabled(),'removed selected occurrence becomes valid empty selection','selection')
        # A pending completion restore must not override the later date reset.
        row=next(r for r in w.rows if r['date']=='2026-11-12');w.toggle(row);w.date.setDate(QDate(2026,11,13));settle()
        check(all(v.verticalScrollBar().value()==0 for v in w.listings()),'later date reset wins over queued scroll restore','scroll')
        close(w)

    # Render the unchanged second proposal with the SAME new synthetic long text.
    spec=importlib.util.spec_from_file_location('calendar_proposal_v2',ROOT/'prototypes/calendar-ui-v2/preview.py')
    old=importlib.util.module_from_spec(spec);spec.loader.exec_module(old)
    for theme in ('dark','light'):
        for mode in ('month','week','day'):
            w=old.Preview(theme,'long',mode);windows.append(w)
            w.rows,w.start_day,w.selected=fixture('long');w.source_rows=deepcopy(w.rows);w.refresh()
            w.setWindowFlag(Qt.WindowType.FramelessWindowHint);w.showFullScreen();settle()
            capture(w,theme+'-v2-'+mode,reference=True);close(w)
    check(hashlib.sha256(fixture_path.read_bytes()).hexdigest()==fixture_hash,'synthetic fixture file unchanged','isolation')
    import sqlite3
    try:sqlite3.connect(':memory:')
    except PermissionError:blocked=True
    else:blocked=False
    check(blocked,'prototype blocks all SQLite connections','isolation')
    report['passed']=True
except Exception as exc:
    report['errors'].append(type(exc).__name__+': '+str(exc))
    if windows:
        try:windows[-1].grab().save(str(out/'failure.png'))
        except RuntimeError:pass
finally:
    (out/'result.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps(dict(passed=report['passed'],scale=args.scale,screens=len(report['screens']),checks=len(report['checks']),errors=report['errors']),ensure_ascii=False))
sys.exit(0 if report['passed'] else 1)
