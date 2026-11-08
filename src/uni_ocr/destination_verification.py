"""Opt-in native synthetic OCR -> suggestion preview/apply/cancel/save/restart QA."""
from qa_company import selected_review
from dataclasses import asdict
import hashlib,json,subprocess,sys
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont
from PySide6.QtWidgets import QApplication,QFileDialog,QMessageBox
from PySide6.QtCore import Qt,QTimer
from PySide6.QtTest import QTest
from request_verification import window_for,close,wait
from menu_verification import click_review
from dictionary_verification import drive
from request_review import RequestReview
from request_destination import SUGGESTIONS


def make_document(path):
    image=Image.new('RGB',(1800,950),'white');draw=ImageDraw.Draw(image)
    font=ImageFont.truetype('C:/Windows/Fonts/malgun.ttf',38)
    for y,text in ((50,'생산 출고요청서'),(150,'품명: 합성컵 수량: 120 단위: 박스'),
            (310,'주의해야 할 사항'),(395,'* 가상산업(합성유통) 전남 가상군 시험읍 가상로45'),
            (470,'000-000-0000'),(565,'* 합성물류 서울특별시 가상구 시험대로123')):
        draw.text((70,y),text,font=font,fill='black')
    image.save(path)


def discard(dialog):
    def click():
        for box in QApplication.topLevelWidgets():
            if isinstance(box,QMessageBox) and box.parent() is dialog:
                QTest.mouseClick(box.button(QMessageBox.StandardButton.Discard),Qt.MouseButton.LeftButton)
    QTimer.singleShot(0,click);dialog.reject()


