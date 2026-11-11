from copy import deepcopy
from dataclasses import asdict
import pytest
from PySide6.QtCore import Qt,QTimer,QObject,Signal,QDate
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QDialog,QMessageBox
from test_app import qapp,pump
from test_daily_intake import window,accept_packet
from test_jl_dispatch import record,draft,task
from jl_ui import RequestDialog,ConfirmationDialog,CompanySelection,CopyReceipt
from jl_dispatch import text,Confirmation
from shipping_store import Shipment,ShippingError
import jl_storage as storage


def ready(window):
    r=record(window.store);d=draft(r)
    storage.save_draft(window.store,r,d,0)
    dialog=RequestDialog(window.store,r,window.workspace,rules=window.workspace.current_policy.rules,on_saved=lambda _:window.workspace.refresh())
    dialog.show();return r,dialog


def test_individual_company_selection_has_no_default_and_cancel_does_not_register(qapp,window):
    records=[Shipment(customer='가상 A'),Shipment(customer='가상 B')]
    dialog=CompanySelection(records,window);dialog.show();dialog.save()
    assert dialog.selected is None and '1, 2' in dialog.error.text()
    dialog.choices[0].setCurrentIndex(dialog.choices[0].findData('jiwoo'))
    dialog.choices[1].setCurrentIndex(dialog.choices[1].findData('hyundai'));dialog.save()
    assert dialog.selected==('jiwoo','hyundai') and not window.store.list()
    assert all(r.shipping_company=='' for r in records)
    dialog.deleteLater()


def test_successful_native_clipboard_receipt_completes_once_and_preserves_original(qapp,window):
    r,dialog=ready(window);before=asdict(r);body=dialog.body.toPlainText()
    try:
        dialog.copy();pump(qapp,lambda:not dialog.pending)
        assert qapp.clipboard().text()==body and task(window.store.get(r.id)).state=='done'
        assert '복사되었습니다' in dialog.error.text()
        from test_capture_clipboard import assert_protected
        assert_protected(qapp.clipboard().mimeData())
        events=storage.history(window.store,r.id);history=window.store.history(r.id)
        dialog.copy();pump(qapp,lambda:not dialog.pending)
        assert events==storage.history(window.store,r.id) and history==window.store.history(r.id)
        assert window.store.get(r.id).special==before['special'] and window.store.get(r.id).status=='active'
    finally:dialog.done(0);dialog.deleteLater()


def test_failed_clipboard_keeps_task_and_draft_unchanged(qapp,window):
    r,dialog=ready(window);before=storage.history(window.store,r.id);initial=window.store.get(r.id)
    class Failed:
        def __init__(self,owner,body,callback,parent):self.callback=callback
        def start(self):self.callback(False)
    dialog.copy_factory=Failed
    dialog.copy()
    assert task(window.store.get(r.id)).state=='pending' and window.store.get(r.id)==initial
    assert storage.history(window.store,r.id)==before and '실패' in dialog.error.text()
    dialog.done(0);dialog.deleteLater()


def test_validation_failure_lists_missing_fields_without_writing_clipboard(qapp,window,monkeypatch):
    r,dialog=ready(window);qapp.clipboard().setText('보존할 합성 내용')
    dialog.inputs['vehicle'].clear();dialog.inputs['destination_phone'].clear();dialog.inputs['reference_fare'].clear()
    messages=[];monkeypatch.setattr(QMessageBox,'information',lambda _,title,message:messages.append(message))
    dialog.copy()
    assert all(value in messages[0] for value in ('차량','하차지 연락처','기존 운임비'))
    assert qapp.clipboard().text()=='보존할 합성 내용' and task(window.store.get(r.id)).state=='pending'
    dialog.done(0);dialog.deleteLater()


def test_copy_failure_to_commit_has_no_false_complete(qapp,window):
    r,dialog=ready(window)
    window.store.connection.execute("CREATE TRIGGER reject_copy BEFORE INSERT ON jl_events WHEN NEW.action='제이엘 요청문 복사' BEGIN SELECT RAISE(ABORT,'test'); END")
    dialog.copy();pump(qapp,lambda:not dialog.pending)
    assert task(window.store.get(r.id)).state=='pending' and '저장에 실패' in dialog.error.text()
    assert qapp.clipboard().text()==dialog.body.toPlainText()
    dialog.done(0);dialog.deleteLater()


