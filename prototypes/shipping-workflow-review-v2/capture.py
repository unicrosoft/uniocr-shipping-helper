"""Synthetic-only native before/after captures; no product or database execution."""
import argparse
from copy import deepcopy
import hashlib
import json
import os
from pathlib import Path

p=argparse.ArgumentParser();p.add_argument('--scale',choices=('1','2'),required=True);args=p.parse_args()
os.environ['QT_SCALE_FACTOR']=args.scale
from PySide6.QtCore import Qt,QPoint,QRect
from PySide6.QtGui import QFontMetrics
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
from preview import Preview,approved

ROOT=Path(__file__).resolve().parent;out=ROOT/'captures'/('scale-'+args.scale);out.mkdir(parents=True,exist_ok=True)
app=QApplication([]);app.setStyle('Fusion');app.setQuitOnLastWindowClosed(False)
report=dict(passed=False,synthetic_only=True,product_changed=False,database_access=False,
            platform=app.platformName(),qt_scale=args.scale,checks=[],screens=[],metrics={})


def check(ok,name):
    report['checks'].append(dict(name=name,passed=bool(ok)))
    if not ok:raise AssertionError(name)


def settle():
    for _ in range(4):app.processEvents();QTest.qWait(25)


def inside(area,widget):
    return widget.isVisible() and area.viewport().rect().contains(widget.rect().translated(widget.mapTo(area.viewport(),QPoint())))


def capture(w,name):
    pix=w.grab();check(pix.save(str(out/(name+'.png'))),name+': saved Qt window pixels')
    report['screens'].append(dict(file=name+'.png',logical_size=[w.width(),w.height()],pixels=[pix.width(),pix.height()],
        layout='tabs' if w.compact else 'three-columns'))


