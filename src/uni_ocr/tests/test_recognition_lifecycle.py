"""Finished OCR must never be reopened as an empty modal wait."""
from qa_company import synthetic_company
from dataclasses import asdict
import hashlib
import pytest
from PIL import Image
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QDialog
from request_review import RecognitionDialog
from request_document import SourceInput,PageOverride
from core import Word
from shipping_store import Shipment
from test_app import qapp,pump
from test_request_review import window


def cached():
    image=Image.new('RGB',(101,37),'white')
    words=(Word('합성원문',((2,2),(95,2),(95,30),(2,30)),0,0,.99),)
    return SourceInput(image=image,name='synthetic.png',overrides={0:PageOverride(image,0,words,words)})


def execute_with_guard(dialog):
    expired=[];timer=QTimer(dialog);timer.setSingleShot(True)
    timer.timeout.connect(lambda:(expired.append(True),QDialog.done(dialog,QDialog.DialogCode.Rejected)))
    timer.start(500)
    try:result=dialog.exec()
    finally:timer.stop()
    assert not expired,'a finished request reopened and waited for another close'
    return result


def test_progress_explains_automatic_unreviewed_intake_and_document_exceptions(qapp):
    from PySide6.QtWidgets import QLabel
    dialog=RecognitionDialog((cached(),))
    try:
        text='\n'.join(label.text() for label in dialog.findChildren(QLabel))
        assert '미검토 출고로 자동 접수' in text and '행별로 접수' in text
        assert '발주서는 직접 입력' in text and '거래명세서는 증빙' in text
        assert '한 출고로 검수' not in text
        pump(qapp,lambda:not dialog.running)
    finally:dialog.deleteLater();qapp.processEvents()


@pytest.mark.parametrize('outcome',['success','error','cancel'])
def test_finished_before_exec_returns_without_reopening(qapp,tmp_path,outcome,monkeypatch):
    import core
    monkeypatch.setattr(core.LocalOCR,'__init__',lambda *a,**k:(_ for _ in ()).throw(AssertionError('cached OCR must be reused')))
    inputs=(SourceInput(path=str(tmp_path/'missing.png')),) if outcome=='error' else (cached(),)
    dialog=RecognitionDialog(inputs)
    try:
        pump(qapp,lambda:not dialog.running)
        if outcome=='cancel':dialog.cancel()
        packet=dialog.packet
        expected=QDialog.DialogCode.Accepted if outcome=='success' else QDialog.DialogCode.Rejected
        assert execute_with_guard(dialog)==expected
        assert execute_with_guard(dialog)==expected and dialog.packet==packet
        assert not dialog.isVisible() and not dialog.thread.isRunning()
    finally:dialog.deleteLater();qapp.processEvents()


@pytest.mark.parametrize('outcome',['success','error','cancel'])
def test_completion_during_window_preparation_is_not_lost(qapp,tmp_path,outcome):
    class CompletingDuringShow(RecognitionDialog):
        def showEvent(self,event):
            super().showEvent(event)
            pump(qapp,lambda:not self.running)
            if outcome=='cancel':self.cancel()
    inputs=(SourceInput(path=str(tmp_path/'missing.png')),) if outcome=='error' else (cached(),)
    dialog=CompletingDuringShow(inputs)
    try:
        assert execute_with_guard(dialog)==(QDialog.DialogCode.Accepted if outcome=='success' else QDialog.DialogCode.Rejected)
        assert not dialog.running and not dialog.isVisible()
    finally:dialog.deleteLater();qapp.processEvents()


def test_prefinished_success_still_registers_original_and_preserves_old_data(window,qapp,monkeypatch):
    original=window.store.save(synthetic_company(Shipment(customer='기존 합성 고객',memo='보존')))
    before=asdict(original);source=cached()
    class Prefinished(RecognitionDialog):
        def __init__(self,*a,**k):
            super().__init__(*a,**k);pump(qapp,lambda:not self.running)
    import request_review
    monkeypatch.setattr(request_review,'RecognitionDialog',Prefinished)
    window.import_requests((source,))
    assert len(window.store.list())==2 and asdict(window.store.get(original.id))==before
    added=next(r for r in window.store.list() if r['id']!=original.id)
    archive=window.store.request_evidence(added['id'])
    assert archive['packet'].sources[0].pages[0].words==source.overrides[0].words
    assert archive['packet'].sources[0].pages[0].original_words==source.overrides[0].original_words
    assert window.store.intake(added['id'])['state']=='unreviewed'


@pytest.mark.parametrize('outcome',['error','cancel'])
def test_prefinished_failure_does_not_register_or_change_database(window,qapp,monkeypatch,tmp_path,outcome):
    original=window.store.save(synthetic_company(Shipment(customer='기존 합성 고객')))
    before=hashlib.sha256(window.store.path.read_bytes()).hexdigest()
    class Prefinished(RecognitionDialog):
        def __init__(self,*a,**k):
            super().__init__(*a,**k);pump(qapp,lambda:not self.running)
            if outcome=='cancel':self.cancel()
    import request_review
    monkeypatch.setattr(request_review,'RecognitionDialog',Prefinished)
    source=SourceInput(path=str(tmp_path/'missing.png')) if outcome=='error' else cached()
    window.import_requests((source,))
    assert window.store.get(original.id)==original and len(window.store.list())==1
    assert hashlib.sha256(window.store.path.read_bytes()).hexdigest()==before
