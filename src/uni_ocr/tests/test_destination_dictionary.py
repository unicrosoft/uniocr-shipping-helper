"""Approved literal destination expressions are suggestions, never other fields."""
from qa_company import synthetic_company,selected_review
from copy import deepcopy
from dataclasses import asdict
import hashlib
import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from request_classification import classify
from request_destination import SUGGESTIONS
from request_storage import RegistrationEvidence
from shipping_store import Shipment,ShippingError,ShippingStore
from dictionary_ui import DictionaryEditor,DictionaryManager
from request_review import RequestReview
from test_request_dictionary import store
from test_request_layout import form
from test_daily_intake import window
from test_app import qapp
from test_destination_suggestions import discard


def source(text='* 합성 납품센터'):
    return form([('주의해야 할 사항',20,200),(text,330,190)])


def test_read_does_not_create_destination_tables_or_change_old_database(store):
    before=hashlib.sha256(store.path.read_bytes()).hexdigest()
    assert store.dictionary_entries()==()
    assert not store.connection.execute("SELECT name FROM sqlite_master WHERE name LIKE 'destination_dictionary_%'").fetchall()
    assert hashlib.sha256(store.path.read_bytes()).hexdigest()==before


def test_approve_future_candidate_only_preserves_raw_and_current_record(store):
    data=source();initial=classify(data);record=store.register_request(synthetic_company(initial.record),RegistrationEvidence(data,initial.evidence()),automatic=True)
    archive=store.request_evidence(record.id);before=deepcopy(asdict(record))
    rule=store.approve_dictionary('destination','합성 납품센터','가상시 가상로 45')
    current=classify(source(),store.dictionary_entries())
    assert current.record.customer==current.record.loading_place==current.record.unloading_place==''
    c=current.candidates[SUGGESTIONS][0]
    assert c.value=='가상시 가상로 45' and c.original_value=='합성 납품센터' and c.dictionary_ids==(rule.id,)
    assert c.raw_line=='* 합성 납품센터' and current.dictionary==(rule,)
    assert store.request_evidence(record.id)==archive and asdict(store.get(record.id))==before


@pytest.mark.parametrize('value',['X합성 납품센터','합성 납품센터 지점','합성납품센터','합성 납품센터X','합성 납품센터(별관)'])
def test_partial_or_similar_expressions_never_match(store,value):
    store.approve_dictionary('destination','합성 납품센터','확인한 주소')
    assert SUGGESTIONS not in classify(source('* '+value),store.dictionary_entries()).candidates


def test_literal_punctuation_and_whitespace_are_single_pass(store):
    a=store.approve_dictionary('destination','* A(센터)+ [1]','B센터')
    store.approve_dictionary('destination','B센터','다른 주소')
    c=classify(source('* A(센터)+   [1]'),store.dictionary_entries())
    assert [v.value for v in c.candidates[SUGGESTIONS]]==['B센터'] and c.dictionary==(a,)
    assert SUGGESTIONS not in classify(source('* a(센터)+ [1]'),store.dictionary_entries()).candidates


@pytest.mark.parametrize('line',['상차지: 합성 납품센터','거래처: 합성 납품센터','반품: 합성 납품센터','문의: 합성 납품센터'])
def test_explicit_other_roles_are_not_reinterpreted(store,line):
    store.approve_dictionary('destination',line,'확인한 주소')
    assert SUGGESTIONS not in classify(source(line),store.dictionary_entries()).candidates


def test_identity_expression_is_allowed_for_destination_only(store):
    rule=store.approve_dictionary('destination','합성 납품센터','합성 납품센터')
    assert classify(source(),store.dictionary_entries()).candidates[SUGGESTIONS][0].dictionary_ids==(rule.id,)
    with pytest.raises(ShippingError):store.approve_dictionary('customer','합성 납품센터','합성 납품센터')


def test_two_aligned_lines_match_without_joining_unrelated_rows(store):
    store.approve_dictionary('destination','합성 납품센터 별관','확인한 주소')
    data=form([('합성 납품센터',100,100),('별관',100,140)])
    assert classify(data,store.dictionary_entries()).candidates[SUGGESTIONS][0].value=='확인한 주소'
    far=form([('합성 납품센터',100,100),('별관',900,140)])
    assert SUGGESTIONS not in classify(far,store.dictionary_entries()).candidates


