"""Destination assignment uses real review/storage, isolated synthetic data only."""
from copy import deepcopy
from dataclasses import asdict, replace
import json
import pytest
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QDialog, QMessageBox, QApplication
from destination_assignment import capture, assignment
from destination_picker import DestinationPicker
from request_review import RequestReview
from request_storage import RegistrationEvidence
from shipping_store import ShippingStore, ShippingError, Item, Shipment
from qa_company import selected_review
from test_request_document import packet
from test_request_review import window
from test_app import qapp


def synthetic():
    return packet(['거래처: 합성 직접 지정','품목: 합성컵가 수량: 648 단위: 박스',
                   '품목: 합성컵나 수량: 216 단위: 박스','합성상샤-사천','합성상샤-사천'],
                  extra=(['합성 물류센터','합성도 시험로 123'],),
                  original=['처음 OCR','합성상사-사천'])


@pytest.fixture
def review(window,qapp):
    d=selected_review(RequestReview(window.store,synthetic(),window))
    d.show();qapp.processEvents()
    yield d
    d.done(0);d.deleteLater();qapp.processEvents()


@pytest.fixture
def picker(review,qapp):
    d=DestinationPicker(review);d.show();qapp.processEvents()
    yield d
    d.done(0);d.deleteLater();qapp.processEvents()


def choose(d,occurrence=0):
    indices=[i for i,w in enumerate(d.pane.view.words) if w.text=='합성상샤-사천']
    d.pane.view.select([indices[occurrence]])


def test_capture_validates_reference_and_keeps_multiline_and_duplicate_origins():
    p=synthetic();s=p.sources[0]
    a=capture(p,s.id,0,'used',[len(s.pages[0].words)-2])
    b=capture(p,s.id,0,'used',[len(s.pages[0].words)-1])
    assert a.text==b.text and a!=b
    other=p.sources[1]
    multi=capture(p,other.id,0,'used',list(range(len(other.pages[0].words))))
    assert multi.text=='합성 물류센터\n합성도 시험로 123'
    entry=assignment(p,multi,'사용자가 보정한 주소','이전값',{'items':[]})
    assert entry['text']==multi.text and entry['applied_value']=='사용자가 보정한 주소'
    changed=replace(multi,image_digest='changed')
    with pytest.raises(ValueError):assignment(p,changed,'새 값','',{})


@pytest.mark.parametrize('indices',[[],[-1],[999],[True],[1,1],[1,0]])
def test_invalid_word_indices_do_not_create_evidence(indices):
    p=synthetic()
    with pytest.raises(ValueError):capture(p,p.sources[0].id,0,'used',indices)
    with pytest.raises(ValueError):capture(p,'other-source',0,'used',[0])


def test_apply_is_local_unsaved_and_original_and_other_records_unchanged(picker,review,window):
    before=deepcopy(review.packet);db_changes=window.store.connection.total_changes
    assert not picker.apply_button.isEnabled()
    choose(picker);assert picker.raw.toPlainText()=='합성상샤-사천'
    assert review.inputs['unloading_place'].text()==''
    picker.candidate.setPlainText('합성상사-사천');picker.apply_button.click()
    assert review.inputs['unloading_place'].text()=='합성상사-사천'
    assert review.packet==before and review.saved is None
    assert window.store.connection.total_changes==db_changes and not window.store.list()
    entry=review.assignments[-1]
    assert entry['text']=='합성상샤-사천' and entry['applied_value']=='합성상사-사천'
    assert len(entry['scope']['items'])==2
    assert all(t.state=='pending' for t in review.value().tasks)
    assert picker.markers and picker.pane.view.selected==set(entry['word_indices'])


def test_candidate_edit_page_and_ocr_mode_changes_require_reselection(picker):
    choose(picker);picker.candidate.setPlainText('사용자 보정값')
    picker.pane.pages.setCurrentIndex(1)
    assert picker.candidate.toPlainText()=='사용자 보정값' and not picker.apply_button.isEnabled()
    picker.pane.pages.setCurrentIndex(0);choose(picker)
    assert picker.apply_button.isEnabled()
    picker.pane.mode.setCurrentIndex(picker.pane.mode.findData(1))
    assert not picker.apply_button.isEnabled() and picker.candidate.toPlainText()=='사용자 보정값'
    picker.pane.view.select([2])
    assert not picker.apply_button.isEnabled()  # initial OCR is a different origin


def test_repeated_phrase_refresh_and_overwrite_cancellation(picker,review,monkeypatch):
    choose(picker);picker.candidate.setPlainText('합성 보정');choose(picker,1)
    assert not picker.apply_button.isEnabled()
    monkeypatch.setattr(QMessageBox,'question',lambda *a:QMessageBox.StandardButton.No)
    picker.refresh_candidate();assert picker.candidate.toPlainText()=='합성 보정'
    monkeypatch.setattr(QMessageBox,'question',lambda *a:QMessageBox.StandardButton.Yes)
    picker.refresh_candidate();assert picker.apply_button.isEnabled()
    review.inputs['unloading_place'].setText('기존 하차지')
    monkeypatch.setattr(picker,'confirm_replacement',lambda *a:False)
    picker.apply_candidate();assert review.inputs['unloading_place'].text()=='기존 하차지' and not review.assignments
    monkeypatch.setattr(picker,'confirm_replacement',lambda *a:True)
    picker.apply_candidate();assert review.assignments[-1]['before']=='기존 하차지'


