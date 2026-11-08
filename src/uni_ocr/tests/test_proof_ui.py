from copy import deepcopy
import pytest
from PySide6.QtCore import QTimer,Qt
from PySide6.QtWidgets import QFileDialog,QMessageBox
from PySide6.QtTest import QTest
from test_app import qapp,pump
from test_daily_intake import window
from test_proof_storage import record,file,task
from proof_ui import ProofDialog,ProofViewer
import proof_storage as proof


def test_checklist_click_opens_evidence_form_and_attach_then_complete_saves(window,qapp,tmp_path,monkeypatch):
    r=record(window.store);w=window.workspace;r.request_date=w.day.date().toString('yyyy-MM-dd');r=window.store.save(r)
    w.focus_registered(r);w.show();qapp.processEvents()
    path=tmp_path/'receipt.png';path.write_bytes(file().data)
    monkeypatch.setattr(QFileDialog,'getOpenFileNames',lambda *a:([str(path)],''))
    errors=[];observed=[];timer=QTimer();timer.setInterval(10)
    def drive():
        d=w.proof_dialog
        if d is None:return
        timer.stop()
        try:
            observed.append(d.category);d.complete()
            assert not d.result() and '첨부' in d.error.text()
            d.add_button.click();assert proof.context(window.store,r)['receipt']==1
            assert task(window.store.get(r.id),'영수증 처리').state=='pending'
            d.complete_button.click()
        except Exception as exc:errors.append(exc);d.done(0)
    timer.timeout.connect(drive);timer.start()
    try:w.detail.task_toggles[task(r,'영수증 처리').id].click()
    finally:timer.stop()
    assert not errors and observed==['receipt']
    saved=window.store.get(r.id);assert task(saved,'영수증 처리').state=='done' and task(saved,'영수증 처리').completed_at
    assert w.detail.proof_buttons[task(r,'영수증 처리').id].text()=='증빙 1'


def test_pallet_form_requires_explicit_choice_and_matching_slip(window,qapp,tmp_path,monkeypatch):
    r=record(window.store);d=ProofDialog(window.store,r,'slip',window.workspace,task_id=task(r,'전표 마감').id);d.show()
    try:
        assert d.pallet.currentData()=='unknown';d.complete();assert '직접 선택' in d.error.text()
        d.pallet.setCurrentIndex(d.pallet.findData('yes'));d.complete();assert '먼저 저장' in d.error.text()
        d.save_pallet();d.complete();assert '전표를' in d.error.text()
        path=tmp_path/'slip.png';path.write_bytes(file('yellow').data)
        monkeypatch.setattr(QFileDialog,'getOpenFileNames',lambda *a:([str(path)],''))
        d.add_files();d.complete()
        assert task(window.store.get(r.id),'전표 마감').state=='done' and proof.context(window.store,r)['slip']==1
        assert task(window.store.get(r.id),'영수증 처리').state=='pending'
    finally:d.done(0);d.deleteLater()


def test_unsaved_pallet_choice_close_can_be_cancelled(window,qapp,monkeypatch):
    r=record(window.store);d=ProofDialog(window.store,r,'slip',window.workspace);d.show()
    try:
        d.pallet.setCurrentIndex(d.pallet.findData('no'))
        monkeypatch.setattr(QMessageBox,'question',lambda *a:QMessageBox.StandardButton.Cancel)
        d.reject();assert d.isVisible() and d.pallet.currentData()=='no' and proof.context(window.store,r)['pallet']=='unknown'
        monkeypatch.setattr(QMessageBox,'question',lambda *a:QMessageBox.StandardButton.Discard)
        d.reject();assert not d.isVisible() and proof.context(window.store,r)['pallet']=='unknown'
    finally:d.done(0);d.deleteLater()