def test_different_destinations_and_builtin_candidates_remain_separate(store):
    store.approve_dictionary('destination','가상산업 가상시 시험로12','사용자가 확인한 주소')
    c=classify(source('* 가상산업 가상시 시험로12'),store.dictionary_entries())
    assert {v.value for v in c.candidates[SUGGESTIONS]}=={'가상산업 가상시 시험로12','사용자가 확인한 주소'}
    assert c.record.unloading_place==''


def test_edit_delete_and_reopen_only_affect_future_requests(store):
    rule=store.approve_dictionary('destination','합성 납품센터','첫 주소')
    data=source();c=classify(data,store.dictionary_entries());record=store.register_request(synthetic_company(c.record),RegistrationEvidence(data,c.evidence()),automatic=True)
    archive=store.request_evidence(record.id)
    changed=store.approve_dictionary('destination','합성 납품센터','수정 주소',identifier=rule.id,revision=rule.revision)
    assert classify(source(),store.dictionary_entries()).candidates[SUGGESTIONS][0].value=='수정 주소'
    with pytest.raises(ShippingError):store.delete_dictionary(rule.id,rule.revision)
    store.delete_dictionary(changed.id,changed.revision)
    assert SUGGESTIONS not in classify(source(),store.dictionary_entries()).candidates
    assert store.request_evidence(record.id)==archive
    other=ShippingStore(store.path)
    try:assert other.dictionary_entries()==() and other.request_evidence(record.id)==archive
    finally:other.close()


def test_backup_restore_and_cross_kind_edit_keep_existing_entries(store):
    label=store.approve_dictionary('label','고객사','customer')
    d=store.approve_dictionary('destination','합성 납품센터','주소')
    backup=store.backup(store.path.parent/'synthetic-backup.sqlite3')
    converted=store.approve_dictionary('customer','합성 납품센터','고객',identifier=d.id,revision=d.revision)
    assert set(store.dictionary_entries())=={label,converted}
    store.restore(backup);assert set(store.dictionary_entries())=={label,d}
    changed=store.approve_dictionary('destination','고객사','주소',identifier=label.id,revision=label.revision)
    assert set(store.dictionary_entries())=={d,changed}


def test_destination_first_backup_failure_does_not_modify_existing_data(store,monkeypatch):
    old=store.save(synthetic_company(Shipment(customer='기존 합성 출고')));before=hashlib.sha256(store.path.read_bytes()).hexdigest()
    monkeypatch.setattr(store,'backup',lambda *a:(_ for _ in ()).throw(ShippingError('합성 백업 실패')))
    with pytest.raises(ShippingError):store.approve_dictionary('destination','센터','주소')
    assert store.get(old.id)==old and hashlib.sha256(store.path.read_bytes()).hexdigest()==before


def test_destination_transaction_failure_rolls_back_tables(store,monkeypatch):
    import request_dictionary as module
    create=module.create_extension
    def fail(connection,kind='label'):
        create(connection,kind);raise ShippingError('합성 저장 실패')
    monkeypatch.setattr(module,'create_extension',fail)
    with pytest.raises(ShippingError):store.approve_dictionary('destination','센터','주소')
    assert store.dictionary_entries()==()
    assert not store.connection.execute("SELECT name FROM sqlite_master WHERE name LIKE 'destination_dictionary_%'").fetchall()


def test_editor_cancel_approve_manager_edit_delete_are_explicit(window,qapp):
    editor=DictionaryEditor(window.store,kind='destination',expression='합성 납품센터',target='확인 주소');editor.show();qapp.processEvents()
    assert editor.destination.isVisible();editor.reject();assert window.store.dictionary_entries()==()
    editor.deleteLater();qapp.processEvents()
    editor=DictionaryEditor(window.store,kind='destination',expression='합성 납품센터',target='확인 주소');editor.show()
    QTest.mouseClick(editor.approve_button,Qt.MouseButton.LeftButton);assert editor.saved and editor.saved.kind=='destination'
    manager=DictionaryManager(window.store);manager.show();qapp.processEvents()
    assert manager.destination_button.isVisible() and manager.table.topLevelItemCount()==1
    manager.reject();editor.deleteLater();manager.deleteLater();qapp.processEvents()


