"""Native Qt prototype checks. Only synthetic state and requested output captures."""
import argparse
from copy import deepcopy
from dataclasses import replace
from hashlib import sha256
import json
import os
import faulthandler
from pathlib import Path

from preview import Preview,AUDIT,install_fonts
from model import Review,ActualPallets,RAW_SPECIAL
from PySide6.QtCore import Qt,QTimer,QPoint,QRect
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication,QMessageBox,QCheckBox

parser=argparse.ArgumentParser();parser.add_argument('--output',type=Path,required=True)
parser.add_argument('--destination-label',default='QA-하차처-가상지점');args=parser.parse_args()
out=args.output.resolve();out.mkdir(parents=True,exist_ok=False)
app=QApplication([]);install_fonts(app);app.setQuitOnLastWindowClosed(False)
scale=float(os.environ.get('QT_SCALE_FACTOR','1'));checks=[];captures=[];constraints=[]
faulthandler.dump_traceback_later(20,repeat=True)

def settle():app.processEvents();QTest.qWait(50);app.processEvents()
def check(ok,caption):
    checks.append({'name':caption,'passed':bool(ok)})
    if not ok:raise AssertionError(caption)
def click(control,area=None):
    if area:
        area.ensureWidgetVisible(control);settle()
        check(area.viewport().rect().contains(QRect(control.mapTo(area.viewport(),QPoint()),control.size())),'scrolled action wholly inside viewport: '+control.text())
    check(control.isVisible() and control.isEnabled(),'visible enabled action: '+control.text())
    if isinstance(control,QCheckBox):
        before=control.isChecked()
        QTest.mouseClick(control,Qt.MouseButton.LeftButton,pos=QPoint(9,control.height()//2));settle()
        check(control.isChecked()!=before,'checkbox indicator click changes state: '+control.text())
    else:QTest.mouseClick(control,Qt.MouseButton.LeftButton);settle()
def fill(control,value,area=None):
    if area:area.ensureWidgetVisible(control);settle()
    control.setFocus();control.selectAll();QTest.keyClick(control,Qt.Key.Key_Backspace)
    QTest.keyClicks(control,value);settle()
def fit(w,compact=False):
    area=w.screen().availableGeometry()
    width,height=(640,480) if compact else (min(1460,area.width()-36),min(940,area.height()-70))
    if scale==2 and not compact:width,height=min(936,area.width()-30),min(468,area.height()-60)
    w.resize(max(640,width),max(400,height));w.show();settle()
    w.move(area.x()+max(0,(area.width()-w.frameGeometry().width())//2),area.y()+max(0,(area.height()-w.frameGeometry().height())//2));settle()
    check(area.contains(w.frameGeometry()),'native prototype frame fits available screen')
    w.splitter.setSizes([w.width()*51//100,w.width()*49//100]);settle()
def shot(w,name):
    path=out/(name+'.png');check(w.grab().save(str(path)),'capture '+name)
    captures.append({'file':path.name,'logical_size':[w.width(),w.height()],'dpr':w.devicePixelRatioF(),'theme':w.theme,'tab':w.right.currentIndex()})
def footer(w):
    for control in (w.group_button,w.pallet_button,w.request_button,w.findings_button,w.close_button):
        r=QRect(control.mapTo(w,QPoint()),control.size())
        check(control.isVisible() and w.rect().contains(r),'footer action inside window: '+control.text())
def close(w):w.model.dirty=False;w.done(0);w.deleteLater();settle()

try:
    for theme in ('dark','light'):
        w=Preview(theme,args.destination_label);fit(w);m=w.model
        immutable=deepcopy((m.rows,m.existing_history,m.existing_manual,m.actual,m.dispatch_state,m.receipt_state,m.pallet_close_state))
        raw=w.original.toPlainText();source=w.view.source_sha
        check(m.total_boxes==864 and m.printed_pallets==12 and m.approved_pallets is None,'explicit 864 boxes / 12 printed pallets before approval')
        check('명시됨' in w.source_pallet.text() and '미확인' in w.actual_pallet.text(),'printed pallet quantity explicit, actual separately unknown')
        footer(w);shot(w,theme+'-initial')
        click(w.row_boxes['row-b']);check(m.total_boxes==648 and m.printed_pallets==9 and len(m.rows)==2,'source row deselection excludes only chosen quantity')
        click(w.row_boxes['row-b']);check(m.total_boxes==864 and m.printed_pallets==12,'source row selection restores printed totals')
        w.items.setCurrentCell(1,0);w.focus_item(1,0);settle()
        check(w.view.focus_marker.rect()==w.view.rects['row-b'],'item reference focuses the matching unchanged source row')
        click(w.group_button);click(w.pallet_button)
        check(m.group_confirmed and m.approved_pallets==12 and m.actual is None,'group and requested pallets approved without actual departure')
        click(w.link_button,w.group_scroll)
        check(m.linked_destination==args.destination_label and '상세 주소 확인 필요' in w.destination_state.text(),'destination linked only as place, no invented address')
        check(all(not f.text() for f in w.schedule_inputs.values()),'date range has not filled dates or clock fields')
        w.right.setCurrentIndex(1);settle()
        hand_source=next(b for b in w.findChildren(__import__('PySide6.QtWidgets',fromlist=['QPushButton']).QPushButton) if b.text()=='수기 원문 위치')
        click(hand_source,w.review_scroll)
        check(w.view.focus_marker.rect().top()==880 and w.view.mapToScene(w.view.viewport().rect()).boundingRect().intersects(w.view.focus_marker.rect()),'handwriting location is highlighted and brought into source viewport')
        check(not w.hand_apply.isEnabled() and m.total_boxes==864,'handwriting add disabled with visible confirmation reason')
        click(w.hand_check,w.review_scroll);click(w.hand_apply,w.review_scroll)
        check(m.total_boxes==869 and m.printed_boxes==864 and m.hand.source=='수기 문구 · 원문 하단','explicit hand addition creates separate source and 869 total')
        check(m.approved_pallets==12 and m.actual is None,'adding boxes does not change approved pallets or actual count')
        shot(w,theme+'-hand-confirmed')
        fill(w.hand_fields['boxes'],'6',w.review_scroll)
        check(m.total_boxes==869 and not w.hand_check.isChecked() and not w.hand_apply.isEnabled(),'edited handwritten quantity does not immediately change total')
        click(w.hand_cancel_edit,w.review_scroll)
        check(w.hand_fields['boxes'].text()=='5' and m.total_boxes==869,'cancel edit restores last confirmed handwriting')
        fill(w.hand_fields['boxes'],'6',w.review_scroll);click(w.hand_check,w.review_scroll);click(w.hand_apply,w.review_scroll)
        check(m.total_boxes==870,'explicit handwriting correction changes total')
        click(w.hand_remove,w.review_scroll);check(m.total_boxes==864 and m.hand is None,'cancel addition restores printed total and keeps source')
        fill(w.hand_fields['boxes'],'5',w.review_scroll);click(w.hand_check,w.review_scroll);click(w.hand_apply,w.review_scroll)
        check(m.total_boxes==869,'handwritten item can be explicitly added again')
        fill(w.schedule_inputs['loading_date'],'2034-11-17',w.review_scroll)
        check('상차 예정 : 2034-11-17' not in m.request_example(),'typed date is not yet an approved schedule')
        click(w.schedule_button,w.review_scroll)
        check('상차 예정 : 2034-11-17 / 시각 미정' in m.request_example() and not m.schedule_input['unloading_date'],'only manually confirmed schedule enters example')
        click(w.schedule_button,w.review_scroll);fill(w.schedule_inputs['loading_date'],'',w.review_scroll)
        check(m.approved_schedule is None and all(not v for v in m.schedule_input.values()),'schedule approval reversible and original range retained')
        shot(w,theme+'-schedule-hand')
        before_text=w.hand_fields['note'].text();field_id=id(w.hand_fields['note'])
        click(w.focus_button);click(w.focus_button)
        check(w.hand_fields['note'].text()==before_text and id(w.hand_fields['note'])==field_id and m.hand.boxes==5,'source enlargement keeps same edit widgets and confirmed hand item')
        click(w.request_button)
        body=w.request_text.toPlainText()
        check('파레트 : AJ 12p' in body and '박스 수 : 869box' in body and RAW_SPECIAL in body,'request example uses approved quantity and exact pallet instruction')
        check('상차 예정 : 확인 필요' in body and '하차 예정 : 확인 필요' in body,'unresolved date range never becomes a two-day schedule')
        check(not w.copy_button.isEnabled(),'no real copy, send or dispatch acceptance attached')
        footer(w);shot(w,theme+'-request')
        w.toggle_theme();settle();w.toggle_theme();settle()
        check(m.total_boxes==869 and m.approved_pallets==12,'theme changes preserve confirmed values')
        timer=QTimer(w);timer.setInterval(10)
        def keep_editing():
            box=QApplication.activeModalWidget()
            if isinstance(box,QMessageBox):next(b for b in box.buttons() if b.text()=='계속 검토').click()
        timer.timeout.connect(keep_editing);timer.start();w.reject();timer.stop();settle()
        check(w.isVisible() and m.dirty and m.total_boxes==869,'cancel close preserves unsaved review')
        check(sha256(w.view.source_bytes).hexdigest()==source and w.original.toPlainText()==raw,'synthetic paper bytes and source text unchanged')
        check(deepcopy((m.rows,m.existing_history,m.existing_manual,m.actual,m.dispatch_state,m.receipt_state,m.pallet_close_state))==immutable,'prior history, manual request and all completion states unchanged')
        constraints.append({'theme':theme,'source_viewport_height':w.view.viewport().height(),'source_viewport_width':w.view.viewport().width(),'note':'Original width-fit view requires scrolling; this is not a full-page-at-once guarantee'})
        if scale==1:
            fit(w,compact=True);w.right.setCurrentIndex(0);settle();footer(w);shot(w,theme+'-small')
        else:
            w.right.setCurrentIndex(0);w.group_scroll.verticalScrollBar().setValue(0);settle();footer(w);shot(w,theme+'-compact')
        close(w)
    m=Review(args.destination_label,actual=ActualPallets(11,'합성 기존 증빙 확인 예시'));w=Preview('dark',args.destination_label,m);fit(w)
    click(w.group_button);click(w.pallet_button);w.group_scroll.ensureWidgetVisible(w.actual_pallet);settle()
    check(m.printed_pallets==12 and m.approved_pallets==12 and m.actual.quantity==11,'12 source / 12 approved / 11 actual remain independent')
    check('-1판' in w.pallet_difference.text() and m.pallet_close_state=='pending','actual difference visible without completing pallet closing')
    shot(w,'actual-difference');close(w)
    base=Review(args.destination_label);other=replace(base.rows[1],destination='QA-다른 하차지')
    m=Review(args.destination_label,rows=(base.rows[0],other));w=Preview('dark',args.destination_label,m);fit(w)
    check(not w.group_button.isEnabled() and bool(w.conflict.text()),'conflicting destinations disable grouping with visible reason')
    shot(w,'condition-conflict');close(w)
    check(AUDIT=={'database_attempts':0,'network_attempts':0},'no attempted database or Python network operations')
    result={'passed':True,'prototype_only':True,'scale':scale,'checks':checks,'captures':captures,'constraints':constraints,'audit':AUDIT,
            'production_ocr_or_database_or_executable_verified':False,'manual_schedule_entry':'2034-11-17 entered by the test, not OCR extraction'}
    (out/'result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'scale':scale,'passed':True,'checks':len(checks),'captures':len(captures),'audit':AUDIT}),flush=True)
    faulthandler.cancel_dump_traceback_later()
except BaseException as exc:
    (out/'failure.json').write_text(json.dumps({'passed':False,'error':str(exc),'checks':checks,'captures':captures,'audit':AUDIT},ensure_ascii=False,indent=2),encoding='utf-8')
    raise
