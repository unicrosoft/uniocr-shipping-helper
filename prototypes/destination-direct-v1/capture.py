"""Synthetic native Qt design checks; uses real PageView selection, no storage/OCR."""
import argparse
from dataclasses import replace
from hashlib import sha256
import json
import os
from pathlib import Path

from preview import Preview,PageView,AUDIT,install_fonts
from PySide6.QtCore import Qt,QPoint,QRect,QTimer
from PySide6.QtGui import QTextCursor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication,QMessageBox

parser=argparse.ArgumentParser();parser.add_argument('--output',type=Path,required=True);args=parser.parse_args()
out=args.output.resolve();out.mkdir(parents=True,exist_ok=False)
app=QApplication([]);install_fonts(app);app.setQuitOnLastWindowClosed(False)
scale=float(os.environ.get('QT_SCALE_FACTOR','1'));checks=[];captures=[]
def settle():app.processEvents();QTest.qWait(50);app.processEvents()
def check(ok,label):
    checks.append({'name':label,'passed':bool(ok)})
    if not ok:raise AssertionError(label)
def fit(w,small=False):
    area=w.screen().availableGeometry();width,height=(640,480) if small else (min(1320,area.width()-36),min(900,area.height()-70))
    if scale==2 and not small:width,height=min(936,area.width()-30),min(468,area.height()-60)
    w.resize(max(640,width),max(400,height));w.show();settle();w.move(area.x()+max(0,(area.width()-w.frameGeometry().width())//2),area.y()+max(0,(area.height()-w.frameGeometry().height())//2));settle()
    w.splitter.setSizes([w.width()*52//100,w.width()*48//100]);settle();w.fit_source();settle()
    check(area.contains(w.frameGeometry()),'native design window fits desktop')
def shot(w,name):
    check(w.grab().save(str(out/(name+'.png'))),'capture '+name)
    captures.append({'file':name+'.png','theme':w.theme,'logical_size':[w.width(),w.height()],'dpr':w.devicePixelRatioF(),'source_height':w.view.viewport().height()})
def click_word(w,index):
    rect=w.view.polygons[index].boundingRect();w.view.ensureVisible(rect,10,10);settle()
    QTest.mouseClick(w.view.viewport(),Qt.MouseButton.LeftButton,pos=w.view.mapFromScene(rect.center()));settle()
def click(control,area=None):
    if area:area.ensureWidgetVisible(control);settle()
    check(control.isVisible() and control.isEnabled(),'active control '+control.text());QTest.mouseClick(control,Qt.MouseButton.LeftButton);settle()
def correct_candidate(w):
    cursor=w.candidate.document().find('샤');check(not cursor.isNull(),'candidate contains intentionally misread character')
    cursor.insertText('사');settle()
def modal(action,pick,save_name=None):
    seen=[];timer=QTimer();timer.setInterval(10)
    def answer():
        box=QApplication.activeModalWidget()
        if isinstance(box,QMessageBox):
            if not seen:
                seen.append(box.windowTitle())
                check(box.screen().availableGeometry().contains(box.frameGeometry()),'confirmation frame fits available desktop')
                if save_name:check(box.grab().save(str(out/(save_name+'.png'))),'capture confirmation '+save_name)
            if pick in ('yes','no'):box.button(QMessageBox.StandardButton.Yes if pick=='yes' else QMessageBox.StandardButton.No).click()
            else:next(b for b in box.buttons() if b.text()==pick).click()
    timer.timeout.connect(answer);timer.start()
    try:action()
    finally:timer.stop()
    settle();check(bool(seen),'explicit modal shown')
def close(w):w.model.dirty=False;w.done(0);w.deleteLater();settle()

try:
    for theme in ('dark','light'):
        w=Preview(theme,grouped=True);fit(w);m=w.model
        initial=tuple((p.image,p.words) for p in w.pages);other=m.other_value
        check(type(w.view) is PageView and type(w.view).__module__=='ocr_view','existing PageView reused without replacing its selection methods')
        check(not w.apply_button.isEnabled() and not w.save_button.isEnabled(),'empty selection cannot apply or save')
        shot(w,theme+'-empty')
        click_word(w,1);raw=w.view.selected_text()
        check(raw=='합성상샤-가상지점' and w.raw.toPlainText()==raw and w.candidate.toPlainText()==raw,'single word selection feeds exact OCR text and initial candidate')
        check(m.field_value=='' and m.selection.page==0 and m.selection.word_indices==(1,),'selection includes position but does not change destination')
        shot(w,theme+'-selected')
        correct_candidate(w)
        check(w.raw.toPlainText()==raw and w.candidate.toPlainText()=='합성상사-가상지점' and w.view.words[1].text==raw,'candidate correction does not mutate OCR words')
        shot(w,theme+'-corrected')
        w.mode.setCurrentIndex(1);settle()
        check(not w.apply_button.isEnabled() and w.candidate.toPlainText()=='합성상사-가상지점','OCR version change retains correction but requires fresh selection')
        w.mode.setCurrentIndex(0);settle();click_word(w,1)
        check(w.apply_button.isEnabled() and m.candidate=='합성상사-가상지점','reselect original basis restores valid corrected candidate')
        click(w.apply_button)
        check(m.field_value=='합성상사-가상지점' and m.initial_value=='' and len(m.pending_assignments)==1,'apply changes only current unsaved form')
        check(len(m.pending_assignments[0]['members'])==2 and m.other_value==other,'common destination scoped to two current members only')
        check(m.dispatch_state==m.close_state=='pending' and not w.save_button.isEnabled(),'no dispatch or closing and no actual final save')
        chosen=set(w.view.selected);w.current_field.setFocus();w.current_field.selectAll();settle()
        check(w.view.selected==chosen and len(w.annotation)==1,'field text focus and applied-origin outline do not change source copy selection')
        w.right.ensureWidgetVisible(w.current_field);settle();shot(w,theme+'-applied')
        # The same text at another origin must not reuse the corrected candidate silently.
        click_word(w,3);check(m.stale and not w.apply_button.isEnabled() and m.field_value=='합성상사-가상지점','duplicate phrase at a different position requires fresh candidate')
        check(m.selection.word_indices==(3,) and m.candidate_origin.word_indices==(1,),'duplicate occurrences retain distinct word references')
        modal(w.refresh_candidate,'no');check(m.candidate=='합성상사-가상지점','cancel candidate replacement keeps correction')
        modal(w.refresh_candidate,'yes');check(m.candidate_origin.word_indices==(3,) and m.candidate==raw,'explicit refresh uses newly selected origin')
        click(w.cancel_button,w.right);check(m.field_value=='합성상사-가상지점' and not w.view.selected,'selection cancel does not undo prior form application')
        # Multi-page, multiline selection: real PageView mouse drag.
        w.page_choice.setCurrentIndex(1);settle();w.fit_source();settle()
        boxes=[p.boundingRect() for p in w.view.polygons[:7]];bounds=boxes[0]
        for rect in boxes[1:]:bounds=bounds.united(rect)
        w.view.ensureVisible(bounds,5,5);settle();a=w.view.mapFromScene(bounds.topLeft())-QPoint(3,3);b=w.view.mapFromScene(bounds.bottomRight())+QPoint(3,3)
        QTest.mousePress(w.view.viewport(),Qt.MouseButton.LeftButton,pos=a);QTest.mouseMove(w.view.viewport(),b,delay=50);QTest.mouseRelease(w.view.viewport(),Qt.MouseButton.LeftButton,pos=b);settle()
        check('\n' in w.raw.toPlainText() and '시험로' in w.raw.toPlainText(),'existing mouse drag selects consecutive multiline phrase')
        check(m.selection.page==1 and m.field_value=='합성상사-가상지점','new page selection does not overwrite current destination')
        shot(w,theme+'-multiline')
        long_text='QA-긴 하차지 '+('합성 문구 '*100);w.candidate.setPlainText(long_text);settle()
        check(m.candidate==long_text and w.raw.toPlainText()!='' and m.field_value=='합성상사-가상지점','long candidate remains separate from raw and form')
        w.toggle_source();settle();w.toggle_source();settle();w.toggle_theme();w.toggle_theme();settle()
        check(w.candidate.toPlainText()==long_text,'enlargement and theme preserve unsaved long candidate')
        modal(w.reject,'yes');check(w.isVisible() and m.candidate==long_text,'cancel close preserves pending candidate')
        check(not m.change_context('other',('다른 출고',),existing=other),'unsaved context change cannot silently propagate selection')
        check(tuple((p.image,p.words) for p in w.pages)==initial and m.other_value==other,'synthetic images, word geometry, raw recognition and other record remain unchanged')
        for control in (w.apply_button,w.save_button):check(w.rect().contains(QRect(control.mapTo(w,QPoint()),control.size())),'fixed footer control inside window')
        if scale==1:fit(w,small=True);shot(w,theme+'-small-long')
        else:shot(w,theme+'-compact-long')
        close(w)
    w=Preview('dark',existing='QA-기존 하차지');fit(w);click_word(w,1);correct_candidate(w)
    before=w.model.field_value;modal(w.apply_candidate,'기존 값 유지','overwrite-confirm')
    check(w.model.field_value==before and w.model.candidate=='합성상사-가상지점','replacement cancellation preserves existing value and candidate')
    modal(w.apply_candidate,'교체 적용');check(w.model.field_value=='합성상사-가상지점' and w.model.initial_value==before,'explicit replacement remains unsaved')
    shot(w,'overwrite-applied');close(w)
    w=Preview('dark');fit(w);click_word(w,1);correct_candidate(w);original=w.candidate.toPlainText()
    w.pages=(w.pages[0],replace(w.pages[1],image=b'bad-image'));w.page_choice.setCurrentIndex(1);settle()
    check(not w.apply_button.isEnabled() and w.candidate.toPlainText()==original and w.model.field_value=='','unreadable image preserves pending candidate and blocks stale application')
    shot(w,'unavailable-image');close(w)
    w=Preview('light',grouped=True,conflicting=True);fit(w);click_word(w,1)
    modal(w.apply_candidate,'기존 값 유지','group-conflict-confirm');check(not w.model.pending_assignments,'different row candidates require confirmation without propagation');close(w)
    check(AUDIT=={'database_attempts':0,'network_attempts':0},'no database or Python network attempts')
    result={'passed':True,'prototype_only':True,'scale':scale,'checks':checks,'captures':captures,'audit':AUDIT,'existing_component':'src/uni_ocr/ocr_view.py::PageView',
            'ocr_engine_called':False,'production_store_called':False,'windows_ime_verified':False}
    (out/'result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'scale':scale,'checks':len(checks),'captures':len(captures),'audit':AUDIT}),flush=True)
except BaseException as exc:
    (out/'failure.json').write_text(json.dumps({'error':str(exc),'checks':checks,'captures':captures,'audit':AUDIT},ensure_ascii=False,indent=2),encoding='utf-8');raise
