from contextlib import closing
from dataclasses import asdict
from io import BytesIO
import hashlib
import sqlite3
from uuid import uuid4
import pytest
from PIL import Image
from uniocr import Word
from uni_data import Database, Shipment, Item, ShippingError, MigrationRequired
from uni_data.sqlite import connect, inspect
from uni_data.evidence import PageEvidence, SourceEvidence, RequestPacket
from uni_data.classification_contracts import Classification
from uni_data.request_storage import RegistrationEvidence
from uni_data.proof_files import ProofFile
from uni_data.shipping_query import Inquiry


def shipment(**values):
    return Shipment(customer='합성 거래처', shipping_company='jiwoo', **values)


def png():
    output = BytesIO()
    Image.new('RGB', (160, 100), 'white').save(output, format='PNG')
    return output.getvalue()


def evidence(record):
    data = png()
    original = Word('1O', ((1., 2.), (25., 2.), (25., 20.), (1., 20.)), 0, 0, .9)
    current = Word('10', original.polygon, 0, 0, .95)
    page = PageEvidence(0, 160, 100, 0, data, (current,), (original,))
    source = SourceEvidence(uuid4().hex, '합성.png', 'image/png', data,
                            hashlib.sha256(data).hexdigest(), (page,))
    packet = RequestPacket((source,), {'engine': 'synthetic', 'offline': True})
    return RegistrationEvidence(packet, Classification(record, {}, []).evidence())


@pytest.fixture
def db(tmp_path):
    with Database(tmp_path / 'synthetic.db', create=True) as database:
        yield database


def test_explicit_creation_lifecycle_and_closed_access(tmp_path):
    path = tmp_path / 'nested' / 'synthetic.db'
    with pytest.raises(ShippingError):
        Database(path)
    assert not path.parent.exists()
    with Database(path, create=True) as db:
        record = db.save(shipment(items=[Item('품목', '2박스+낱개3', '박스', '규격', '원문 비고')], memo='메모'))
        assert db.metadata().version ==11
        assert not hasattr(db, 'connection')
    with pytest.raises(ShippingError):
        db.get(record.id)
    with Database(path) as reopened:
        assert asdict(reopened.get(record.id)) == asdict(record)


def test_optimistic_conflict_rollback_keeps_history(db):
    first = db.save(shipment())
    stale = db.get(first.id)
    first.memo = '새 값'
    db.save(first)
    before = db.history(first.id)
    with pytest.raises(ShippingError):
        db.save(stale)
    assert db.get(first.id).memo == '새 값' and db.history(first.id) == before


def test_document_archive_roundtrips_without_ocr_and_survives_edit_reopen(db):
    record = shipment(items=[Item('품목', '1O', '박스')])
    ev = evidence(record)
    saved = db.register_request(record, ev, automatic=True)
    archive = db.request_evidence(saved.id)
    assert archive['packet'] == ev.packet
    assert archive['packet'].sources[0].pages[0].original_words[0].text == '1O'
    assert db.pending_intake_count() == 1
    saved.memo = '검수'
    saved = db.review_request(saved)
    assert db.pending_intake_count() == 0 and db.request_evidence(saved.id) == archive
    db.close()
    with Database(db.path) as reopened:
        assert reopened.request_evidence(saved.id) == archive


def test_batch_registration_is_atomic(db):
    good, bad = shipment(), shipment()
    bad.shipping_company = ''
    with pytest.raises(ShippingError):
        db.register_requests(((good, evidence(good)), (bad, evidence(bad))))
    assert db.list() == [] and db.pending_intake_count() == 0


def test_atomic_archive_failure_rolls_back_both_record_and_blobs(db, monkeypatch):
    from uni_data import request_storage
    original = request_storage.append_evidence
    def fail(*args):
        original(*args)
        raise ShippingError('합성 실패')
    monkeypatch.setattr(request_storage, 'append_evidence', fail)
    record = shipment()
    with pytest.raises(ShippingError):
        db.register_request(record, evidence(record))
    assert not db.list() and not db.has_request(record.id)


