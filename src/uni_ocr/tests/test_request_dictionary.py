from qa_company import synthetic_company
from dataclasses import asdict
import hashlib
import sqlite3
import pytest
from shipping_store import ShippingStore,Shipment,ShippingError
from request_classification import classify
from request_storage import RegistrationEvidence
from test_request_document import packet


@pytest.fixture
def store(tmp_path):
    result=ShippingStore(tmp_path/'synthetic.sqlite3')
    yield result
    result.close()


def test_reading_empty_dictionary_does_not_create_tables_backups_or_modify_database(store):
    before=hashlib.sha256(store.path.read_bytes()).digest()
    assert store.dictionary_entries()==()
    assert not store.connection.execute("SELECT name FROM sqlite_master WHERE name LIKE 'classification_dictionary_%'").fetchall()
    assert not list(store.path.parent.glob('before-classification-dictionary-*'))
    assert hashlib.sha256(store.path.read_bytes()).digest()==before


def test_approved_labels_and_exact_customer_alias_reopen_with_original_ocr_and_source_evidence(store):
    label=store.approve_dictionary('label','고객사','customer')
    alias=store.approve_dictionary('customer','가상상사(주)','주식회사 가상상사')
    source=packet(['고객사: 가상상사(주)','품목: LOCAL123 수량: 1O 단위: 개'])
    result=classify(source,store.dictionary_entries())
    assert result.record.customer=='주식회사 가상상사'
    assert result.record.items[0].name=='LOCAL123' and result.record.items[0].quantity=='1O'
    candidate=result.candidates['customer'][0]
    assert candidate.original_value=='가상상사(주)' and candidate.dictionary_ids==(label.id,alias.id)
    assert candidate.raw_line=='고객사: 가상상사(주)' and source.sources[0].pages[0].words[-1].text=='개'
    assert {e.id for e in result.dictionary}=={label.id,alias.id}
    store.close();again=ShippingStore(store.path)
    try:
        assert set(again.dictionary_entries())=={label,alias}
        assert classify(source,again.dictionary_entries()).record.customer==result.record.customer
    finally:again.close()


@pytest.mark.parametrize('text',['가상상사(주) 지점','X가상상사(주)','가상상사(주)X','가상상사㈜','가상상사(株)'])
def test_customer_rule_is_never_a_substring_or_fuzzy_replacement(store,text):
    store.approve_dictionary('customer','가상상사(주)','주식회사 가상상사')
    result=classify(packet([f'거래처: {text}','특이사항: 가상상사(주)']),store.dictionary_entries())
    assert result.record.customer==text and result.record.special=='가상상사(주)' and not result.dictionary


def test_case_sensitive_exact_customer_rules_are_single_pass_and_dont_touch_other_fields(store):
    store.approve_dictionary('customer','ABC','DEF')
    store.approve_dictionary('customer','DEF','GHI')
    result=classify(packet(['거래처: ABC','기사명: ABC','품목: ABC 수량: 10']),store.dictionary_entries())
    assert result.record.customer=='DEF' and result.record.driver=='ABC' and result.record.items[0].name=='ABC'
    assert classify(packet(['거래처: abc']),store.dictionary_entries()).record.customer=='abc'


def test_explicit_rules_can_unify_same_customer_but_conflicting_customers_remain_unselected(store):
    store.approve_dictionary('customer','가상A(주)','가상A')
    result=classify(packet(['거래처: 가상A(주)'],extra=(['거래처: 가상A'],)),store.dictionary_entries())
    assert result.record.customer=='가상A' and len(result.candidates['customer'])==2
    result=classify(packet(['거래처: 가상A(주)','거래처: 가상B']),store.dictionary_entries())
    assert result.record.customer=='' and any('서로 다른' in w for w in result.warnings)


def test_label_rules_keep_anchor_date_and_remarks_boundaries_and_escape_regex(store):
    store.approve_dictionary('label','고객(의뢰)+','customer')
    store.approve_dictionary('label','출발날짜','loading_date')
    rules=store.dictionary_entries()
    result=classify(packet(['고객(의뢰)+: 가상A','출발날짜: 10/28','특이사항: 고객(의뢰)+: 가상B']),rules)
    assert result.record.customer=='가상A' and result.record.loading_date=='2026-10-28'
    assert result.year_estimates=={'loading_date':'2026-11-07'}
    assert result.record.special=='고객(의뢰)+: 가상B'
    assert classify(packet(['접두고객(의뢰)+: 가상A']),rules).record.customer==''


def test_edit_delete_only_affect_future_drafts_never_saved_evidence_or_shipping(store):
    entry=store.approve_dictionary('customer','가상A(주)','가상A')
    source=packet(['거래처: 가상A(주)'])
    result=classify(source,store.dictionary_entries())
    saved=store.register_request(synthetic_company(result.record),RegistrationEvidence(source,result.evidence()))
    before=store.request_evidence(saved.id)
    edited=store.approve_dictionary('customer','가상A(주)','새 표준명',identifier=entry.id,revision=entry.revision)
    assert edited.id==entry.id and edited.revision==2 and edited.created_at==entry.created_at
    assert classify(source,store.dictionary_entries()).record.customer=='새 표준명'
    store.delete_dictionary(edited.id,edited.revision)
    assert classify(source,store.dictionary_entries()).record.customer=='가상A(주)'
    assert store.get(saved.id).customer=='가상A' and store.request_evidence(saved.id)==before
    assert before['classification']['dictionary']==[asdict(entry)]