def test_unsaved_close_can_be_cancelled_without_losing_input(qapp,window,monkeypatch):
    r,dialog=ready(window);dialog.inputs['vehicle'].setText('미저장 차량')
    monkeypatch.setattr(QMessageBox,'question',lambda *a:QMessageBox.StandardButton.Cancel)
    dialog.reject();assert dialog.isVisible() and dialog.inputs['vehicle'].text()=='미저장 차량'
    assert storage.read(window.store,r.id)[0].vehicle!='미저장 차량'
    monkeypatch.setattr(QMessageBox,'question',lambda *a:QMessageBox.StandardButton.Discard)
    dialog.reject();assert not dialog.isVisible();dialog.deleteLater()


def test_confirmed_assignment_search_and_detail_are_separate_from_dispatch_receipt(qapp,window):
    r,dialog=ready(window);dialog.copy();pump(qapp,lambda:not dialog.pending);dialog.done(0);dialog.deleteLater()
    r=window.store.get(r.id);editor=ConfirmationDialog(window.store,r,window.workspace)
    for key,value in {'driver':'가상 확정기사','vehicle':'가상 배정차량','phone':'010-2222-3333','confirmed_fare':'123000'}.items():editor.inputs[key].setText(value)
    editor.save();assert editor.saved and task(window.store.get(r.id)).state=='done'
    assert window.store.list(query='가상 확정기사')[0]['id']==r.id
    window.workspace.focus_registered(r)
    assert '배차 완료' in window.workspace.detail.jl_state.text() and '배차 접수' in window.workspace.detail.jl_state.text()
    assert storage.read(window.store,r.id)[0].reference_fare=='150,000원' and window.store.get(r.id).status=='active'
    editor.deleteLater()


def test_completed_dispatch_focus_uses_same_calendar_policy_as_list(qapp,window):
    r,dialog=ready(window);dialog.copy();pump(qapp,lambda:not dialog.pending);dialog.done(0);dialog.deleteLater()
    w=window.workspace
    w.day.setDate(QDate(2026,11,9))
    assert any(row['id']==r.id for row in window.store.list(on_date='2026-11-09'))
    w.focus_registered(window.store.get(r.id))
    assert w.day.date()==QDate(2026,11,10) and w.current.id==r.id


def test_ocr_cancel_company_step_has_no_partial_registration(window,monkeypatch):
    from test_request_document import packet
    source=packet(['출고요청','거래처: 가상','수량: 2'])
    accept_packet(monkeypatch,source);window.choose_companies=lambda records:None
    window.import_requests(())
    assert not window.store.list() and '취소' in window.workspace.notice.text()


def test_real_ocr_registration_preserves_original_company_proposal(window,monkeypatch):
    from test_request_document import packet
    source=packet(['출고요청','거래처: 가상','품목: 종이컵 수량: 2 단위: 박스'])
    accept_packet(monkeypatch,source);window.choose_companies=lambda records:tuple('hyundai' for _ in records)
    window.import_requests(())
    r=window.workspace.current
    assert r.shipping_company=='hyundai'
    archive=window.store.request_evidence(r.id)
    assert archive['packet']==source and archive['classification']['proposed']['shipping_company']==''


def test_receipt_ignores_old_generation_and_times_out_without_completion(qapp):
    class Owner(QObject):
        copy_status=Signal(str)
        copy_generation=0
        def copy_text(self,text):self.copy_generation+=2;self.copy_status.emit('✓ 복사했습니다')
    owner=Owner();result=[];receipt=CopyReceipt(owner,'가상',result.append,owner);receipt.start()
    assert result==[False]
    from PySide6.QtCore import QCoreApplication,QEvent
    from shiboken6 import isValid
    QCoreApplication.sendPostedEvents(None,QEvent.Type.DeferredDelete)
    assert isValid(receipt) and receipt.parent() is owner and not receipt.timer.isActive()
    receipt.configure('다음 요청문',result.append);receipt.start()
    assert result==[False,False]  # One parent-owned receiver is reused; no queued self-destruction.


def test_split_ocr_rows_keep_individual_companies_and_original_proposals(window,monkeypatch):
    from test_request_split import dispatch_form
    source=dispatch_form();accept_packet(monkeypatch,source)
    choices=('jiwoo','hyundai','jiwoo','hyundai')
    window.choose_companies=lambda records:choices
    window.import_requests(())
    saved=sorted(window.store.list(),key=lambda r:r['registration_order'])
    assert tuple(r['shipping_company'] for r in saved)==choices and len(saved)==4
    for row in saved:
        archive=window.store.request_evidence(row['id'])
        assert archive['classification']['proposed']['shipping_company']==''
        assert archive['packet'].sources[0].data==source.sources[0].data
