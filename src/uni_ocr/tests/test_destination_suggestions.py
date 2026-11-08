"""Synthetic warnings only: destination review never invents a customer or pickup."""
from qa_company import synthetic_company,synthetic_companies,selected_review
from copy import deepcopy
from dataclasses import asdict,replace
import hashlib
import pytest
from PySide6.QtCore import Qt,QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication,QMessageBox
from request_classification import classify
from request_destination import SUGGESTIONS
from request_review import RequestReview
from request_storage import RegistrationEvidence
from test_request_layout import form
from test_daily_intake import window
from test_app import qapp


def notes(*rows):
    return form([('주의해야 할 사항',20,200)]+[(s,330,190+40*n) for n,s in enumerate(rows)])


def draft(*rows):return classify(notes(*rows))


@pytest.mark.parametrize('raw',[
    '* 가상산업(합성유통) 전남 가상군 시험읍 가상로45',
    '* 가상산업(합성유통)전남가상군시험읍가상로45',
    '* 합성물류 서울특별시 가상구 시험대로 123-4',
    '* 가상시 시험길 12',
])
def test_candidate_only_keeps_customer_pickup_and_destination_unconfirmed(raw):
    packet=notes(raw,'000-000-0000');before=deepcopy(packet);c=classify(packet)
    assert c.record.customer==c.record.loading_place==c.record.unloading_place==''
    assert len(c.candidates[SUGGESTIONS])==1
    candidate=c.candidates[SUGGESTIONS][0]
    assert candidate.field=='unloading_place' and candidate.value==raw.lstrip('* ')
    assert '000-000-0000' not in candidate.value and '000-000-0000' in c.record.special
    assert all(packet.sources[0].pages[0].words[i] for i in candidate.words)
    assert packet==before


@pytest.mark.parametrize('raw',[
    '* 전화 000-000-0000','* 가상산업 합성제품 120박스','* 시험로 12',
    '* 상차지 가상시 시험로12','* 반품 가상시 시험로12',
    '* 세금계산서 가상시 시험로12','* 문의 가상시 시험로12',
    '* 본사 가상시 시험로12','* 주소 변경: 가상시 시험로12',
])
def test_weak_or_other_business_roles_are_not_destination_candidates(raw):
    c=draft(raw)
    assert SUGGESTIONS not in c.candidates and c.record.unloading_place==''


def test_wrapped_company_and_address_link_with_exact_original_indices():
    c=draft('* 가상산업(합성유통)','전남 가상군 시험읍 가상로45','000-000-0000')
    assert c.candidates[SUGGESTIONS][0].value=='가상산업(합성유통) 전남 가상군 시험읍 가상로45'
    assert len(c.candidates[SUGGESTIONS][0].words)>1


def test_multiple_addresses_remain_separate_candidates():
    c=draft('* 가상산업 가상시 첫째로12','* 합성유통 합성시 둘째로45')
    assert len(c.candidates[SUGGESTIONS])==2 and c.record.unloading_place==''


def test_address_outside_warning_section_does_not_create_suggestion():
    assert SUGGESTIONS not in classify(form([('가상산업 가상시 시험로12',40,100)])).candidates


def test_explicit_destination_and_customer_keep_existing_behavior():
    c=classify(form([('거래처: 가상고객',20,20),('하차지: 확정 납품처',20,70),
        ('주의해야 할 사항',20,200),('* 가상산업 가상시 시험로12',330,190)]))
    assert c.record.customer=='가상고객' and c.record.unloading_place=='확정 납품처'
    assert SUGGESTIONS not in c.candidates


def test_approved_warning_caption_mapping_is_not_overridden(window):
    window.store.approve_dictionary('label','주의해야할사항','recipient')
    c=classify(notes('* 가상산업 가상시 시험로12'),window.store.dictionary_entries())
    assert SUGGESTIONS not in c.candidates


