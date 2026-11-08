"""Opt-in GUI QA with synthetic source words, isolated DB, and fresh-process reopen."""
from qa_company import synthetic_company,selected_review
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from uuid import uuid4
from PIL import Image,ImageDraw,ImageFont
from PySide6.QtCore import Qt,QTimer,QPointF
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication,QDialog,QMessageBox
from dictionary_ui import DictionaryEditor,DictionaryManager
from request_review import RequestReview,ArchiveViewer
from request_classification import classify
from request_document import RequestPacket,SourceEvidence,PageEvidence,png_bytes
from shipping_store import Shipment,ShippingStore
from core import Word,selection_text
from request_verification import window_for,wait,close


def fixture():
    image=Image.new('RGB',(1400,650),'white');draw=ImageDraw.Draw(image)
    font=ImageFont.truetype('C:/Windows/Fonts/malgun.ttf',36)
    words=[]
    for line,text in enumerate(('고객사: 가상A(주)','특이사항: LOCAL123 O1OI')):
        x,y=60,60+line*130
        for order,token in enumerate(text.split()):
            width=draw.textlength(token,font=font)
            draw.text((x,y),token,font=font,fill='black')
            words.append(Word(token,((x,y),(x+width,y),(x+width,y+48),(x,y+48)),line,order,.97))
            x+=width+20
    data=png_bytes(image)
    page=PageEvidence(0,image.width,image.height,0,data,tuple(words),tuple(words))
    source=SourceEvidence(uuid4().hex,'합성 요청서.png','image/png',data,hashlib.sha256(data).hexdigest(),(page,))
    return RequestPacket((source,),{'engine':'synthetic known-word fixture','offline':True})


def drive(app,action,get_dialog,edit):
    errors=[];handled=[];timer=QTimer();timer.setInterval(20)
    def tick():
        dialog=get_dialog()
        if dialog is None:return
        timer.stop()
        handled.append(True)
        try:edit(dialog)
        except Exception as exc:errors.append(exc);dialog.done(QDialog.DialogCode.Rejected)
    timer.timeout.connect(tick);timer.start()
    try:action()
    finally:timer.stop()
    if errors:raise errors[0]
    assert handled,'native action did not open the expected dialog'


def choose(manager,identifier):
    item=next(manager.table.topLevelItem(i) for i in range(manager.table.topLevelItemCount())
              if manager.table.topLevelItem(i).data(0,Qt.ItemDataRole.UserRole).id==identifier)
    manager.table.setCurrentItem(item)