@pytest.mark.parametrize('kind,expression,target',[
    ('label','거래처','customer'),('label','상차일','customer'),('label','고객사:','customer'),
    ('label','고객사','not-a-field'),('label','','customer'),('other','고객사','customer'),
    ('customer','가상A','가상A'),('customer','가상A','')])
def test_invalid_or_builtin_shadowing_rules_are_rejected_without_ddl(store,kind,expression,target):
    with pytest.raises(ShippingError):store.approve_dictionary(kind,expression,target)
    assert store.dictionary_entries()==() and not list(store.path.parent.glob('before-classification-dictionary-*'))


def test_duplicate_normalized_expression_and_stale_edit_delete_never_overwrite(store):
    entry=store.approve_dictionary('label','고객   업체','customer')
    with pytest.raises(ShippingError):store.approve_dictionary('label','고객 업체','recipient')
    edited=store.approve_dictionary('label','고객 업체','recipient',identifier=entry.id,revision=entry.revision)
    with pytest.raises(ShippingError):store.approve_dictionary('label','고객 업체','driver',identifier=entry.id,revision=entry.revision)
    with pytest.raises(ShippingError):store.delete_dictionary(entry.id,entry.revision)
    assert store.dictionary_entries()==(edited,)


def test_first_dictionary_backup_failure_leaves_existing_database_untouched(store,monkeypatch):
    old=store.save(synthetic_company(Shipment(customer='기존 출고',memo='유지')))
    before=hashlib.sha256(store.path.read_bytes()).digest()
    monkeypatch.setattr(store,'backup',lambda *a:(_ for _ in ()).throw(ShippingError('합성 백업 실패')))
    with pytest.raises(ShippingError):store.approve_dictionary('label','고객사','customer')
    assert store.get(old.id)==old and store.dictionary_entries()==()
    assert hashlib.sha256(store.path.read_bytes()).digest()==before


def test_first_dictionary_ddl_rolls_back_when_entry_save_fails(store,monkeypatch):
    import request_dictionary
    create=request_dictionary.create_extension
    def fail(connection):
        create(connection)
        raise ShippingError('합성 저장 실패')
    monkeypatch.setattr(request_dictionary,'create_extension',fail)
    with pytest.raises(ShippingError):store.approve_dictionary('label','고객사','customer')
    assert store.dictionary_entries()==()
    assert not store.connection.execute("SELECT name FROM sqlite_master WHERE name='classification_dictionary_meta'").fetchone()
    assert len(list(store.path.parent.glob('before-classification-dictionary-*')))==1


def test_backup_restore_includes_dictionary_and_old_backup_restores_no_dictionary(store):
    old=store.save(synthetic_company(Shipment(customer='기존 출고')))
    initial=store.backup(store.path.parent/'before.sqlite3')
    entry=store.approve_dictionary('label','고객사','customer')
    complete=store.backup(store.path.parent/'with-dictionary.sqlite3')
    store.delete_dictionary(entry.id,entry.revision)
    store.restore(complete)
    assert store.dictionary_entries()==(entry,) and store.get(old.id)==old
    recovery=store.restore(initial)
    assert store.dictionary_entries()==() and store.get(old.id)==old
    previous=ShippingStore(recovery)
    try:assert previous.dictionary_entries()==(entry,)
    finally:previous.close()


@pytest.mark.parametrize('mode',['future','partial','bad-data'])
def test_invalid_dictionary_is_not_reset_or_applied(store,mode):
    store.approve_dictionary('label','고객사','customer')
    if mode=='future':store.connection.execute('UPDATE classification_dictionary_meta SET version=999')
    elif mode=='partial':store.connection.execute('DROP TABLE classification_dictionary_entries')
    else:store.connection.execute("UPDATE classification_dictionary_entries SET target='unknown'")
    store.connection.commit()
    before=hashlib.sha256(store.path.read_bytes()).digest()
    if mode=='bad-data':
        with pytest.raises(ShippingError):store.dictionary_entries()
    else:
        store.close()
        with pytest.raises(ShippingError):ShippingStore(store.path)
    assert hashlib.sha256(store.path.read_bytes()).digest()==before


def test_user_expressions_are_sql_parameters_not_executable_statements(store):
    expression="가상'; DROP TABLE shipments; --"
    store.approve_dictionary('customer',expression,'승인된 가상회사')
    assert classify(packet(['거래처: '+expression]),store.dictionary_entries()).record.customer=='승인된 가상회사'
    assert store.save(synthetic_company(Shipment(customer='이후 출고'))).customer=='이후 출고'
