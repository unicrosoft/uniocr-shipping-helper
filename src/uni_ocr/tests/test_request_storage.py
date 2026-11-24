from shipping_store import SCHEMA_VERSION
from qa_company import synthetic_proofs
from qa_company import synthetic_company
from copy import deepcopy
from dataclasses import asdict,replace
import json
import sqlite3
import pytest
from shipping_store import ShippingStore,Shipment,ShippingError
from request_storage import RegistrationEvidence,export_original
from request_classification import classify
from test_request_document import packet


@pytest.fixture
def store(tmp_path):
    result=ShippingStore(tmp_path/'synthetic.sqlite3')
    yield result
    result.close()


def evidence():
    data=packet(['거래처: 가상 원문','상차일: 2026-10-28','상차시간: 09:30'],extra=(['수신인: 합성 수신'],))
    draft=classify(data)
    return draft.record,RegistrationEvidence(data,draft.evidence(),({'field':'customer','text':'수정 승인값'},))


def test_registration_is_atomic_and_archive_roundtrips_original_ocr_review_and_provenance(store):
    old=store.save(synthetic_company(Shipment(customer='기존 출고',memo='보존')))
    before=asdict(old)
    record,ev=evidence();record.customer='검수 후 거래처'
    saved=store.register_request(synthetic_company(record),ev)
    archived=store.request_evidence(saved.id)
    assert archived['packet']==ev.packet
    assert archived['reviewed']['customer']=='검수 후 거래처'
    assert archived['classification']['proposed']['customer']=='가상 원문'
    assert archived['assignments']==[{'field':'customer','text':'수정 승인값'}]
    assert len(archived['packet'].sources)==2 and asdict(store.get(old.id))==before
    assert store.connection.execute('PRAGMA user_version').fetchone()[0]==SCHEMA_VERSION
    backups=list(store.path.parent.glob('before-request-archive-*.sqlite3'))
    assert len(backups)==1
    previous=ShippingStore(backups[0])
    try:assert not previous.has_request(old.id) and asdict(previous.get(old.id))==before
    finally:previous.close()
    store.close();reopened=ShippingStore(store.path)
    try:assert reopened.request_evidence(saved.id)==archived
    finally:reopened.close()


def test_manual_edits_do_not_overwrite_registered_original_or_initial_review(store):
    record,ev=evidence();saved=store.register_request(synthetic_company(record),ev)
    archive=store.request_evidence(saved.id)
    synthetic_proofs(store,saved)
    saved.customer='이후 수정';saved.memo='새 메모';saved.tasks[-1].state='done'
    store.save(synthetic_company(saved))
    assert store.request_evidence(saved.id)==archive
    assert store.get(saved.id).customer=='이후 수정'


def test_first_extension_creation_and_all_blobs_roll_back_on_failure(store,monkeypatch):
    import request_storage
    old=store.save(synthetic_company(Shipment(customer='기존 출고')))
    record,ev=evidence()
    append=request_storage.append_evidence
    def fail(connection,record,evidence):
        append(connection,record,evidence)
        raise ShippingError('합성 저장 실패')
    monkeypatch.setattr(request_storage,'append_evidence',fail)
    with pytest.raises(ShippingError):store.register_request(synthetic_company(record),ev)
    assert [r['id'] for r in store.list()]==[old.id]
    assert not store.connection.execute("SELECT name FROM sqlite_master WHERE name='request_bundles'").fetchone()
    assert len(store.history(old.id))==1


def test_backup_failure_prevents_any_extension_or_new_shipment(store,monkeypatch):
    record,ev=evidence()
    monkeypatch.setattr(store,'backup',lambda *a:(_ for _ in ()).throw(ShippingError('합성 백업 실패')))
    with pytest.raises(ShippingError):store.register_request(synthetic_company(record),ev)
    assert not store.list()
    assert not store.connection.execute("SELECT name FROM sqlite_master WHERE name='request_bundles'").fetchone()


def test_backup_restore_include_original_bytes_and_old_backup_without_documents_is_supported(store,tmp_path):
    legacy=store.backup(tmp_path/'legacy.sqlite3')
    record,ev=evidence();saved=store.register_request(synthetic_company(record),ev)
    full=store.backup(tmp_path/'with-documents.sqlite3')
    archived=store.request_evidence(saved.id)
    recovery=store.restore(legacy)
    assert store.list()==[] and not store.has_request(saved.id)
    prior=ShippingStore(recovery)
    try:assert prior.request_evidence(saved.id)==archived
    finally:prior.close()
    store.restore(full)
    assert store.request_evidence(saved.id)==archived


def test_extension_is_lazy_for_manual_records_and_old_open(store):
    record=store.save(synthetic_company(Shipment(customer='수동 출고')))
    assert not store.has_request(record.id) and store.request_evidence(record.id) is None
    assert not store.connection.execute("SELECT name FROM sqlite_master WHERE type='table' AND name LIKE 'request_%'").fetchall()


def test_existing_shipment_cannot_be_replaced_by_document_registration(store):
    record,ev=evidence();saved=store.register_request(synthetic_company(record),ev)
    before=store.request_evidence(saved.id)
    with pytest.raises(ShippingError):store.register_request(synthetic_company(saved),ev)
    assert store.request_evidence(saved.id)==before


def test_corrupt_or_future_document_archive_fails_without_reset(store):
    record,ev=evidence();store.register_request(synthetic_company(record),ev)
    store.connection.execute('UPDATE request_archive_meta SET version=99');store.connection.commit()
    store.close();before=store.path.read_bytes()
    with pytest.raises(ShippingError):ShippingStore(store.path)
    assert store.path.read_bytes()==before


def test_changed_blob_is_reported_without_mutating_archive(store):
    record,ev=evidence();saved=store.register_request(synthetic_company(record),ev)
    store.connection.execute("UPDATE request_sources SET original=x'00'");store.connection.commit()
    with pytest.raises(ShippingError):store.request_evidence(saved.id)


def test_export_exact_original_never_overwrites_and_rejects_wrong_extension(store,tmp_path):
    record,ev=evidence();saved=store.register_request(synthetic_company(record),ev)
    source=store.request_evidence(saved.id)['packet'].sources[0]
    output=tmp_path/'original.png'
    export_original(source,output)
    assert output.read_bytes()==source.data
    with pytest.raises(ShippingError):export_original(source,output)
    with pytest.raises(ShippingError):export_original(source,tmp_path/'wrong.exe')
    assert not list(tmp_path.glob('*.partial'))
