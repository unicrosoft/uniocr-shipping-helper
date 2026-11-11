"""Synthetic review-layout, source assignment, and restart QA; no default DB."""
from qa_company import synthetic_company,selected_review
from dataclasses import asdict
import json
from pathlib import Path
import subprocess
import sys
from PySide6.QtCore import Qt
from PySide6.QtGui import QTextCursor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication,QDialog,QDialogButtonBox,QMessageBox,QLabel
from request_review import RequestReview,RecognitionDialog
from request_classification import classify
from request_document import SourceInput
from request_storage import RegistrationEvidence
from request_verification import window_for,close,wait,make_documents
from editor_verification import settle,answer


def exercise(app,window,root,packet,check,*,screenshots=False):
    draft=classify(packet,window.store.dictionary_entries())
    record=window.store.register_request(synthetic_company(draft.record),RegistrationEvidence(packet,draft.evidence()),automatic=True)
    archive=window.store.request_evidence(record.id);before=asdict(record)
    dialog=selected_review(RequestReview(window.store,packet,window,record=record,archive=archive))
    try:
        dialog.show();settle(app);layout=dialog.editor_layout
        check(layout.review and dialog.review_labels['customer'].isVisible(),'review uses shared grouped controls and existing status labels')
        check(dialog.initial==asdict(dialog.value()),'grouping never changes initially classified values')
        check(dialog.loading.value()==record.loading_date and dialog.unloading.value()==record.unloading_date,'classified schedules reach grouped controls')
        check(dialog.review_date_provenance==draft.date_provenance,'date provenance remains connected to original classification')
        for width,height in ((1240,820),(900,600),(720,440),(1240,820)):
            area=dialog.screen().availableGeometry();dialog.resize(min(width,area.width()-24),min(height,area.height()-48));settle(app)
            check(layout.scroll.horizontalScrollBar().maximum()==0,f'{width}: review form has no horizontal clipping')
            check(dialog.height()<=area.height()-32,f'{width}: review fits available desktop height')
            for pair in layout.pairs:
                if not pair.isVisible():continue
                check(pair.rect().contains(pair.left.geometry()) and pair.rect().contains(pair.right.geometry()),f'{width}: review pair fits its parent')
                check((pair.left.x()<pair.right.x() and pair.left.y()==pair.right.y()) if pair.two_columns else
                      pair.left.geometry().bottom()<pair.right.y(),f'{width}: review fields align without overlap')
            footer=dialog.findChild(QDialogButtonBox)
            check(footer.parentWidget().rect().contains(footer.geometry()) and not layout.scroll.isAncestorOf(footer),f'{width}: review actions stay outside form scrolling')
            check(dialog.evidence.isVisible() and dialog.review_tools.toggle.isVisible() and dialog.autofill_button.isVisible(),f'{width}: source and manual-tool entry remain available')
            QTest.mouseClick(dialog.review_tools.toggle,Qt.MouseButton.LeftButton);settle(app)
            check(dialog.target.isVisible() and dialog.assign_button.isVisible() and dialog.dictionary_manage_button.isVisible(),f'{width}: expanding retains source assignment and dictionary controls')
            QTest.mouseClick(dialog.review_tools.toggle,Qt.MouseButton.LeftButton);settle(app)
            if screenshots:dialog.grab().save(str(Path(root)/f'review-{record.shipment_type}-{width}.png'))
        check(asdict(dialog.value())==before,'resizing and grouping never dirty review values')
        visiting=record.shipment_type=='visit'
        check(layout.sections['visit'].isVisible()==visiting and layout.sections['schedules'].isVisible()!=visiting,'visit and general schedule groups follow the existing type')
        if not record.loading_date and not visiting:
            check(dialog.loading.unknown_day.isVisible() and not dialog.loading.day.isVisible(),'missing loading date stays unconfirmed instead of showing today')
        dialog.inputs['customer'].setFocus();QTest.keyClick(dialog.inputs['customer'],Qt.Key.Key_Tab)
        check(app.focusWidget() is dialog.inputs['recipient'],'grouped review Tab order starts with customer then recipient')
        if len(dialog.evidence.page_refs)>1:dialog.evidence.pages.setCurrentIndex(1)
        source,page=dialog.evidence.page_refs[dialog.evidence.pages.currentIndex()]
        dialog.evidence.mode.setCurrentIndex(1);settle(app)
        check(dialog.evidence.text.toPlainText(),'initial OCR mode remains readable')
        dialog.evidence.mode.setCurrentIndex(0);dialog.evidence.tabs.setCurrentIndex(1);settle(app)
        raw=dialog.evidence.text.toPlainText();selected=raw[:min(6,len(raw))]
        cursor=dialog.evidence.text.textCursor();cursor.setPosition(0)
        cursor.setPosition(len(selected),QTextCursor.MoveMode.KeepAnchor);dialog.evidence.text.setTextCursor(cursor)
        dialog.evidence.text.setFocus();QTest.keyClick(dialog.evidence.text,Qt.Key.Key_C,Qt.KeyboardModifier.ControlModifier)
        wait(app,lambda:app.clipboard().text()==selected,timeout=8)
        check(app.clipboard().text()==selected,'partial source text Ctrl+C uses the original clipboard writer')
        dialog.review_tools.open();settle(app)
        dialog.target.setCurrentIndex(dialog.target.findData('recipient'));dialog.assign_button.click();settle(app)
        check(dialog.inputs['recipient'].text()==selected,'selected original text reaches its grouped target')
        check(dialog.assignments[-1]['source_id']==source.id and dialog.assignments[-1]['page']==page.index,'manual assignment keeps source and page provenance')
        check(asdict(window.store.get(record.id))==before,'source assignment never writes before review Save')
        candidate=next(c for values in dialog.classification.candidates.values() for c in values if c.words)
        dialog.show_candidate(candidate);settle(app)
        check(dialog.evidence.view.selected==set(candidate.words) and dialog.left_tabs.currentIndex()==0,'candidate source jump still highlights exact OCR words')
        dialog.save();updated=window.store.get(record.id)
        check(dialog.saved is not None and updated.recipient==selected,'grouped review Save persists the reviewed target')
        check(updated.items==record.items and updated.tasks==record.tasks and updated.special==record.special,'review layout preserves items tasks and literal special text')
        check(window.store.request_evidence(record.id)==archive and archive['packet']==packet,'saved original bytes OCR and initial classification remain immutable')
        again=selected_review(RequestReview(window.store,packet,window,record=updated,archive=archive))
        try:
            again.show();settle(app)
            check(asdict(again.value())==asdict(updated),'reopening review restores saved fields without reclassifying user input')
            again.inputs['recipient'].setText('미저장 검수 내용')
            answer(app,QMessageBox.StandardButton.Discard,again.close)
            check(window.store.get(record.id).recipient==selected,'discarding grouped review never overwrites saved values')
        finally:again.done(QDialog.DialogCode.Rejected);again.deleteLater()
        window.reveal_intake(updated);settle(app)
        check(window.workspace.current.id==record.id,'reviewed shipment remains directly reachable from the daily screen')
        return record.id
    finally:
        dialog.done(QDialog.DialogCode.Rejected);dialog.deleteLater();app.clipboard().clear();settle(app)