def test_confirmation_revalidates_scope_and_current_field(picker,review,monkeypatch):
    choose(picker);review.inputs['unloading_place'].setText('이전 장소')
    def changed(*args):review.add_item(Item('뒤늦게 바뀐 품목','1','박스'));return True
    monkeypatch.setattr(picker,'confirm_replacement',changed)
    picker.apply_candidate()
    assert review.inputs['unloading_place'].text()=='이전 장소' and not review.assignments
    assert '다시 확인' in picker.status.text()


def test_unsaved_candidate_and_parent_memo_are_protected(picker,review,monkeypatch):
    review.memo.setPlainText('미저장 메모');choose(picker)
    picker.candidate.setPlainText('미저장 후보')
    review.destination_dialog=picker
    monkeypatch.setattr(QMessageBox,'question',lambda *a:QMessageBox.StandardButton.Cancel)
    review.reject()
    assert picker.isVisible() and review.isVisible() and picker.candidate.toPlainText()=='미저장 후보'
    assert review.memo.toPlainText()=='미저장 메모' and review.saved is None
    review.destination_dialog=None


def test_unchanged_field_new_origin_still_has_unsaved_protection(picker,review,monkeypatch):
    choose(picker);value=picker.candidate.toPlainText()
    review.inputs['unloading_place'].setText(value);review.initial=asdict(review.value())
    picker.apply_candidate()
    monkeypatch.setattr(QMessageBox,'question',lambda *a:QMessageBox.StandardButton.Cancel)
    review.reject();assert review.isVisible() and review.assignments


def test_bad_page_never_applies_old_coordinates_and_keeps_candidate(picker,review):
    choose(picker);picker.candidate.setPlainText('보존할 보정값')
    source=review.packet.sources[1];page=replace(source.pages[0],image=b'invalid')
    picker.pane.page_refs[1]=(source,page);picker.pane.pages.setCurrentIndex(1)
    assert not picker.apply_button.isEnabled() and picker.candidate.toPlainText()=='보존할 보정값'
    assert picker.pane.view.words==[] and not review.assignments


def test_multiline_candidate_roundtrip_and_failed_save_preserve_evidence(picker,review,window,monkeypatch,tmp_path,qapp):
    choose(picker);value='합성상사\n합성도 시험로 123'
    picker.candidate.setPlainText(value);picker.apply_candidate()
    assert review.inputs['unloading_place'].text()==value
    register=window.store.register_request
    monkeypatch.setattr(window.store,'register_request',lambda *a,**k:(_ for _ in ()).throw(ShippingError('합성 저장 실패')))
    review.save();assert review.saved is None and review.assignments and review.isVisible()
    monkeypatch.setattr(window.store,'register_request',register)
    review.save();assert review.saved is not None
    saved=window.store.get(review.saved.id);archive=window.store.request_evidence(saved.id)
    assert saved.unloading_place==value and archive['packet']==review.packet
    assert archive['assignments']==review.assignments
    backup=tmp_path/'saved-roundtrip.sqlite3';window.store.backup(backup)
    reopened=ShippingStore(backup)
    try:
        assert reopened.connection.execute('PRAGMA user_version').fetchone()[0]==13
        assert reopened.connection.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
        assert not reopened.connection.execute('PRAGMA foreign_key_check').fetchone()
        assert reopened.get(saved.id)==saved
        assert reopened.request_evidence(saved.id)['assignments']==review.assignments
        assert reopened.request_evidence(saved.id)['packet']==review.packet
    finally:reopened.close()


def test_existing_intake_review_retains_assignments_and_updates_only_current_record(window,qapp):
    from request_classification import classify
    p=synthetic();draft=classify(p);draft.record.shipping_company='jiwoo'
    r=window.store.register_request(draft.record,RegistrationEvidence(p,draft.evidence()),automatic=True)
    other=window.store.save(Shipment(customer='다른 출고',shipping_company='jiwoo',unloading_place='다른 하차지'))
    before=deepcopy(other)
    d=RequestReview(window.store,p,window,record=r,archive=window.store.request_evidence(r.id))
    picker=DestinationPicker(d)
    try:
        choose(picker);picker.candidate.setPlainText('현재 출고 하차지');picker.apply_candidate();d.save()
        latest=json.loads(window.store.intake(r.id)['assignments_json'])
        assert latest[-1]['applied_value']=='현재 출고 하차지'
        assert window.store.get(other.id)==before
        again=RequestReview(window.store,p,window,record=window.store.get(r.id),archive=window.store.request_evidence(r.id))
        try:assert again.assignments==latest and again.inputs['unloading_place'].text()=='현재 출고 하차지'
        finally:again.done(0);again.deleteLater()
    finally:picker.done(0);picker.deleteLater();d.done(0);d.deleteLater()


def test_actual_entry_opens_owned_picker_without_changing_memo(review,qapp):
    review.memo.setPlainText('진입 전 메모');seen=[]
    def inspect():
        d=QApplication.activeModalWidget()
        if isinstance(d,DestinationPicker):seen.append(d.review is review);d.reject()
    QTimer.singleShot(30,inspect);review.destination_source_button.click()
    assert seen==[True] and review.memo.toPlainText()=='진입 전 메모'
