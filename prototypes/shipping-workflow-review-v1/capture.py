"""Native Windows Qt mockup captures and UI-only checks. Never starts the product."""
import argparse
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path
import sys

p=argparse.ArgumentParser();p.add_argument('--scale',choices=('1','2'),required=True);args=p.parse_args()
os.environ['QT_SCALE_FACTOR']=args.scale
from PySide6.QtCore import Qt, QPoint, QTimer, QDate
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
from preview import Preview
from model import DAY, samples, matching, reasons

ROOT=Path(__file__).resolve().parent;out=ROOT/'captures'/('scale-'+args.scale)
out.mkdir(parents=True,exist_ok=True)
app=QApplication([]);app.setStyle('Fusion');app.setQuitOnLastWindowClosed(False)
report=dict(passed=False,platform=app.platformName(),qt_scale=args.scale,synthetic_only=True,
            product_connected=False,database_access=False,checks=[],screens=[])


def check(ok,name):
    report['checks'].append(dict(name=name,passed=bool(ok)))
    if not ok:raise AssertionError(name)


def settle():
    for _ in range(4):app.processEvents();QTest.qWait(30)


def visible_in(area,widget):
    point=widget.mapTo(area.viewport(),QPoint())
    return widget.isVisible() and area.viewport().rect().contains(widget.rect().translated(point))


def capture(w,name):
    pix=w.grab();file=out/(name+'.png');check(pix.save(str(file)),name+': saved rendered pixels')
    check(abs(pix.devicePixelRatio()-int(args.scale))<.01,name+': correct Qt density')
    report['screens'].append(dict(file=file.name,logical_size=[w.width(),w.height()],pixel_size=[pix.width(),pix.height()],
        layout='tabs' if w.compact else 'three-columns',scope=w.scope))