def test_review_registration_prefills_source_and_confirmed_value_without_saving_shipment(window,qapp,monkeypatch):
    data=source();c=classify(data);record=window.store.register_request(synthetic_company(c.record),RegistrationEvidence(data,c.evidence()),automatic=True)
    archive=window.store.request_evidence(record.id)
    dialog=selected_review(RequestReview(window.store,archive['packet'],window,record=record,archive=archive));dialog.show();qapp.processEvents()
    try:
        dialog.evidence.view.select([4,5]);dialog.inputs['unloading_place'].setText('직접 확인 주소')
        def opened(child):
            assert child.kind.currentData()=='destination' and child.destination.text()=='직접 확인 주소'
            assert child.expression.text()=='합성 납품센터';child.approve()
        monkeypatch.setattr(dialog,'run_dictionary_dialog',opened)
        QTest.mouseClick(dialog.dictionary_destination_button,Qt.MouseButton.LeftButton)
        assert window.store.dictionary_entries()[0].kind=='destination'
        assert not window.store.get(record.id).unloading_place
        assert window.store.request_evidence(record.id)==archive
    finally:discard(dialog,qapp)


def test_saved_dictionary_snapshot_survives_current_rule_deletion_in_review(window,qapp):
    rule=window.store.approve_dictionary('destination','합성 납품센터','확인 주소')
    data=source();c=classify(data,window.store.dictionary_entries());record=window.store.register_request(synthetic_company(c.record),RegistrationEvidence(data,c.evidence()),automatic=True)
    archive=window.store.request_evidence(record.id);window.store.delete_dictionary(rule.id,rule.revision)
    dialog=selected_review(RequestReview(window.store,archive['packet'],window,record=record,archive=archive));dialog.show();qapp.processEvents()
    try:
        assert dialog.destination_choices.count()==1 and dialog.classification.dictionary==(rule,)
        assert dialog.value().customer==dialog.value().loading_place==dialog.value().unloading_place==''
        dialog.fill_empty_fields();assert not dialog.value().unloading_place
    finally:discard(dialog,qapp)
    assert window.store.request_evidence(record.id)==archive


def test_normalized_duplicate_and_stale_edit_cannot_overwrite_destination(store):
    rule=store.approve_dictionary('destination','* 합성   납품센터','첫 주소')
    with pytest.raises(ShippingError):store.approve_dictionary('destination','합성 납품센터','다른 주소')
    edited=store.approve_dictionary('destination',rule.expression,'수정 주소',identifier=rule.id,revision=rule.revision)
    with pytest.raises(ShippingError):store.approve_dictionary('destination',rule.expression,'잘못된 주소',identifier=rule.id,revision=rule.revision)
    assert store.dictionary_entries()==(edited,)


@pytest.mark.parametrize('mode',['future','partial','bad-kind'])
def test_broken_destination_dictionary_is_rejected_without_reset(store,mode):
    store.approve_dictionary('destination','센터','주소')
    if mode=='future':store.connection.execute('UPDATE destination_dictionary_meta SET version=999')
    elif mode=='partial':store.connection.execute('DROP TABLE destination_dictionary_meta')
    else:store.connection.execute("UPDATE destination_dictionary_entries SET target='' ")
    store.connection.commit();before=hashlib.sha256(store.path.read_bytes()).hexdigest()
    with pytest.raises(ShippingError):store.dictionary_entries()
    assert hashlib.sha256(store.path.read_bytes()).hexdigest()==before


def test_approving_rule_does_not_reclassify_previously_registered_request(window,qapp):
    data=source();c=classify(data);record=window.store.register_request(synthetic_company(c.record),RegistrationEvidence(data,c.evidence()),automatic=True)
    archive=window.store.request_evidence(record.id)
    window.store.approve_dictionary('destination','합성 납품센터','나중에 승인한 주소')
    dialog=selected_review(RequestReview(window.store,archive['packet'],window,record=record,archive=archive));dialog.show();qapp.processEvents()
    try:
        assert dialog.destination_items==[] and not dialog.value().unloading_place
    finally:discard(dialog,qapp)
    assert window.store.request_evidence(record.id)==archive


def test_centered_warning_caption_does_not_break_approved_two_line_expression(store):
    store.approve_dictionary('destination','합성산업 가상시 시험로45','확인 주소')
    data=form([('* 합성산업',330,190),('주의해야 할 사항',20,200),('가상시 시험로45',330,230)])
    values=classify(data,store.dictionary_entries()).candidates[SUGGESTIONS]
    assert any(c.value=='확인 주소' and c.dictionary_ids for c in values)
