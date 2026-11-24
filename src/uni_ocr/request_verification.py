"""Opt-in end-to-end QA of real local OCR, review, archive, and a fresh process reopen."""
from qa_company import synthetic_company
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time
from PIL import Image,ImageDraw,ImageFont
from PySide6.QtCore import Qt,QTimer,QDate,QPoint
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication,QDialog,QFileDialog


def wait(app,predicate,timeout=90):
    end=time.monotonic()+timeout
    while time.monotonic()<end:
        app.processEvents()
        if predicate():return
        time.sleep(.01)
    raise AssertionError('request QA timed out')


def drive(app,window,action,kind,edit):
    errors=[]
    handled=False
    timer=QTimer(window);timer.setInterval(20)
    def tick():
        nonlocal handled
        dialog=window.archive_dialog if kind=='archive' else window.request_dialog
        from request_review import RequestReview
        if dialog is None or (kind=='review' and not isinstance(dialog,RequestReview)):return
        handled=True
        timer.stop()
        try:edit(dialog)
        except Exception as exc:
            errors.append(exc)
            dialog.done(QDialog.DialogCode.Rejected)
    timer.timeout.connect(tick);timer.start()
    try:
        action()
        # Intake is now automatic; user review is a separate action after returning to the daily page.
        if kind=='review' and not handled and window.request_dialog is None and window.workspace.current is not None:
            window.review_registered_request(window.workspace.current.id)
    finally:timer.stop();timer.deleteLater()
    if errors:raise errors[0]


def make_documents(root):
    font=ImageFont.truetype('C:/Windows/Fonts/malgun.ttf',40)
    today=QDate.currentDate().toString('yyyy-MM-dd')
    lines=[['출고 요청서',f'요청일: {today}','거래처명: 가상상사','상차예정일: 2026-10-28',
            '상차시간: 09:30','상차지: 합성 상차장'],
           ['수신인: 가상담당자','하차예정일: 2026-10-29','도착요청시간: 오전 중','운송구분: 용차',
            '지정기사명: 가상기사','품목: 합성자재 수량: 12 단위: 상자','특이사항: 취급 주의 ★']]
    images=[]
    for rows in lines:
        image=Image.new('RGB',(1800,1100),'white');draw=ImageDraw.Draw(image)
        for index,text in enumerate(rows):draw.text((70,65+index*125),text,font=font,fill='black')
        images.append(image)
    pdf,png,jpg=(root/name for name in ('synthetic-request.pdf','synthetic-request.png','synthetic-request.jpg'))
    images[0].save(pdf,save_all=True,append_images=[images[1]],resolution=144)
    images[0].save(png);images[0].save(jpg,quality=95)
    return pdf,png,jpg


def window_for(root,*,store=None):
    from shipping_app import ShippingWindow
    from hotkey_settings import HotkeySettings
    from startup_verification import isolated_startup
    settings=HotkeySettings(root/'preferences.ini');settings.save('Ctrl+Alt+Shift+F10')
    window=ShippingWindow(settings,store=store,database_path=root/'shipping.sqlite3',enable_tray=False,startup_manager=isolated_startup())
    # This legacy scenario explicitly uses one synthetic company for each new row.
    window.choose_companies=lambda records:tuple('jiwoo' for _ in records)
    return window


def close(app,window):
    window.request_exit();wait(app,lambda:not window.thread.isRunning());app.processEvents()