try:
    check(app.platformName()=='windows','native Windows Qt platform')
    rows=samples();original=deepcopy(rows)
    check({r['id'] for r in matching(rows,DAY,'schedule')}=={'a','b','c','d','e'},'proposal: scheduled-only selected day')
    check('f' not in {r['id'] for r in matching(rows,DAY,'schedule')},'intake-only future shipment excluded')
    check('h' in {r['id'] for r in matching(rows,DAY,'dispatch')},'preparation retained outside selected-day schedule')
    check(len(matching(rows,DAY,'all'))==8,'all records accessible independent of selected day')
    check([r['id'] for r in matching(rows,DAY,'unknown')]==['g'],'request date does not hide undated record')
    check(reasons(next(r for r in rows if r['id']=='a'),DAY)==['상차','하차'] and len([r for r in matching(rows,DAY,'schedule') if r['id']=='a'])==1,'two matching dates counted once')
    check('b' in {r['id'] for r in matching(rows,'2026-11-14','schedule')},'overnight shipment visible on unloading day too')
    check(rows==original,'proposal projections do not change sample data')
    for theme in ('dark','light'):
        for scene in ('normal','proof','visit','unknown','long','legacy'):
            w=Preview(theme,scene);w.setWindowFlag(Qt.WindowType.FramelessWindowHint);w.showFullScreen();settle()
            check(w.width()==1920//int(args.scale) and w.height()==1080//int(args.scale),theme+'/'+scene+': exact 1920x1080 physical display')
            if w.compact:w.choose_pane(1);settle()
            if scene not in ('long','legacy'):
                check(visible_in(w.work_scroll,w.delivery),theme+'/'+scene+': delivery action visible without scrolling')
                check(all(visible_in(w.work_scroll,b) for b in w.task_buttons),theme+'/'+scene+': all five tasks visible')
            capture(w,theme+'-'+scene+('-work' if w.compact else ''))
            if w.compact:
                w.choose_pane(0);settle();capture(w,theme+'-'+scene+'-detail')
            if scene=='normal':
                w.choose_pane(0);settle();w.items_toggle.click();settle();check(w.items.isVisible(),theme+': item details expand on request')
                w.items_toggle.click();settle();check(not w.items.isVisible(),theme+': item details collapse without mutation')
                old=w.work_scroll.verticalScrollBar().value();w.center_scroll.verticalScrollBar().setValue(w.center_scroll.verticalScrollBar().maximum());settle()
                check(w.work_scroll.verticalScrollBar().value()==old,theme+': independent detail and task scroll')
                before=deepcopy(w.rows);w.choose_pane(1);settle();QTest.mouseClick(w.delivery,Qt.MouseButton.LeftButton);settle()
                check(w.rows==before and getattr(w,'confirmation_count',0)==1,theme+': delivery control never silently completes anything')
                w.set_scope('dispatch');settle();check(w.list.count()==4,theme+': preparation navigation separate')
                w.set_scope('all');settle();check(w.list.count()==8,theme+': complete inquiry navigation')
                w.set_scope('unknown');settle();check(w.current_id=='g',theme+': undated route remains reachable')
                w.set_scope('dispatch');settle();capture(w,theme+'-dispatch-scope')
                check(w.card_buttons['dispatch'].isChecked() and not w.schedule_button.isChecked(),theme+': preparation scope visibly selected')
                w.set_scope('all');settle();capture(w,theme+'-all-scope')
                w.day.setDate(QDate(2026,11,14));w.set_scope('schedule');settle()
                check('b' in {r['id'] for r in w.visible},theme+': next-day unloading remains visible')
                capture(w,theme+'-next-day')
                def dialog_capture():
                    dialog=app.activeModalWidget();check(dialog is not None,theme+': manual request review is a separate view')
                    check(dialog.grab().save(str(out/(theme+'-pallet-request.png'))),theme+': instruction cases captured')
                    report['screens'].append(dict(file=theme+'-pallet-request.png',layout='request-dialog'))
                    dialog.reject()
                QTimer.singleShot(100,dialog_capture);w.show_request();settle()
            if scene=='long':
                w.choose_pane(0);settle();check(w.center_scroll.verticalScrollBar().maximum()>0,theme+': long verbatim special instructions scroll')
                check(w.special.text()==next(r for r in w.rows if r['id']=='a')['special'],theme+': no truncation of source special instructions')
                before_scroll=w.work_scroll.verticalScrollBar().value();w.center_scroll.verticalScrollBar().setValue(w.center_scroll.verticalScrollBar().maximum());settle()
                check(w.work_scroll.verticalScrollBar().value()==before_scroll,theme+': scrolling long instructions never moves checklist')
            w.hide();w.deleteLater();settle()
        w=Preview(theme);w.setWindowFlag(Qt.WindowType.FramelessWindowHint);w.resize(640,480);w.show();settle()
        check(w.width()==640 and w.height()==480,theme+': 640x480 logical minimum')
        check(w.compact_picker.isVisible() and not w.left.isVisible(),theme+': narrow record picker replaces permanent list')
        for pane in (0,1):
            w.choose_pane(pane);settle();capture(w,theme+'-narrow-'+('detail' if pane==0 else 'work'))
        w.work_scroll.ensureWidgetVisible(w.delivery);settle()
        check(visible_in(w.work_scroll,w.delivery),theme+': narrow delivery control reachable by independent task scroll')
        w.resize(1500,900);settle();check(not w.compact and w.center_scroll.isVisible() and w.work_scroll.isVisible(),theme+': resize restores all three columns')
        w.hide();w.deleteLater();settle()
    before=json.loads((ROOT/'preservation-before.json').read_text(encoding='utf8'))
    repo=ROOT.parent.parent
    check(all(hashlib.sha256((repo/rel).read_bytes()).hexdigest()==digest for rel,digest in before.items()),'all 886 protected product/build/release files unchanged')
    report['preserved_files']=len(before);report['passed']=True
finally:
    (out/'result.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
print(json.dumps(dict(passed=report['passed'],screens=len(report['screens']),checks=len(report['checks']),scale=args.scale)))