def run(destination):
    root=Path(destination).resolve();root.mkdir(parents=True,exist_ok=False)
    app=QApplication.instance() or QApplication([])
    report={'passed':False,'synthetic_only':True,'checks':[]}
    window=None;dialogs=[]
    def check(value,label):
        if not value:raise AssertionError(label)
        report['checks'].append(label)
    try:
        window=window_for(root);window.show();app.processEvents()
        old=window.store.save(synthetic_company(Shipment(customer='기존 합성 출고',memo='보존')))
        before=asdict(old)
        packet=fixture();review=selected_review(RequestReview(window.store,packet,window));dialogs.append(review)
        review.show();app.processEvents()
        check(review.inputs['customer'].text()=='','unapproved repeated label is not silently learned')
        review.inputs['customer'].setText('주식회사 가상A');review.memo.setPlainText('현재 입력 보존')
        review.evidence.view.select([0])
        def label_editor(editor):
            check(editor.expression.text()=='고객사:','label approval is seeded from selected original words')
            check(not window.store.dictionary_entries(),'opening approval editor does not save')
            editor.expression.setText('고객사');editor.approve_button.click()
            check(editor.saved is not None,'explicit label approval persists rule')
        drive(app,review.dictionary_label_button.click,lambda:review.dictionary_dialog,label_editor)
        review.evidence.view.select([1])
        def customer_editor(editor):
            check(editor.values()==('customer','가상A(주)','주식회사 가상A'),'customer approval compares original expression with reviewed name')
            editor.approve_button.click();check(editor.saved is not None,'explicit customer approval persists rule')
        drive(app,review.dictionary_customer_button.click,lambda:review.dictionary_dialog,customer_editor)
        check(review.inputs['customer'].text()=='주식회사 가상A' and review.memo.toPlainText()=='현재 입력 보존' and
              not review.classification.dictionary,'dictionary approval leaves current edits and draft unchanged')
        def manager_open(manager):
            check(manager.table.topLevelItemCount()==2,'review opens GUI maintenance for both approved rules')
            manager.grab().save(str(root/'dictionary.png'));manager.accept()
        drive(app,review.dictionary_manage_button.click,lambda:review.dictionary_dialog,manager_open)
        review.done(QDialog.DialogCode.Rejected);dialogs.remove(review);review.deleteLater()
        next_review=selected_review(RequestReview(window.store,packet,window));dialogs.append(next_review)
        next_review.show();app.processEvents()
        check(next_review.inputs['customer'].text()=='주식회사 가상A' and len(next_review.classification.dictionary)==2,
              'next request uses approved label and exact customer expression')
        check(next_review.evidence.view.words==list(packet.sources[0].pages[0].words),'dictionary never changes OCR words')
        view=next_review.evidence.view;view.fit_page();app.processEvents()
        word=view.words[1]
        point=view.mapFromScene(QPointF(sum(p[0] for p in word.polygon)/4,sum(p[1] for p in word.polygon)/4))
        QTest.mouseDClick(view.viewport(),Qt.MouseButton.LeftButton,Qt.KeyboardModifier.NoModifier,point)
        wait(app,lambda:app.clipboard().text()==word.text)
        check(True,'double click after dictionary classification copies original customer expression')
        next_review.evidence.tabs.setCurrentIndex(1);next_review.evidence.text.selectAll()
        QTest.keyClick(next_review.evidence.text,Qt.Key.Key_C,Qt.KeyboardModifier.ControlModifier)
        wait(app,lambda:app.clipboard().text()==selection_text(packet.sources[0].pages[0].words))
        mime=app.clipboard().mimeData()
        check(all(bytes(mime.data(f'application/x-qt-windows-mime;value="{key}"'))==b'\0\0\0\0'
                  for key in ('CanUploadToCloudClipboard','CanIncludeInClipboardHistory')),'original Ctrl+C retains clipboard privacy flags')
        next_review.evidence.tabs.setCurrentIndex(0)
        next_review.grab().save(str(root/'review.png'))
        next_review.save();check(next_review.saved is not None,'dictionary draft remains reviewable and explicitly registers')
        identifier=next_review.saved.id;archive=window.store.request_evidence(identifier)
        check(archive['packet']==packet and archive['reviewed']['customer']=='주식회사 가상A' and
              len(archive['classification']['dictionary'])==2,'registered original and rule snapshots are independent from reviewed fields')
        dialogs.remove(next_review);next_review.deleteLater()
        backup=window.store.backup(root/'with-dictionary.sqlite3')
        alias=next(e for e in window.store.dictionary_entries() if e.kind=='customer')
        def maintain(manager):
            choose(manager,alias.id)
            def edit(editor):
                editor.customer.setText('변경된 표준명');editor.approve_button.click()
                check(editor.saved is not None,'GUI approved edit updates dictionary')
            drive(app,manager.edit_button.click,lambda:manager.editor,edit)
            check(classify(packet,window.store.dictionary_entries()).record.customer=='변경된 표준명','edited expression is used by future requests')
            choose(manager,alias.id)
            original=QMessageBox.question
            try:
                QMessageBox.question=staticmethod(lambda *a:QMessageBox.StandardButton.No)
                manager.delete_button.click()
                check(len(window.store.dictionary_entries())==2,'declined delete preserves dictionary')
                QMessageBox.question=staticmethod(lambda *a:QMessageBox.StandardButton.Yes)
                manager.delete_button.click()
            finally:QMessageBox.question=original
            check(len(window.store.dictionary_entries())==1,'confirmed GUI delete removes only the selected dictionary entry')
            check(classify(packet,window.store.dictionary_entries()).record.customer=='가상A(주)','deleted customer alias no longer affects future requests')
            manager.accept()
        from menu_verification import choose_action
        drive(app,lambda:choose_action(app,window.workspace.tools_button,window.workspace.dictionary_action),lambda:window.dictionary_dialog,maintain)
        check(window.store.request_evidence(identifier)==archive and window.store.get(identifier).customer=='주식회사 가상A',
              'edit and delete leave original OCR archive review and rule history unchanged')
        viewer=ArchiveViewer(archive,window);dialogs.append(viewer);viewer.show();app.processEvents()
        check('고객사' in viewer.dictionary_text.toPlainText() and '주식회사 가상A' in viewer.dictionary_text.toPlainText(),
              'archive displays registration-time dictionary after live entry deletion')
        viewer.accept();dialogs.remove(viewer);viewer.deleteLater()
        window.store.restore(backup)
        check(len(window.store.dictionary_entries())==2 and window.store.request_evidence(identifier)==archive,
              'normal backup restore includes dictionary original files OCR and rule snapshots')
        check(asdict(window.store.get(old.id))==before,'existing manual shipment and checklist remain unchanged')
        check(classify(packet,window.store.dictionary_entries()).record.customer=='주식회사 가상A','restored dictionary applies to future requests')
        (root/'reopen-config.json').write_text(json.dumps({'synthetic_only':True,'shipment':identifier,'old':before,
            'entries':[asdict(e) for e in window.store.dictionary_entries()],'archive_classification':archive['classification']},ensure_ascii=False),encoding='utf-8')
        close(app,window);window=None
        command=([sys.executable,'--verify-dictionary-reopen',str(root)] if getattr(sys,'frozen',False) else
                 [sys.executable,str(Path(__file__).with_name('app.py')),'--verify-dictionary-reopen',str(root)])
        child=subprocess.run(command,capture_output=True,timeout=120,creationflags=subprocess.CREATE_NO_WINDOW)
        reopened=json.loads((root/'reopen-result.json').read_text(encoding='utf-8'))
        check(child.returncode==0 and reopened['passed'],'fresh process reopens approved dictionary and request evidence')
        report['reopen']=reopened;report['screen_ratio']=app.primaryScreen().devicePixelRatio();report['passed']=True
    except Exception as exc:report['error']=type(exc).__name__+': '+str(exc)
    finally:
        for dialog in dialogs:dialog.done(QDialog.DialogCode.Rejected);dialog.deleteLater()
        if window is not None:close(app,window)
        app.clipboard().clear()
        (root/'dictionary-verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    return 0 if report['passed'] else 1


def reopen(destination):
    root=Path(destination).resolve();config=json.loads((root/'reopen-config.json').read_text(encoding='utf-8'))
    if config.get('synthetic_only') is not True:return 1
    app=QApplication.instance() or QApplication([])
    report={'passed':False,'checks':[]};window=None
    def check(value,label):
        if not value:raise AssertionError(label)
        report['checks'].append(label)
    try:
        window=window_for(root);window.show();app.processEvents()
        check([asdict(e) for e in window.store.dictionary_entries()]==config['entries'],'new process preserves approved expressions and revisions')
        review=selected_review(RequestReview(window.store,fixture(),window))
        check(review.inputs['customer'].text()=='주식회사 가상A','new process classifies with stored local dictionary')
        review.deleteLater()
        archive=window.store.request_evidence(config['shipment'])
        check(archive['classification']==config['archive_classification'],'new process preserves registration-time rule snapshot')
        check(archive['packet'].sources[0].pages[0].words[1].text=='가상A(주)','new process retains original customer OCR')
        viewer=ArchiveViewer(archive,window)
        check('주식회사 가상A' in viewer.dictionary_text.toPlainText(),'new process displays saved dictionary evidence')
        viewer.deleteLater()
        check(asdict(window.store.get(config['old']['id']))==config['old'],'new process retains prior manual record and checklist')
        check(window.worker.ocr is None,'dictionary and archive reopen without rerunning OCR')
        report['passed']=True
    except Exception as exc:report['error']=type(exc).__name__+': '+str(exc)
    finally:
        if window is not None:close(app,window)
        (root/'reopen-result.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    return 0 if report['passed'] else 1