def test_trash_restore_date_dedup_search_and_registration_order(db):
    first = db.save(shipment(request_date='2026-11-10', loading_date='2026-11-10', unloading_date='2026-11-10'))
    second = db.save(shipment(memo='검색 전용'))
    assert [r['id'] for r in db.list(on_date='2026-11-10')] == [first.id]
    assert [r['id'] for r in db.list(query='검색 전용')] == [second.id]
    db.set_trashed(first.id, first.version, True)
    assert len(db.list()) == 1 and db.trash_entries()
    db.set_trashed(first.id, db.get(first.id).version, False)
    assert len(db.list()) == 2 and not db.trash_entries()
    assert db.query(Inquiry(sort='oldest'))['rows'][0]['id'] == first.id


def test_dictionary_and_dispatch_plan(db):
    row = db.approve_dictionary('label', '합성 고객', 'customer')
    assert db.dictionary_entries()
    db.delete_dictionary(row.id, row.revision)
    assert not db.dictionary_entries()
    saved = db.save(shipment())
    plan = db.save_dispatch_plan(saved.id, '2026-11-09', '16:00', shipment_version=saved.version)
    assert db.dispatch_plan(saved.id) == plan and db.dispatch_history(saved.id)


def test_proofs_completion_guard_delivery_and_original_bytes(db):
    record = db.save(shipment())
    record.tasks[3].state = 'done'
    with pytest.raises(ShippingError):
        db.save(record)
    record = db.get(record.id)
    data = png()
    file = ProofFile('합성.png', 'image/png', data, hashlib.sha256(data).hexdigest())
    db.add_proofs(record, 'delivery_receipt', [file])
    proof = db.proofs(record.id)[0]
    assert db.proof(record.id, proof['id']).data == data
    record.tasks[3].state = 'done'
    record = db.save(record)
    at = record.tasks[3].completed_at
    db.set_delivery_completed(record, True, 0)
    assert db.delivery(record.id)['completed_at'] and db.get(record.id).tasks[3].completed_at == at
    db.close()
    with Database(db.path) as reopened:
        assert reopened.proof(record.id, proof['id']).data == data
        assert reopened.delivery(record.id)['revision'] == 1


def test_proof_trash_restore_and_stale_revision(db):
    record = db.save(shipment())
    data = png()
    file = ProofFile('test.png', 'image/png', data, hashlib.sha256(data).hexdigest())
    identifier, = db.add_proofs(record, 'statement', [file])
    db.set_proof_trashed(record, identifier, 1)
    assert db.proofs(record.id) == [] and len(db.proofs(record.id, deleted=True)) == 1
    with pytest.raises(ShippingError):
        db.set_proof_trashed(record, identifier, 1, restore=True)
    db.set_proof_trashed(record, identifier, 2, restore=True)
    assert db.proofs(record.id)[0]['revision'] == 3
    assert db.proof(record.id, identifier).data == data


def test_jl_draft_copy_confirmation_and_reopen(db):
    from uni_data.jl_dispatch import seed, text, Confirmation
    record = db.save(shipment(dispatch_method='jl', loading_place='충북 음성군 대소읍 합성로 1',
                              unloading_place='경기 가상시 합성로 2', loading_date='2026-11-10',
                              loading_time='11:00', special='합성 취급 주의', items=[Item('종이컵', '40', '박스')]))
    draft = seed(record)
    draft.destination_phone = '010-1234-5678'
    draft.reference_fare, draft.payment, draft.vehicle = '150,000원', '착불', '5톤 윙'
    draft.body = text(draft, record.shipping_company)
    record, revision = db.save_dispatch_draft(record, draft, 0)
    assert db.dispatch_draft(record.id) == (draft, revision)
    assert record.tasks[2].state == 'pending'
    # Caller records a successful clipboard receipt, not an attempted write/send.
    record, revision = db.record_dispatch_copy(record, draft, revision)
    assert record.tasks[2].state == 'done'
    value = Confirmation('가상 기사', '가상 5톤', '010-1234-5678', '170000', '선불', '메모')
    assert db.save_dispatch_confirmation(record, value, 0) == 1
    assert db.dispatch_confirmation(record.id) == (value, 1)
    assert not db.delivery(record.id)['completed_at'] and db.dispatch_events(record.id)
    db.close()
    with Database(db.path) as reopened:
        assert reopened.dispatch_confirmation(record.id) == (value, 1)