def open_review(window,qapp,*,legacy=False):
    packet=notes('* 가상산업 가상시 시험로12','000-000-0000');c=classify(packet)
    evidence=c.evidence()
    if legacy:evidence['candidates'].pop(SUGGESTIONS)
    record=window.store.register_request(synthetic_company(c.record),RegistrationEvidence(packet,evidence),automatic=True)
    archive=window.store.request_evidence(record.id)
    dialog=selected_review(RequestReview(window.store,archive['packet'],window,record=record,archive=archive))
    dialog.show();QTest.qWait(25);qapp.processEvents()
    return dialog,record,archive


def discard(dialog,qapp):
    def confirm():
        for widget in QApplication.topLevelWidgets():
            if isinstance(widget,QMessageBox) and widget.parent() is dialog:
                QTest.mouseClick(widget.button(QMessageBox.StandardButton.Discard),Qt.MouseButton.LeftButton)
    QTimer.singleShot(0,confirm)
    dialog.reject();dialog.deleteLater();qapp.processEvents()


@pytest.mark.parametrize('legacy',[False,True])
def test_saved_or_old_archive_candidate_preview_apply_cancel_changes_nothing(window,qapp,legacy,monkeypatch):
    import core
    monkeypatch.setattr(core.LocalOCR,'__init__',lambda *a,**k:(_ for _ in ()).throw(AssertionError('No OCR for saved candidates')))
    dialog,record,archive=open_review(window,qapp,legacy=legacy)
    before=hashlib.sha256(window.store.path.read_bytes()).hexdigest();saved=deepcopy(asdict(record))
    try:
        assert dialog.inputs['unloading_place'].isVisible() and dialog.destination_box.isVisible()
        assert dialog.inputs['unloading_place'].text()==''
        assert '후보 확인 필요' in dialog.review_labels['unloading_place'].text()
        dialog.fill_empty_fields();assert dialog.inputs['unloading_place'].text()==''
        window.copy_text('합성 클립보드 유지');qapp.processEvents()
        QTest.mouseClick(dialog.destination_preview,Qt.MouseButton.LeftButton)
        assert dialog.evidence.view.selected and dialog.value().unloading_place==''
        assert qapp.clipboard().text()=='합성 클립보드 유지'
        QTest.mouseClick(dialog.destination_apply,Qt.MouseButton.LeftButton)
        assert dialog.value().unloading_place=='가상산업 가상시 시험로12'
        assert dialog.value().customer==dialog.value().loading_place==''
        assert asdict(window.store.get(record.id))==saved
    finally:discard(dialog,qapp)
    assert window.store.request_evidence(record.id)==archive
    assert hashlib.sha256(window.store.path.read_bytes()).hexdigest()==before


def test_apply_edit_save_restart_preserves_original_and_manual_fields(window,qapp):
    dialog,record,archive=open_review(window,qapp)
    dialog.inputs['customer'].setText('수동 거래처');dialog.inputs['loading_place'].setText('수동 상차지')
    QTest.mouseClick(dialog.destination_apply,Qt.MouseButton.LeftButton)
    dialog.inputs['unloading_place'].setText('검토한 하차지');dialog.save()
    assert dialog.saved and window.store.get(record.id).unloading_place=='검토한 하차지'
    assert window.store.get(record.id).customer=='수동 거래처' and window.store.get(record.id).loading_place=='수동 상차지'
    assert window.store.request_evidence(record.id)==archive
    from shipping_store import ShippingStore
    other=ShippingStore(window.store.path)
    try:assert other.get(record.id).unloading_place=='검토한 하차지'
    finally:other.close()
    dialog.deleteLater();qapp.processEvents()


def test_manual_input_survives_preview_and_autofill(window,qapp):
    dialog,_,_=open_review(window,qapp)
    try:
        dialog.inputs['unloading_place'].setText('사용자 입력')
        QTest.mouseClick(dialog.destination_preview,Qt.MouseButton.LeftButton)
        dialog.fill_empty_fields()
        assert dialog.value().unloading_place=='사용자 입력'
    finally:discard(dialog,qapp)