def run(destination):
    from shipping_store import Shipment,ShippingStore
    from request_document import SourceInput
    from request_review import RecognitionDialog
    from capture_verification import fixture_image
    from core import selection_text
    root=Path(destination).resolve();root.mkdir(parents=True,exist_ok=False)
    app=QApplication.instance() or QApplication([])
    report={'passed':False,'checks':[],'synthetic_only':True}
    window=None
    def check(value,label):
        if not value:raise AssertionError(label)
        report['checks'].append(label)
    def protected():
        mime=app.clipboard().mimeData()
        return all(bytes(mime.data(f'application/x-qt-windows-mime;value="{key}"'))==b'\0\0\0\0'
                   for key in ('CanUploadToCloudClipboard','CanIncludeInClipboardHistory'))
    try:
        files=make_documents(root)
        originals={path.name:path.read_bytes() for path in files}
        window=window_for(root);window.show()
        old=window.store.save(synthetic_company(Shipment(customer='기존 합성 출고',memo='기존 보존 메모')))
        old_state=asdict(old)
        window.start(None,0,image=fixture_image((901,401)));wait(app,lambda:not window.busy)
        window.view.select([0]);window.view.zoom(1.2);window.shipping_button.click()
        before=(window.worker.document,tuple(window.view.words),set(window.view.selected),window.view.transform().m11())
        reviewed_packets=[]
        def review(dialog):
            packet=dialog.packet;reviewed_packets.append(packet)
            app.processEvents()
            check(dialog.width()<=dialog.screen().availableGeometry().width() and dialog.height()<=dialog.screen().availableGeometry().height(),
                  'review dialog fits available screen at current DPI')
            customer=dialog.inputs['customer']
            check(customer.isVisible() and customer.mapTo(dialog,QPoint(0,0)).x()>dialog.width()//3,
                  'editable review fields visibly occupy the right panel')
            check(len(packet.sources)==3 and [len(s.pages) for s in packet.sources]==[2,1,1],
                  'whole PDF plus PNG/JPG become one four-page request packet')
            check(all(len(page.words)>5 for source in packet.sources for page in source.pages),'real existing OCR produces local words for every page')
            check(all(source.data==originals[source.name] for source in packet.sources),'immutable original file bytes match all selected files')
            check(bool(dialog.classification.candidates),'rule-based draft candidates have field evidence')
            view=dialog.evidence.view
            point=view.mapFromScene(view.polygons[0].boundingRect().center())
            QTest.mouseDClick(view.viewport(),Qt.MouseButton.LeftButton,pos=point)
            wait(app,lambda:app.clipboard().text()==view.words[0].text)
            check(protected(),'review image double-click copies original OCR with privacy formats')
            view.select([0])
            dialog.target.setCurrentIndex(dialog.target.findData('recipient'))
            dialog.assign_button.click()
            check(dialog.assignments and dialog.inputs['recipient'].text()==view.words[0].text,'selected source words can fill a field with provenance')
            dialog.inputs['customer'].setText('검수 가상회사')
            dialog.inputs['recipient'].setText('검수 수신인')
            dialog.request_date.known.setChecked(True);dialog.request_date.day.setDate(QDate.currentDate())
            dialog.memo.setPlainText('등록 전에 직접 검수한 합성 메모')
            dialog.evidence.tabs.setCurrentIndex(1);dialog.evidence.text.selectAll()
            QTest.keyClick(dialog.evidence.text,Qt.Key.Key_C,Qt.KeyboardModifier.ControlModifier)
            raw=selection_text(packet.sources[0].pages[0].words)
            wait(app,lambda:app.clipboard().text()==raw)
            check(protected(),'review raw-text Ctrl+C uses original text and privacy formats')
            dialog.evidence.tabs.setCurrentIndex(0)
            dialog.grab().save(str(root/'review.png'))
            dialog.save_button.click()
            if dialog.saved is None:raise AssertionError('review registration failed: '+dialog.error.text())
        drive(app,window,lambda:window.import_requests(tuple(SourceInput(path=str(p)) for p in files)),'review',review)
        check(len(window.store.list())==2,'automatic intake and later review retain one shipment for all files and pages')
        saved=next(row for row in window.store.list() if row['customer']=='검수 가상회사')
        identifier=saved['id'];archive=window.store.request_evidence(identifier)
        check(archive['packet']==reviewed_packets[0],'archive preserves page images and both word sets exactly')
        current=window.store.get(identifier)
        check(current.customer=='검수 가상회사' and current.memo=='등록 전에 직접 검수한 합성 메모' and
              archive['reviewed']['customer']==archive['classification']['proposed']['customer'],
              'later user edits are separate from initial OCR intake snapshot')
        check(bool(json.loads(window.store.intake(identifier)['assignments_json'])[0]['word_indices']),
              'later review assignment retains source word indices')
        check(asdict(window.store.get(old.id))==old_state,'existing shipping record is unchanged')
        check((window.worker.document,tuple(window.view.words),set(window.view.selected),window.view.transform().m11())==before,
              'request import does not replace existing UniOCR document or copy selection')
        check(all(path.read_bytes()==originals[path.name] for path in files),'recognition leaves original files untouched')
        for path in files:path.write_bytes(b'changed synthetic source after registration')
        def view_archive(viewer):
            viewer.evidence.pages.setCurrentIndex(1)
            app.processEvents()
            page=archive['packet'].sources[0].pages[1]
            check(tuple(viewer.evidence.view.words)==page.words,'stored PDF second page opens after source files change')
            viewer.evidence.mode.setCurrentIndex(viewer.evidence.mode.findData(1))
            check(tuple(viewer.evidence.view.words)==page.original_words,'first OCR remains separately viewable')
            viewer.evidence.view.select([0]);viewer.evidence.copy_selection()
            wait(app,lambda:app.clipboard().text()==page.original_words[0].text)
            check(protected(),'archive original copy retains privacy formats')
            previous=QFileDialog.getSaveFileName
            try:
                QFileDialog.getSaveFileName=staticmethod(lambda *a,**k:(str(root/'exported-original.pdf'),''))
                viewer.export()
            finally:QFileDialog.getSaveFileName=previous
            check((root/'exported-original.pdf').read_bytes()==originals[files[0].name],'export yields exact original bytes with no external opener')
            viewer.grab().save(str(root/'archive.png'));viewer.accept()
        drive(app,window,lambda:window.open_request_archive(identifier),'archive',view_archive)
        record=window.store.get(identifier);record.customer='등록 후 수정';window.store.save(synthetic_company(record))
        check(window.store.request_evidence(identifier)==archive,'later shipping edit never changes registered evidence or review snapshot')
        # Re-use the existing current OCR; the source is an owned PNG, not a temporary file.
        def current_review(dialog):
            check(len(dialog.packet.sources)==1 and dialog.packet.sources[0].media_type=='image/png','current memory OCR can register without an intermediate file')
            check(dialog.packet.sources[0].pages[0].words==before[1],'current OCR results are reused without overwriting text')
            dialog.inputs['customer'].setText('현재 OCR 검수 출고')
            dialog.request_date.known.setChecked(True);dialog.request_date.day.setDate(QDate.currentDate())
            dialog.save()
            if dialog.saved is None:raise AssertionError(dialog.error.text())
        drive(app,window,window.register_current_request,'review',current_review)
        check(len(window.store.list())==3,'current OCR creates a second separately reviewed shipment')
        count=len(window.store.list())
        timer=QTimer(window);timer.setInterval(5)
        def cancel():
            if isinstance(window.request_dialog,RecognitionDialog):window.request_dialog.cancel()
        timer.timeout.connect(cancel);timer.start()
        try:window.import_requests((SourceInput(image=fixture_image((901,401)),name='cancel.png'),))
        finally:timer.stop();timer.deleteLater()
        check(len(window.store.list())==count,'recognition cancellation creates no partial shipment')
        backup=window.store.backup(root/'backup.sqlite3')
        restored=ShippingStore(root/'restored.sqlite3')
        try:
            restored.restore(backup)
            check(restored.request_evidence(identifier)==archive,'standard backup restore includes originals OCR and review values')
        finally:restored.close()
        expected={row['id']:{'customer':row['customer'],'has_request':window.store.has_request(row['id'])} for row in window.store.list()}
        (root/'reopen-config.json').write_text(json.dumps({'synthetic_only':True,'expected':expected,'old_record':old_state},ensure_ascii=False),encoding='utf-8')
        close(app,window);window=None
        command=([sys.executable,'--verify-request-reopen',str(root)] if getattr(sys,'frozen',False) else
                 [sys.executable,str(Path(__file__).with_name('app.py')),'--verify-request-reopen',str(root)])
        result=subprocess.run(command,capture_output=True,timeout=120,creationflags=subprocess.CREATE_NO_WINDOW)
        reopened=json.loads((root/'reopen-result.json').read_text(encoding='utf-8'))
        check(result.returncode==0 and reopened['passed'],'fresh process reopens all saved shipping and request evidence')
        report['screen_ratio']=app.primaryScreen().devicePixelRatio()
        report['reopen']=reopened
        report['passed']=True
    except Exception as exc:report['error']=type(exc).__name__+': '+str(exc)
    finally:
        if window is not None:close(app,window)
        app.clipboard().clear()
        (root/'request-verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    return 0 if report['passed'] else 1


def reopen(destination):
    root=Path(destination).resolve()
    config=json.loads((root/'reopen-config.json').read_text(encoding='utf-8'))
    if config.get('synthetic_only') is not True:return 1
    app=QApplication.instance() or QApplication([])
    report={'passed':False,'checks':[]}
    window=None
    def check(value,label):
        if not value:raise AssertionError(label)
        report['checks'].append(label)
    try:
        window=window_for(root);window.show()
        check(len(window.store.list())==len(config['expected']),'new process sees expected record count')
        for identifier,expected in config['expected'].items():
            check(window.store.get(identifier).customer==expected['customer'],'new process preserves reviewed or later edited fields')
            check(window.store.has_request(identifier)==expected['has_request'],'archive linkage survives process restart')
            if expected['has_request']:
                archive=window.store.request_evidence(identifier)
                def opened(viewer):
                    check(bool(viewer.evidence.view.words),'saved OCR available without new recognition')
                    viewer.evidence.view.select([0]);viewer.evidence.copy_selection()
                    wait(app,lambda:app.clipboard().text()==viewer.evidence.view.words[0].text)
                    check(True,'saved original text copies in fresh process');viewer.accept()
                drive(app,window,lambda:window.open_request_archive(identifier),'archive',opened)
        check(asdict(window.store.get(config['old_record']['id']))==config['old_record'],'old manual record survives registration and restart')
        check(window.worker.ocr is None,'archive reopen does not initialize or rerun OCR')
        report['passed']=True
    except Exception as exc:report['error']=type(exc).__name__+': '+str(exc)
    finally:
        if window is not None:close(app,window)
        app.clipboard().clear()
        (root/'reopen-result.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    return 0 if report['passed'] else 1
