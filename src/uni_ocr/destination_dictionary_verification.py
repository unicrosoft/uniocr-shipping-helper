"""Opt-in native approval/edit/delete -> subsequent real OCR -> reviewed candidate QA."""
from qa_company import selected_review
from dataclasses import asdict
import hashlib,json,subprocess,sys
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont
from PySide6.QtWidgets import QApplication,QFileDialog,QMessageBox
from PySide6.QtCore import Qt,QTimer
from PySide6.QtTest import QTest
from dictionary_ui import DictionaryManager
from dictionary_verification import drive,choose
from request_verification import window_for,close,wait
from destination_verification import discard
from request_review import RequestReview
from request_destination import SUGGESTIONS
from core import selection_text
from menu_verification import click_review

EXPRESSION='합성납품센터'


def ingest(app,window,path):
    picker=QFileDialog.getOpenFileNames
    try:
        QFileDialog.getOpenFileNames=lambda *a:([str(path)],'')
        QTest.mouseClick(window.workspace.request_button,Qt.MouseButton.LeftButton)
    finally:QFileDialog.getOpenFileNames=picker
    return window.workspace.current


def run(destination):
    root=Path(destination).resolve();root.mkdir(parents=True,exist_ok=False)
    app=QApplication.instance() or QApplication([]);window=None;manager=None
    report={'passed':False,'synthetic_only':True,'checks':[]}
    def check(v,label):
        if not v:raise AssertionError(label)
        report['checks'].append(label)
    try:
        image=Image.new('RGB',(1400,500),'white');draw=ImageDraw.Draw(image)
        draw.text((70,80),EXPRESSION,font=ImageFont.truetype('C:/Windows/Fonts/malgun.ttf',52),fill='black')
        path=root/'synthetic-expression.png';image.save(path);original=path.read_bytes()
        window=window_for(root);window.show();app.processEvents();w=window.workspace
        first=ingest(app,window,path);archive1=window.store.request_evidence(first.id)
        check(selection_text(archive1['packet'].sources[0].pages[0].words)==EXPRESSION,'existing local OCR reads the synthetic expression exactly')
        check(not archive1['classification']['candidates'].get(SUGGESTIONS),'unapproved expression is not learned automatically')
        check(first.customer==first.loading_place==first.unloading_place=='','unapproved intake keeps unknown business roles blank')
        saved_rules=[]
        def register(dialog):
            dialog.evidence.view.select(range(len(dialog.evidence.view.words)))
            dialog.inputs['unloading_place'].setText('사용자가 확인한 주소')
            def approve(editor):
                check(editor.kind.currentData()=='destination' and editor.expression.text()==EXPRESSION,'review approval pre-fills the selected original expression')
                check(editor.destination.text()=='사용자가 확인한 주소','review approval pre-fills the manually confirmed destination')
                QTest.mouseClick(editor.approve_button,Qt.MouseButton.LeftButton)
                check(editor.saved is not None,'native explicit approval persists a destination rule')
                saved_rules.append(editor.saved)
            drive(app,lambda:QTest.mouseClick(dialog.dictionary_destination_button,Qt.MouseButton.LeftButton),lambda:dialog.dictionary_dialog,approve)
            check(not dialog.destination_items,'approval does not reclassify the current request')
            check(window.store.get(first.id)==first and window.store.request_evidence(first.id)==archive1,'dictionary approval leaves current shipment and original archive unchanged')
            discard(dialog)
        drive(app,lambda:click_review(app,w),lambda:window.request_dialog,register)
        check(window.store.get(first.id)==first,'discarding the unsaved destination does not remove the independently approved rule')
        manager=DictionaryManager(window.store,window);manager.show();app.processEvents();choose(manager,saved_rules[0].id)
        def edit(editor):
            editor.destination.setText('수정 승인 주소');QTest.mouseClick(editor.approve_button,Qt.MouseButton.LeftButton)
            check(editor.saved is not None and editor.saved.revision==2,'native manager edit increments the destination rule revision')
            saved_rules.append(editor.saved)
        drive(app,lambda:QTest.mouseClick(manager.edit_button,Qt.MouseButton.LeftButton),lambda:manager.editor,edit)
        for width,height in ((820,560),(480,360)):
            manager.resize(width,height);QTest.qWait(30)
            check(all(c.isVisible() and manager.rect().contains(c.mapTo(manager,c.rect().center())) for c in
                (manager.destination_button,manager.edit_button,manager.delete_button)),f'dictionary controls fit at {manager.width()}x{manager.height()}')
            manager.grab().save(str(root/f'dictionary-{manager.width()}x{manager.height()}.png'))
        manager.reject();manager.deleteLater();manager=None;app.processEvents()
        second=ingest(app,window,path);archive2=window.store.request_evidence(second.id)
        candidate=archive2['classification']['candidates'][SUGGESTIONS][0]
        check(candidate['value']=='수정 승인 주소' and candidate['original_value']==EXPRESSION,'subsequent real OCR uses the edited rule as a source-linked candidate')
        check(second.customer==second.loading_place==second.unloading_place=='','a saved rule never confirms destination customer or pickup automatically')
        check(archive2['classification']['dictionary'][0]['revision']==2,'intake snapshots the rule actually used')
        def review(dialog):
            dialog.fill_empty_fields();check(not dialog.value().unloading_place,'autofill never confirms dictionary candidates')
            QTest.mouseClick(dialog.destination_preview,Qt.MouseButton.LeftButton)
            expected=dialog.evidence.view.selected_text();window.copy_text('합성 복사 대기');app.processEvents()
            dialog.evidence.view.setFocus();QTest.keyClick(dialog.evidence.view,Qt.Key.Key_C,Qt.KeyboardModifier.ControlModifier)
            wait(app,lambda:app.clipboard().text()==expected)
            check(expected==EXPRESSION,'Ctrl+C copies the original expression rather than the dictionary target')
            dialog.grab().save(str(root/'candidate.png'))
            QTest.mouseClick(dialog.destination_apply,Qt.MouseButton.LeftButton)
            dialog.save_button.click();check(dialog.saved is not None,'a reviewed dictionary candidate saves only after explicit application')
        drive(app,lambda:click_review(app,w),lambda:window.request_dialog,review)
        second=window.store.get(second.id)
        check(second.unloading_place=='수정 승인 주소' and second.customer==second.loading_place=='','accepted candidate updates destination only')
        check(window.store.request_evidence(second.id)==archive2,'accepting a candidate never changes original OCR or initial classification')
        manager=DictionaryManager(window.store,window);manager.show();app.processEvents();choose(manager,saved_rules[-1].id)
        def confirm():
            for box in QApplication.topLevelWidgets():
                if isinstance(box,QMessageBox) and box.parent() is manager:
                    QTest.mouseClick(box.button(QMessageBox.StandardButton.Yes),Qt.MouseButton.LeftButton)
        QTimer.singleShot(0,confirm);QTest.mouseClick(manager.delete_button,Qt.MouseButton.LeftButton)
        check(window.store.dictionary_entries()==(),'native deletion requires confirmation and removes the destination rule')
        manager.reject();manager.deleteLater();manager=None;app.processEvents()
        third=ingest(app,window,path);archive3=window.store.request_evidence(third.id)
        check(not archive3['classification']['candidates'].get(SUGGESTIONS),'future OCR stops using a deleted expression')
        check(len(window.store.list())==3 and all(t.state=='pending' for r in (first,second,third) for t in r.tasks),'three requests remain independent shipments with pending checklists')
        check(window.store.get(first.id)==first and window.store.request_evidence(first.id)==archive1,'older shipment and archive survive rule edit and deletion')
        check(window.store.request_evidence(second.id)==archive2 and path.read_bytes()==original,'deleted rule remains in historical extraction and original file stays unchanged')
        (root/'reopen-config.json').write_text(json.dumps({'synthetic_only':True,'records':{r.id:asdict(window.store.get(r.id)) for r in (first,second,third)},'review':second.id},ensure_ascii=False),encoding='utf-8')
        report['screen_ratio']=app.primaryScreen().devicePixelRatio();close(app,window);window=None
        command=([sys.executable,'--verify-destination-dictionary-reopen',str(root)] if getattr(sys,'frozen',False) else [sys.executable,str(Path(__file__).with_name('app.py')),'--verify-destination-dictionary-reopen',str(root)])
        child=subprocess.run(command,capture_output=True,timeout=120,creationflags=subprocess.CREATE_NO_WINDOW)
        reopened=json.loads((root/'reopen-result.json').read_text(encoding='utf-8'))
        check(child.returncode==0 and reopened['passed'],'fresh process preserves dictionary deletion and historical reviewed candidates')
        report['reopen']=reopened;report['passed']=True
    except Exception as exc:report['error']=type(exc).__name__+': '+str(exc)
    finally:
        if manager is not None:manager.reject();manager.deleteLater()
        if window is not None:close(app,window)
        app.clipboard().clear();(root/'destination-dictionary-verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    return 0 if report['passed'] else 1


def reopen(destination):
    root=Path(destination);config=json.loads((root/'reopen-config.json').read_text(encoding='utf-8'))
    if not config.get('synthetic_only'):return 1
    app=QApplication.instance() or QApplication([]);window=None;report={'passed':False,'checks':[]}
    def check(v,label):
        if not v:raise AssertionError(label)
        report['checks'].append(label)
    try:
        window=window_for(root);window.show();app.processEvents()
        check(window.store.dictionary_entries()==(),'deleted rule remains deleted after restart')
        check({r['id']:asdict(window.store.get(r['id'])) for r in window.store.list()}==config['records'],'all current shipment fields and tasks survive restart')
        record=window.store.get(config['review']);archive=window.store.request_evidence(record.id)
        before=hashlib.sha256(window.store.path.read_bytes()).hexdigest()
        dialog=selected_review(RequestReview(window.store,archive['packet'],window,record=record,archive=archive))
        try:
            dialog.show();QTest.qWait(30)
            check(dialog.destination_choices.count()==1 and dialog.classification.dictionary[0].revision==2,'historical rule snapshot remains reviewable after current deletion')
            check(dialog.value().unloading_place=='수정 승인 주소' and dialog.value().customer==dialog.value().loading_place=='','reopening keeps the reviewed destination without filling other roles')
            check(window.worker.ocr is None,'saved candidates open without initializing OCR')
        finally:dialog.reject();dialog.deleteLater();app.processEvents()
        check(hashlib.sha256(window.store.path.read_bytes()).hexdigest()==before,'read-only reopen does not change database bytes')
        report['passed']=True
    except Exception as exc:report['error']=type(exc).__name__+': '+str(exc)
    finally:
        if window is not None:close(app,window)
        (root/'reopen-result.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    return 0 if report['passed'] else 1