def show(w):
    w.setWindowFlag(Qt.WindowType.FramelessWindowHint);w.showFullScreen();settle()
    check(w.width()==1920//int(args.scale) and w.height()==1080//int(args.scale),'native 1920x1080 physical pixels')


def close(w):w.hide();w.deleteLater();settle()


try:
    check(app.platformName()=='windows','Windows native Qt platform')
    for theme in ('dark','light'):
        before=approved.Preview(theme,'normal');show(before)
        check(before.current_id=='a','before uses same synthetic selected shipment')
        if before.compact:before.choose_pane(1);settle()
        original_sizes=[before.left.width(),before.center_scroll.width(),before.work_scroll.width()]
        capture(before,theme+'-before')
        report['metrics'][theme+'-before']=dict(task_font=before.task_buttons[0].font().pixelSize(),
            task_row=before.task_buttons[0].parentWidget().height(),help_font=before.work_intro.font().pixelSize(),
            delivery_height=before.delivery.height(),column_widths=original_sizes)
        close(before)
        after=Preview(theme,'normal');show(after)
        if after.compact:after.choose_pane(1);settle()
        capture(after,theme+'-after')
        report['metrics'][theme+'-after']=dict(task_font=after.task_buttons[0].font().pixelSize(),
            task_row=after.task_buttons[0].parentWidget().height(),help_font=after.work_intro.font().pixelSize(),
            delivery_height=after.delivery.height(),column_widths=[after.left.width(),after.center_scroll.width(),after.work_scroll.width()])
        check(after.task_buttons[0].font().pixelSize()==15,theme+': task body 15px')
        check(after.work_intro.font().pixelSize()==13,theme+': work help 13px')
        check(after.delivery.font().pixelSize()>=14,theme+': primary button at least 14px')
        if not after.compact:
            check(all(abs(a-b)<=2 for a,b in zip(original_sizes,[after.left.width(),after.center_scroll.width(),after.work_scroll.width()])),theme+': approved column proportions unchanged')
        check(all(inside(after.work_scroll,b) for b in after.task_buttons) and inside(after.work_scroll,after.delivery),theme+': five tasks and delivery action visible without scroll')
        original=deepcopy(after.rows)
        row=after.task_rows[1];QTest.mouseClick(row,Qt.MouseButton.LeftButton,pos=QPoint(row.width()-43,row.height()//2));settle()
        check(after.rows==original,theme+': full row demo never changes completed states')
        QTest.mouseClick(after.delivery,Qt.MouseButton.LeftButton);settle()
        check(after.rows==original and getattr(after,'confirmation_count',0)==1,theme+': existing explicit confirmation entry, no delivery mutation')
        close(after)
        heights={}
        for scene in ('short','urgent','proof','completed','items','auxiliary','long-address','long'):
            w=Preview(theme,scene);show(w);source=deepcopy(w.rows);r=next(r for r in w.rows if r['id']==w.current_id)
            heights[scene]=w.special.height()
            check(w.special.text()==r['special'],theme+'/'+scene+': special instructions remain verbatim')
            check([b.text().replace(' · 해당 없음','') for b in w.task_buttons]==approved.TASKS,theme+'/'+scene+': no task additions or removals')
            if w.compact:w.choose_pane(1);settle()
            check(all(inside(w.work_scroll,b) for b in w.task_buttons) and inside(w.work_scroll,w.delivery),theme+'/'+scene+': operations accessible without scroll')
            if w.compact:capture(w,theme+'-'+scene+'-work');w.choose_pane(0);settle()
            before_y=w.delivery.mapTo(w,QPoint()).y();before_scroll=w.work_scroll.verticalScrollBar().value()
            if scene=='items':
                check(w.items.isVisible(),theme+': detailed items expanded')
                check([tuple(w.items.item(i,j).text() for j in range(5)) for i in range(w.items.rowCount())]==r['items'],theme+': item-specification-quantity-note connections unchanged')
                w.center_scroll.ensureWidgetVisible(w.items);settle()
                check(w.items.verticalScrollBar().maximum()==0,theme+': small expanded table uses center-body scroll')
            if scene=='auxiliary':
                check(w.auxiliary.isVisible(),theme+': source-memo-history expanded')
                w.center_scroll.ensureWidgetVisible(w.auxiliary);settle()
            if scene=='long-address':
                for key,value in (('상차지',r['place']),('하차지',r['destination'])):
                    field=w.field_values[key];fm=QFontMetrics(field.font())
                    needed=fm.boundingRect(QRect(0,0,field.width(),10000),int(Qt.TextFlag.TextWordWrap),value).height()
                    check(field.text()==value and field.height()>=needed-2,theme+': '+key+' wraps without elision or clipping')
                check(w.center_scroll.horizontalScrollBar().maximum()==0,theme+': no horizontal address scroll')
            if scene=='long':
                check(w.center_scroll.verticalScrollBar().maximum()>0,theme+': long instructions scroll only in center')
                w.center_scroll.verticalScrollBar().setValue(w.center_scroll.verticalScrollBar().maximum());settle()
            if not w.compact:
                check(w.delivery.mapTo(w,QPoint()).y()==before_y and inside(w.work_scroll,w.delivery),theme+'/'+scene+': center expansion never moves or covers work actions')
            check(w.work_scroll.verticalScrollBar().value()==before_scroll and w.rows==source,theme+'/'+scene+': independent scroll and unchanged source data')
            if scene=='proof':
                check(r['proof'] and r['urgent'] and '증빙 확인 필요' in w.list.currentItem().text(),theme+': warning and urgent have textual cues')
                check(w.task_states[0].text()=='완료' and w.task_states[2].text()=='미완료',theme+': completion has explicit text cues')
            if scene=='completed':check(r['complete'] and '모두 완료' in w.list.currentItem().text(),theme+': completed shipment has textual cue')
            capture(w,theme+'-'+scene+('-detail' if w.compact else ''))
            close(w)
        check(heights['urgent']>heights['short'],theme+': multiline instructions grow naturally; short text stays compact')
        # The previous 9-item and visit variants retain all original states.
        for scene,count in (('legacy',9),('visit',5)):
            w=Preview(theme,scene);show(w)
            check(len(w.task_buttons)==count,theme+'/'+scene+': existing task count preserved')
            if scene=='visit':check(w.task_states[2].text()=='해당 없음' and not w.task_buttons[2].isEnabled(),theme+': visit not-applicable preserved')
            close(w)
        w=Preview(theme,'long-address');w.setWindowFlag(Qt.WindowType.FramelessWindowHint);w.resize(640,480);w.show();settle()
        check(w.width()==640 and w.height()==480 and w.compact_picker.isVisible(),theme+': narrow alternative layout preserved')
        for pane in (0,1):
            w.choose_pane(pane);settle()
            if pane==1:w.work_scroll.ensureWidgetVisible(w.delivery);settle();check(inside(w.work_scroll,w.delivery),theme+': narrow delivery button fully reachable')
            capture(w,theme+'-narrow-'+('detail' if pane==0 else 'work'))
        w.resize(1500,900);settle();check(not w.compact and w.work_scroll.isVisible() and w.center_scroll.isVisible(),theme+': resize returns to 3 columns')
        close(w)
    before=json.loads((ROOT/'preservation-before.json').read_text(encoding='utf8'));repo=ROOT.parent.parent
    check(all(hashlib.sha256((repo/name).read_bytes()).hexdigest()==digest for name,digest in before.items()),'product, releases and approved v1 byte-preserved')
    report['preserved_files']=len(before);report['passed']=True
finally:
    (out/'result.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
print(json.dumps(dict(passed=report['passed'],checks=len(report['checks']),screens=len(report['screens']),scale=args.scale)))