def run(destination):
    root=Path(destination).resolve();root.mkdir(parents=True,exist_ok=False)
    app=QApplication.instance() or QApplication([]);window=None;report={'passed':False,'synthetic_only':True,'checks':[]}
    def check(v,label):
        if not v:raise AssertionError(label)
        report['checks'].append(label)
    try:
        path=root/'synthetic-destination.png';make_document(path);original=path.read_bytes()
        window=window_for(root);window.show();app.processEvents();w=window.workspace
        picker=QFileDialog.getOpenFileNames
        try:
            QFileDialog.getOpenFileNames=lambda *a:([str(path)],'')
            QTest.mouseClick(w.request_button,Qt.MouseButton.LeftButton)
        finally:QFileDialog.getOpenFileNames=picker
        check(len(w.rows)==1,'real local OCR automatically registers one shipment')
        identifier=w.rows[0]['id'];record=window.store.get(identifier);archive=window.store.request_evidence(identifier)
        check(record.customer==record.loading_place==record.unloading_place=='','suggestions never set customer pickup or destination automatically')
        check(len(archive['classification']['candidates'].get(SUGGESTIONS,[]))==2,'two warning addresses remain separate saved candidates')
        check(window.store.intake(identifier)['state']=='unreviewed' and len(record.tasks)==5,'unreviewed state and five independent checklist tasks remain')
        check(archive['packet'].sources[0].data==original,'original image bytes are archived unchanged')
        before=hashlib.sha256(window.store.path.read_bytes()).hexdigest()
        def canceled(dialog):
            check(dialog.destination_box.isVisible() and dialog.destination_choices.count()==2,'candidate controls are visible in review')
            check(dialog.inputs['unloading_place'].isVisible(),'unconfirmed destination field is reachable without expanding other information')
            dialog.fill_empty_fields();check(dialog.value().unloading_place=='','autofill does not confirm suggestions')
            window.copy_text('합성 클립보드 유지');app.processEvents()
            QTest.mouseClick(dialog.destination_preview,Qt.MouseButton.LeftButton)
            check(dialog.evidence.view.selected and app.clipboard().text()=='합성 클립보드 유지','preview highlights original OCR without copying or setting a field')
            for width,height in ((1100,760),(720,480)):
                dialog.resize(width,height);QTest.qWait(30)
                check(dialog.destination_apply.isVisible() and dialog.destination_preview.isVisible(),f'candidate buttons remain visible at {dialog.width()}x{dialog.height()}')
                dialog.grab().save(str(root/f'destination-{dialog.width()}x{dialog.height()}.png'))
            dialog.destination_choices.setCurrentIndex(1)
            expected=dialog.destination_items[1].data(0,Qt.ItemDataRole.UserRole).value
            QTest.mouseClick(dialog.destination_apply,Qt.MouseButton.LeftButton)
            check(dialog.value().unloading_place==expected and not dialog.value().customer and not dialog.value().loading_place,'explicit application fills only the chosen destination')
            discard(dialog)
        drive(app,lambda:click_review(app,w),lambda:window.request_dialog,canceled)
        check(asdict(window.store.get(identifier))==asdict(record) and hashlib.sha256(window.store.path.read_bytes()).hexdigest()==before,'discard confirmation preserves database bytes and original record')
        def saved(dialog):
            check(not dialog.value().unloading_place,'canceled input is not restored as a saved value')
            QTest.mouseClick(dialog.destination_apply,Qt.MouseButton.LeftButton)
            dialog.inputs['unloading_place'].setText('사용자가 확인한 합성 하차지')
            dialog.save_button.click();check(dialog.saved is not None,'candidate can be edited and saved through existing review')
        drive(app,lambda:click_review(app,w),lambda:window.request_dialog,saved)
        record=window.store.get(identifier)
        check(record.unloading_place=='사용자가 확인한 합성 하차지' and record.customer==record.loading_place=='','saved destination does not copy to customer or invent pickup')
        check(window.store.request_evidence(identifier)==archive,'original OCR and initial classification stay unchanged after applying and saving')
        check(all(t.state=='pending' for t in record.tasks),'candidate review does not complete checklist work')
        check(path.read_bytes()==original,'input file remains unchanged')
        (root/'reopen-config.json').write_text(json.dumps({'synthetic_only':True,'identifier':identifier,'record':asdict(record)},ensure_ascii=False),encoding='utf-8')
        report['screen_ratio']=app.primaryScreen().devicePixelRatio();close(app,window);window=None
        command=([sys.executable,'--verify-destination-reopen',str(root)] if getattr(sys,'frozen',False) else [sys.executable,str(Path(__file__).with_name('app.py')),'--verify-destination-reopen',str(root)])
        child=subprocess.run(command,capture_output=True,timeout=120,creationflags=subprocess.CREATE_NO_WINDOW)
        reopened=json.loads((root/'reopen-result.json').read_text(encoding='utf-8'))
        check(child.returncode==0 and reopened['passed'],'fresh process restores reviewed destination and original candidates')
        report['reopen']=reopened;report['passed']=True
    except Exception as exc:report['error']=type(exc).__name__+': '+str(exc)
    finally:
        if window is not None:close(app,window)
        app.clipboard().clear();(root/'destination-verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    return 0 if report['passed'] else 1


def reopen(destination):
    root=Path(destination);config=json.loads((root/'reopen-config.json').read_text(encoding='utf-8'))
    if not config.get('synthetic_only'):return 1
    app=QApplication.instance() or QApplication([]);window=None;report={'passed':False,'checks':[]}
    def check(v,label):
        if not v:raise AssertionError(label)
        report['checks'].append(label)
    try:
        window=window_for(root);window.show();app.processEvents();record=window.store.get(config['identifier'])
        check(asdict(record)==config['record'],'fresh process preserves reviewed fields checklist and memo')
        archive=window.store.request_evidence(record.id);before=hashlib.sha256(window.store.path.read_bytes()).hexdigest()
        dialog=selected_review(RequestReview(window.store,archive['packet'],window,record=record,archive=archive))
        try:
            dialog.show();QTest.qWait(30)
            check(dialog.destination_choices.count()==2,'saved candidates remain available after restart')
            check(dialog.value().unloading_place=='사용자가 확인한 합성 하차지','reopening does not replace the manually corrected destination')
            check(window.worker.ocr is None,'reviewing saved candidates does not initialize OCR')
        finally:dialog.reject();dialog.deleteLater();app.processEvents()
        check(hashlib.sha256(window.store.path.read_bytes()).hexdigest()==before,'viewing candidates leaves database bytes unchanged')
        report['passed']=True
    except Exception as exc:report['error']=type(exc).__name__+': '+str(exc)
    finally:
        if window is not None:close(app,window)
        (root/'reopen-result.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    return 0 if report['passed'] else 1