def test_view_original_and_export_without_mutating_ocr_or_initializing_engine(window,qapp,tmp_path,monkeypatch):
    r=record(window.store);original=file();proof.add(window.store,r,'statement',[original]);before=deepcopy(window.view.words)
    target=tmp_path/'export.png';monkeypatch.setattr(QFileDialog,'getSaveFileName',lambda *a:(str(target),''))
    d=ProofDialog(window.store,r,'receipt',window.workspace);d.show()
    try:
        d.export_file();assert target.read_bytes()==original.data
        v=ProofViewer(original,d);v.show();qapp.processEvents()
        try:
            assert v.page.maximum()==1 and v.view.scene().items()
            v.view.zoom(1.25);v.render();assert not v.error.text()
        finally:v.reject();v.deleteLater()
        assert window.view.words==before and window.worker.ocr is None
    finally:d.reject();d.deleteLater()


def test_invalid_or_duplicate_add_leaves_existing_list_and_task_intact(window,qapp,tmp_path,monkeypatch):
    r=record(window.store);d=ProofDialog(window.store,r,'receipt',window.workspace);d.show()
    path=tmp_path/'bad.png';path.write_bytes(b'not an image')
    monkeypatch.setattr(QFileDialog,'getOpenFileNames',lambda *a:([str(path)],''))
    try:
        d.add_files();assert not proof.listing(window.store,r.id) and d.error.text()
        path.write_bytes(file().data);d.add_files();assert len(d.rows)==1
        d.add_files();assert len(proof.listing(window.store,r.id))==1 and '이미' in d.error.text()
        assert task(window.store.get(r.id),'영수증 처리').state=='pending'
    finally:d.reject();d.deleteLater()


def test_editor_completion_cannot_bypass_missing_proofs(window,qapp):
    from shipping_ui import ShipmentEditor
    r=record(window.store);d=ShipmentEditor(window.store,r,window.workspace)
    try:
        row=next(i for i in range(d.tasks.rowCount()) if d.tasks.item(i,0).text()=='영수증 처리')
        d.tasks.cellWidget(row,1).setCurrentIndex(d.tasks.cellWidget(row,1).findData('done'));d.save()
        assert d.saved is None and '첨부' in d.error.text()
        assert task(window.store.get(r.id),'영수증 처리').state=='pending'
    finally:d.done(0);d.deleteLater()


def test_saved_request_is_only_a_proof_after_explicit_selection(window,qapp):
    from PySide6.QtWidgets import QListWidget,QDialogButtonBox
    from test_request_document import packet
    from request_classification import classify
    from request_storage import RegistrationEvidence
    source=packet(['출고요청','거래처: 합성 원본 연결']);draft=classify(source);draft.record.shipping_company='jiwoo'
    r=window.store.register_request(draft.record,RegistrationEvidence(source,draft.evidence()))
    archive=window.store.request_evidence(r.id);d=ProofDialog(window.store,r,'receipt',window.workspace);d.show()
    assert d.source_button.isEnabled() and not proof.listing(window.store,r.id)
    timer=QTimer();timer.setInterval(10);errors=[]
    def choose():
        picker=qapp.activeModalWidget()
        if picker is None or picker is d:return
        timer.stop()
        try:
            listing=picker.findChild(QListWidget);listing.item(0).setSelected(True)
            picker.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Ok).click()
        except Exception as exc:errors.append(exc);picker.reject()
    timer.timeout.connect(choose);timer.start()
    try:
        d.source_button.click()
        assert not errors and len(proof.listing(window.store,r.id))==1
        assert proof.load(window.store,r.id,proof.listing(window.store,r.id)[0]['id']).data==source.sources[0].data
        assert window.store.request_evidence(r.id)==archive and task(window.store.get(r.id),'영수증 처리').state=='pending'
    finally:timer.stop();d.reject();d.deleteLater()


def test_closing_proof_dialog_cancels_unsaved_stored_source_selection(window,qapp):
    from test_request_document import packet
    from request_classification import classify
    from request_storage import RegistrationEvidence
    source=packet(['출고요청','거래처: 합성 원본 선택 취소']);draft=classify(source);draft.record.shipping_company='jiwoo'
    r=window.store.register_request(draft.record,RegistrationEvidence(source,draft.evidence()))
    d=ProofDialog(window.store,r,'receipt',window.workspace);d.show()
    QTimer.singleShot(20,d.reject)
    try:
        d.add_stored()
        assert d.source_picker is None and not d.isVisible() and not proof.listing(window.store,r.id)
    finally:d.done(0);d.deleteLater()
