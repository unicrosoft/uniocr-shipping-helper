"""Opt-in real synthetic PDF OCR, second-page row focus, copy and restart QA."""
from qa_company import selected_review
from dataclasses import asdict
import hashlib,json,subprocess,sys
from pathlib import Path
from PIL import Image
from PySide6.QtWidgets import QApplication,QFileDialog
from PySide6.QtCore import Qt,QRectF
from PySide6.QtTest import QTest
from row_verification import make_document
from request_verification import window_for,wait,close
from dictionary_verification import drive
from menu_verification import click_review
from core import selection_text


def inspect_focus(app,dialog,check):
    pane=dialog.evidence;focus=pane.row_focus
    wait(app,lambda:focus.marker is not None and pane.view.viewport().rect().contains(pane.view.mapFromScene(focus.marker.rect().center())))
    check(pane.page_refs[pane.pages.currentIndex()][1].index==1,'review automatically opens original PDF page two')
    check(focus.location.row==3 and focus.location.row_count==4 and '2쪽' in focus.label.text(),'review identifies row three of four')
    check(not pane.view.selected,'automatic highlight does not create a copy selection')
    check(focus.marker.acceptedMouseButtons()==Qt.MouseButton.NoButton,'row annotation does not intercept mouse input')


def run(destination):
    root=Path(destination).resolve();root.mkdir(parents=True,exist_ok=False)
    app=QApplication.instance() or QApplication([]);window=None;report={'passed':False,'synthetic_only':True,'checks':[]}
    def check(value,label):
        if not value:raise AssertionError(label)
        report['checks'].append(label)
    try:
        make_document(root/'first.png');make_document(root/'second.png',('31','32','33','34'))
        path=root/'synthetic-dispatch.pdf'
        with Image.open(root/'first.png') as first,Image.open(root/'second.png') as second:
            first.convert('RGB').save(path,save_all=True,append_images=[second.convert('RGB')],resolution=144)
        original_hash=hashlib.sha256(path.read_bytes()).hexdigest()
        window=window_for(root);window.show();app.processEvents();w=window.workspace
        picker=QFileDialog.getOpenFileNames
        try:
            QFileDialog.getOpenFileNames=lambda *a:([str(path)],'')
            QTest.mouseClick(w.request_button,Qt.MouseButton.LeftButton)
        finally:QFileDialog.getOpenFileNames=picker
        check(len(w.rows)==8,'real local OCR of a two-page PDF automatically registers eight shipments')
        identifiers=sorted((r['id'] for r in w.rows),key=lambda i:(window.store.request_evidence(i)['classification']['row_scope']['page'],window.store.request_evidence(i)['classification']['row_scope']['row']))
        target=identifiers[6];record=window.store.get(target);archive=window.store.request_evidence(target)
        check([i.quantity for i in record.items]==['33'],'selected shipment belongs to the distinct second-page third row')
        expected_records={i:asdict(window.store.get(i)) for i in identifiers}
        before=hashlib.sha256(window.store.path.read_bytes()).hexdigest()
        window.reveal_intake(record);app.processEvents()
        def review(dialog):
            inspect_focus(app,dialog,check);pane=dialog.evidence;focus=pane.row_focus
            index=archive['classification']['row_scope']['quantity_words'][0]
            point=pane.view.mapFromScene(pane.view.polygons[index].boundingRect().center())
            QTest.mouseDClick(pane.view.viewport(),Qt.MouseButton.LeftButton,pos=point)
            wait(app,lambda:app.clipboard().text()=='33');check(True,'double-click copies the original target quantity through the highlight')
            window.copy_text('합성 클립보드 유지');wait(app,lambda:app.clipboard().text()=='합성 클립보드 유지')
            selected=set(pane.view.selected);values=asdict(dialog.value());pane.view.zoom(2)
            QTest.mouseClick(focus.jump_button,Qt.MouseButton.LeftButton)
            check(pane.view.selected==selected and asdict(dialog.value())==values and app.clipboard().text()=='합성 클립보드 유지','return button preserves copy selection fields and clipboard')
            pane.view.setFocus();QTest.keyClick(pane.view,Qt.Key.Key_C,Qt.KeyboardModifier.ControlModifier)
            wait(app,lambda:app.clipboard().text()=='33');check(True,'Ctrl+C still copies the selected original word')
            rect=pane.view.polygons[index].boundingRect().adjusted(-3,-3,3,3)
            QTest.mousePress(pane.view.viewport(),Qt.MouseButton.LeftButton,pos=pane.view.mapFromScene(rect.topLeft()))
            QTest.mouseMove(pane.view.viewport(),pane.view.mapFromScene(rect.bottomRight()),delay=15)
            QTest.mouseRelease(pane.view.viewport(),Qt.MouseButton.LeftButton,pos=pane.view.mapFromScene(rect.bottomRight()))
            expected=selection_text([pane.view.words[j] for j in pane.view.selected])
            window.copy_text('합성 드래그 대기');wait(app,lambda:app.clipboard().text()=='합성 드래그 대기')
            pane.view.setFocus();QTest.keyClick(pane.view,Qt.Key.Key_C,Qt.KeyboardModifier.ControlModifier)
            wait(app,lambda:app.clipboard().text()==expected)
            check(index in pane.view.selected and bool(expected),'drag selection and Ctrl+C remain usable inside the highlighted row')
            pane.pages.setCurrentIndex(0);app.processEvents()
            check(focus.marker is None and '다른 페이지' in focus.label.text(),'other PDF page has no misleading row marker')
            pane.mode.setCurrentIndex(pane.mode.findData(1));QTest.mouseClick(focus.jump_button,Qt.MouseButton.LeftButton);QTest.qWait(20)
            check(pane.pages.currentIndex()==1 and pane.mode.currentData()==1 and focus.marker is not None,'return finds the right PDF page while preserving initial OCR mode')
            for width,height in ((1100,760),(720,480)):
                dialog.resize(width,height);QTest.qWait(30);QTest.mouseClick(focus.jump_button,Qt.MouseButton.LeftButton)
                check(focus.jump_button.isVisible() and pane.view.viewport().rect().contains(pane.view.mapFromScene(focus.marker.rect().center())),f'target row and return button stay reachable at {dialog.width()}x{dialog.height()}')
                dialog.grab().save(str(root/f'focus-{dialog.width()}x{dialog.height()}.png'))
            dialog.reject();check(dialog.saved is None,'canceling review does not save any shipment changes')
        drive(app,lambda:click_review(app,w),lambda:window.request_dialog,review)
        check({i:asdict(window.store.get(i)) for i in identifiers}==expected_records,'opening navigating and copying leave all eight shipment records unchanged')
        check(window.store.request_evidence(target)==archive,'complete original PDF and initial OCR archive stay unchanged')
        check(hashlib.sha256(window.store.path.read_bytes()).hexdigest()==before,'review-only interaction leaves database bytes unchanged')
        check(hashlib.sha256(path.read_bytes()).hexdigest()==original_hash,'input PDF bytes remain unchanged')
        (root/'reopen-config.json').write_text(json.dumps({'synthetic_only':True,'target':target,'records':expected_records,'archive_hash':archive['packet'].sources[0].sha256},ensure_ascii=False),encoding='utf-8')
        report['screen_ratio']=app.primaryScreen().devicePixelRatio();close(app,window);window=None
        command=([sys.executable,'--verify-row-focus-reopen',str(root)] if getattr(sys,'frozen',False) else [sys.executable,str(Path(__file__).with_name('app.py')),'--verify-row-focus-reopen',str(root)])
        child=subprocess.run(command,capture_output=True,timeout=120,creationflags=subprocess.CREATE_NO_WINDOW)
        reopened=json.loads((root/'reopen-result.json').read_text(encoding='utf-8'))
        check(child.returncode==0 and reopened['passed'],'fresh process restores row focus without OCR or business-data changes')
        report['reopen']=reopened;report['passed']=True
    except Exception as exc:report['error']=type(exc).__name__+': '+str(exc)
    finally:
        if window is not None:close(app,window)
        app.clipboard().clear();(root/'focus-verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    return 0 if report['passed'] else 1


def reopen(destination):
    root=Path(destination);config=json.loads((root/'reopen-config.json').read_text(encoding='utf-8'))
    if not config.get('synthetic_only'):return 1
    app=QApplication.instance() or QApplication([]);window=None;report={'passed':False,'checks':[]}
    def check(value,label):
        if not value:raise AssertionError(label)
        report['checks'].append(label)
    try:
        window=window_for(root);window.show();window.reveal_intake(window.store.get(config['target']));app.processEvents()
        from request_review import RequestReview
        archive=window.store.request_evidence(config['target'])
        dialog=selected_review(RequestReview(window.store,archive['packet'],window,record=window.store.get(config['target']),archive=archive))
        try:
            dialog.show();QTest.qWait(30);inspect_focus(app,dialog,check)
            check(window.worker.ocr is None,'reopening focus does not initialize the OCR engine')
        finally:dialog.reject();dialog.deleteLater();app.processEvents()
        check({r['id']:asdict(window.store.get(r['id'])) for r in window.store.list()}==config['records'],'restart preserves all eight records and their pending checklists')
        check(archive['packet'].sources[0].sha256==config['archive_hash'],'restart preserves original PDF hash')
        report['passed']=True
    except Exception as exc:report['error']=type(exc).__name__+': '+str(exc)
    finally:
        if window is not None:close(app,window)
        (root/'reopen-result.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    return 0 if report['passed'] else 1