def run(destination):
    root=Path(destination).resolve();root.mkdir(parents=True,exist_ok=False)
    app=QApplication.instance() or QApplication([]);window=None
    report={'passed':False,'synthetic_only':True,'production_db_opened':False,'checks':[]}
    def check(value,label):
        if not value:raise AssertionError(label)
        report['checks'].append(label)
    try:
        window=window_for(root);window.show()
        pdf,_,_=make_documents(root)
        recognition=RecognitionDialog((SourceInput(path=str(pdf)),),window)
        check(bool(recognition.exec()),'real local OCR reads both pages of the synthetic PDF')
        identifier=exercise(app,window,root,recognition.packet,check,screenshots=True)
        from visit_verification import make_document
        visit=RecognitionDialog((SourceInput(path=str(make_document(root))),),window)
        check(bool(visit.exec()),'real local OCR reads the synthetic visit request')
        exercise(app,window,root,visit.packet,check,screenshots=True)
        expected={row['id']:asdict(window.store.get(row['id'])) for row in window.store.list()}
        (root/'reopen-config.json').write_text(json.dumps({'synthetic_only':True,'records':expected,'selected':identifier},ensure_ascii=False),encoding='utf-8')
        report['screen_ratio']=window.devicePixelRatioF();close(app,window);window=None
        command=[sys.executable]+([] if getattr(sys,'frozen',False) else [str(Path(__file__).with_name('app.py'))])+['--verify-review-layout-reopen',str(root)]
        child=subprocess.run(command,capture_output=True,timeout=90,creationflags=subprocess.CREATE_NO_WINDOW)
        report['reopen']=json.loads((root/'reopen-result.json').read_text(encoding='utf-8'))
        check(child.returncode==0 and report['reopen']['passed'],'fresh process restores the saved reviews and their source archives')
        report['passed']=True
    except Exception as exc:report['error']=type(exc).__name__+': '+str(exc)
    finally:
        if window is not None:close(app,window)
        (root/'review-layout-verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    return 0 if report['passed'] else 1


def reopen(destination):
    root=Path(destination);config=json.loads((root/'reopen-config.json').read_text(encoding='utf-8'))
    if not config.get('synthetic_only'):return 1
    app=QApplication.instance() or QApplication([]);window=None;report={'passed':False,'checks':[]}
    try:
        window=window_for(root);window.show()
        assert {row['id']:asdict(window.store.get(row['id'])) for row in window.store.list()}==config['records']
        report['checks'].append('all reviewed values items tasks and timestamps survive restart')
        for identifier in config['records']:
            record=window.store.get(identifier);archive=window.store.request_evidence(identifier)
            d=selected_review(RequestReview(window.store,archive['packet'],window,record=record,archive=archive))
            try:
                d.show();settle(app);assert asdict(d.value())==asdict(record)
                assert d.review_date_provenance==archive['classification']['date_provenance']
            finally:d.done(QDialog.DialogCode.Rejected);d.deleteLater()
        report['checks'].append('grouped review and date provenance reconnect after restart')
        window.reveal_intake(window.store.get(config['selected']));settle(app)
        title=window.workspace.detail.findChild(QLabel,'detailCustomer')
        assert title.font().pixelSize()==46
        report['checks'].append('daily detail customer uses doubled 46px font after restart')
        report['passed']=True
    except Exception as exc:report['error']=type(exc).__name__+': '+str(exc)
    finally:
        if window is not None:close(app,window)
        (root/'reopen-result.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    return 0 if report['passed'] else 1