def test_locked_save_preserves_previous_record(db):
    record = db.save(shipment())
    with closing(connect(db.path)) as other:
        other.execute('BEGIN IMMEDIATE')
        record.memo = 'must roll back'
        with pytest.raises(ShippingError):
            db.save(record)
        other.rollback()
    assert db.get(record.id).memo == '' and len(db.history(record.id)) == 1


def test_visit_policy_still_preserves_dispatch_snapshot(db):
    record = db.save(shipment())
    record.tasks[2].state = 'done'
    record = db.save(record)
    at = record.tasks[2].completed_at
    record.shipment_type = 'visit'
    record.visit_date = '2026-11-10'
    record = db.save(record)
    assert record.tasks[2].state == 'na' and record.visit_dispatch_snapshot
    assert len(db.list(on_date='2026-11-10')) == 1
    record.shipment_type = 'general'
    record = db.save(record)
    assert record.tasks[2].state == 'done' and record.tasks[2].completed_at == at


def test_backup_restore_keeps_recovery_and_rejects_overwrite(db, tmp_path):
    record = db.save(shipment())
    target = db.backup(tmp_path / 'backup.db')
    before = target.read_bytes()
    with pytest.raises(ShippingError):
        db.backup(target)
    assert target.read_bytes() == before
    record.memo = '復元前'
    db.save(record)
    recovery = db.restore(target)
    assert not db.get(record.id).memo
    with Database(recovery) as old:
        assert old.get(record.id).memo == '復元前'


def legacy_v4(path):
    with Database(path, create=True) as db:
        db.save(shipment())
    with closing(connect(path)) as c:
        from conftest import remove_reference_extension
        remove_reference_extension(c)
        for name, in c.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall():
            if name.startswith(('proof_', 'delivery_')):
                c.execute('DROP TABLE ' + name)
        c.execute('PRAGMA user_version=4')
        c.commit()


def test_v4_requires_explicit_upgrade_and_keeps_backup(tmp_path):
    path = tmp_path / 'v4.db'
    legacy_v4(path)
    before = path.read_bytes()
    with pytest.raises(MigrationRequired) as exc:
        Database(path)
    assert exc.value.version == 4 and path.read_bytes() == before
    with Database(path, upgrade=True) as db:
        assert db.metadata().version ==11 and len(db.list()) == 1
        assert inspect(db.migration_backup).version == 4


def test_failed_upgrade_rolls_back_original_tables(tmp_path, monkeypatch):
    from uni_data import shipping_store
    path = tmp_path / 'v4.db'
    legacy_v4(path)
    with closing(connect(path, readonly=True)) as c:
        before = list(c.iterdump())
    def fail(connection):
        raise ShippingError('합성 업그레이드 실패')
    monkeypatch.setattr(shipping_store, '_upgrade_delivery_tables', fail)
    with pytest.raises(ShippingError):
        Database(path, upgrade=True)
    with closing(connect(path, readonly=True)) as c:
        assert list(c.iterdump()) == before
    assert inspect(path).version == 4


@pytest.mark.parametrize('kind', ['foreign', 'future', 'corrupt', 'incomplete'])
def test_invalid_files_are_rejected_unchanged(tmp_path, kind):
    path = tmp_path / 'test.db'
    with Database(path, create=True):
        pass
    if kind == 'corrupt':
        path.write_bytes(b'not sqlite')
    else:
        with closing(connect(path)) as c:
            c.execute({'foreign': 'PRAGMA application_id=999', 'future': 'PRAGMA user_version=999',
                       'incomplete': 'DROP TABLE items'}[kind])
            c.commit()
    before = path.read_bytes()
    with pytest.raises(ShippingError):
        Database(path, upgrade=True)
    assert path.read_bytes() == before