def test_candidate_copy_keeps_original_bullet_and_does_not_copy_suggestion_rewrite(window,qapp):
    from core import selection_text
    dialog,_,_=open_review(window,qapp)
    try:
        QTest.mouseClick(dialog.destination_preview,Qt.MouseButton.LeftButton)
        view=dialog.evidence.view
        expected=selection_text([view.words[i] for i in sorted(view.selected)])
        window.copy_text('합성 복사 대기');qapp.processEvents()
        view.setFocus();QTest.keyClick(view,Qt.Key.Key_C,Qt.KeyboardModifier.ControlModifier)
        qapp.processEvents()
        assert expected.startswith('*') and qapp.clipboard().text()==expected
        assert dialog.value().unloading_place==''
    finally:discard(dialog,qapp)


def test_saved_candidate_keeps_manual_customer_and_pickup_in_draft():
    source=form([('거래처: 수동과 별개 고객',20,20),('상차지: 명시된 출발장',20,70),
        ('주의해야 할 사항',20,200),('* 가상산업 가상시 시험로12',330,190)])
    c=classify(source)
    assert c.record.customer=='수동과 별개 고객' and c.record.loading_place=='명시된 출발장'
    assert c.record.unloading_place=='' and len(c.candidates[SUGGESTIONS])==1


def test_two_pages_keep_independent_address_candidates_and_saved_scope():
    from request_destination import archived_suggestions
    a=notes('* 가상산업 가상시 시험로12');b=notes('* 합성유통 합성시 둘째로45')
    second=replace(b.sources[0].pages[0],index=1)
    packet=replace(a,sources=(replace(a.sources[0],pages=(a.sources[0].pages[0],second)),))
    c=classify(packet)
    assert len(c.candidates[SUGGESTIONS])==2 and {v.page for v in c.candidates[SUGGESTIONS]}=={0,1}
    values=archived_suggestions(packet,scope={'source_id':a.sources[0].id,'page':1})
    assert len(values)==1 and values[0].page==1 and values[0].value.startswith('합성유통')


def test_suggestion_evidence_restores_with_existing_candidate_schema():
    from request_intake import restore_classification
    c=draft('* 가상산업 가상시 시험로12')
    restored=restore_classification(c.evidence(),c.record)
    assert restored.candidates[SUGGESTIONS]==c.candidates[SUGGESTIONS]
    assert restored.record.customer==restored.record.loading_place==restored.record.unloading_place==''


@pytest.mark.parametrize('mode',[0,1])
def test_split_row_address_preview_survives_page_row_focus_and_ocr_mode(window,qapp,mode):
    from test_request_split import dispatch_form,pairs
    data=dispatch_form();page=data.sources[0].pages[0]
    footer=form([('주의해야 할 사항',20,1200),('* 가상산업 가상시 시험로12',330,1190)])
    offset=max(w.line for w in page.words)+1
    words=page.words+tuple(replace(w,line=w.line+offset) for w in footer.sources[0].pages[0].words)
    data=replace(data,sources=(replace(data.sources[0],pages=(replace(page,words=words,original_words=words),)),))
    records=window.store.register_requests(synthetic_companies(pairs(data)));record=records[2]
    archive=window.store.request_evidence(record.id)
    dialog=selected_review(RequestReview(window.store,archive['packet'],window,record=record,archive=archive))
    try:
        dialog.show();QTest.qWait(25)
        pane=dialog.evidence;pane.mode.setCurrentIndex(mode);pane.tabs.setCurrentIndex(1);QTest.qWait(25)
        QTest.mouseClick(dialog.destination_preview,Qt.MouseButton.LeftButton);QTest.qWait(25)
        candidate=dialog.destination_items[0].data(0,Qt.ItemDataRole.UserRole)
        centre=pane.view.polygons[candidate.words[-1]].boundingRect().center()
        assert pane.view.viewport().rect().contains(pane.view.mapFromScene(centre))
        assert pane.row_focus.marker is not None and pane.mode.currentData()==0 and pane.tabs.currentIndex()==0
        assert pane.view.selected==set(candidate.words)
        assert window.store.request_evidence(record.id)==archive
    finally:discard(dialog,qapp)
