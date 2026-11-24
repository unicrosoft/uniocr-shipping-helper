from dataclasses import replace,asdict
from io import BytesIO
import hashlib,sqlite3
import pytest
from PIL import Image
from shipping_store import Shipment,ShippingStore,ShippingError
from proof_files import ProofFile,load as load_file,export,validate
import proof_storage as proof


def file(color='white',name='합성 증빙.png'):
    out=BytesIO();Image.new('RGB',(60,40),color).save(out,format='PNG');data=out.getvalue()
    return ProofFile(name,'image/png',data,hashlib.sha256(data).hexdigest())


def record(store):return store.save(Shipment(customer='가상 증빙 출고',shipping_company='jiwoo'))
def task(r,title):return next(t for t in r.tasks if t.title==title)


@pytest.fixture
def store(tmp_path):
    s=ShippingStore(tmp_path/'synthetic.sqlite3')
    yield s
    s.close()


@pytest.mark.parametrize('kind',['receipt','delivery_receipt','statement'])
def test_receipt_requires_an_actual_owned_document_and_then_completes(store,kind):
    r=record(store);task(r,'영수증 처리').state='done'
    with pytest.raises(ShippingError,match='첨부'):store.save(r)
    assert task(store.get(r.id),'영수증 처리').state=='pending'
    f=file();ids=proof.add(store,r,kind,[f]);assert proof.load(store,r.id,ids[0])==f
    saved=store.save(r);assert task(saved,'영수증 처리').completed_at


def test_pallet_is_manual_unknown_and_jl_draft_is_not_automatic_evidence(store):
    from jl_dispatch import seed
    import jl_storage
    r=record(store);r.dispatch_method='jl';r=store.save(r)
    draft=seed(r);draft.pallet_kind='AJ';draft.pallet_quantity='8';jl_storage.save_draft(store,r,draft,0)
    assert proof.context(store,r)['pallet']=='unknown'
    task(r,'전표 마감').state='done'
    with pytest.raises(ShippingError,match='직접 선택'):store.save(r)


def test_pallet_no_needs_no_slip_but_yes_requires_separate_slip(store):
    r=record(store);proof.set_pallet(store,r,'no',0);task(r,'전표 마감').state='done';r=store.save(r)
    task(r,'전표 마감').state='pending';r=store.save(r)
    proof.set_pallet(store,r,'yes',1);task(r,'전표 마감').state='done'
    proof.add(store,r,'statement',[file()])
    with pytest.raises(ShippingError,match='전표를'):store.save(r)
    proof.add(store,r,'pallet_slip',[file('yellow')]);r=store.save(r)
    assert task(r,'전표 마감').state=='done' and task(r,'영수증 처리').state=='pending'


def test_slip_cannot_substitute_for_receipt(store):
    r=record(store);proof.add(store,r,'pallet_slip',[file()]);task(r,'영수증 처리').state='done'
    with pytest.raises(ShippingError,match='영수증'):store.save(r)


def test_attachment_alone_never_marks_complete_and_duplicate_never_restores_silently(store):
    r=record(store);f=file();identifier=proof.add(store,r,'receipt',[f])[0]
    assert task(store.get(r.id),'영수증 처리').state=='pending'
    with pytest.raises(ShippingError,match='이미'):proof.add(store,r,'receipt',[f])
    proof.trash(store,r,identifier,1)
    assert not proof.listing(store,r.id) and proof.load(store,r.id,identifier)==f
    with pytest.raises(ShippingError,match='복원'):proof.add(store,r,'receipt',[f])
    proof.trash(store,r,identifier,2,restore=True)
    assert proof.context(store,r)['receipt']==1 and proof.load(store,r.id,identifier)==f


def test_last_required_completed_proof_cannot_be_removed_until_task_reopened(store):
    r=record(store);identifier=proof.add(store,r,'receipt',[file()])[0]
    task(r,'영수증 처리').state='done';r=store.save(r);completed=task(r,'영수증 처리').completed_at
    with pytest.raises(ShippingError,match='마지막'):proof.trash(store,r,identifier,1)
    assert task(store.get(r.id),'영수증 처리').completed_at==completed
    task(r,'영수증 처리').state='pending';r=store.save(r);proof.trash(store,r,identifier,1)
    task(r,'영수증 처리').state='done'
    with pytest.raises(ShippingError,match='첨부'):store.save(r)


def test_second_proof_allows_removal_of_one_required_document(store):
    r=record(store);ids=proof.add(store,r,'receipt',[file(),file('blue')]);task(r,'영수증 처리').state='done';r=store.save(r)
    proof.trash(store,r,ids[0],1)
    assert proof.context(store,r)['receipt']==1 and task(store.get(r.id),'영수증 처리').state=='done'


def test_renaming_or_excluding_then_restoring_task_cannot_bypass_proof(store):
    r=record(store);t=task(r,'영수증 처리');t.title='이름을 바꾼 증빙 업무';r=store.save(r)
    t=next(t for t in r.tasks if t.title=='이름을 바꾼 증빙 업무');t.state='done'
    with pytest.raises(ShippingError,match='첨부'):store.save(r)
    t.excluded=True;r=store.save(r);next(t for t in r.tasks if t.title=='이름을 바꾼 증빙 업무').excluded=False
    with pytest.raises(ShippingError,match='첨부'):store.save(r)


def test_stale_record_and_proof_revision_are_rejected(store):
    r=record(store);identifier=proof.add(store,r,'receipt',[file()])[0]
    r.memo='새 메모';saved=store.save(r)
    with pytest.raises(ShippingError,match='변경'):proof.add(store,r,'receipt',[file('red')])
    with pytest.raises(ShippingError,match='목록'):proof.trash(store,saved,identifier,99)
    proof.set_pallet(store,saved,'yes',0)
    with pytest.raises(ShippingError,match='다른 창'):proof.set_pallet(store,saved,'no',0)


def test_bulk_add_and_event_failure_are_atomic(store):
    r=record(store);before=store.get(r.id)
    with pytest.raises(ShippingError):proof.add(store,r,'receipt',[file(),replace(file(),sha256='invalid')])
    assert not proof.listing(store,r.id)
    store.connection.execute("CREATE TRIGGER reject_proof BEFORE INSERT ON proof_events BEGIN SELECT RAISE(ABORT,'synthetic failure'); END")
    with pytest.raises(ShippingError):proof.add(store,r,'receipt',[file()])
    assert not proof.listing(store,r.id) and store.get(r.id)==before


@pytest.mark.parametrize('name',['../bad.png','C:\\bad.png','a/b.png','a:b.png','bad\x00.png'])
def test_untrusted_filenames_are_rejected(name):
    with pytest.raises(ShippingError):validate(replace(file(),name=name))


def test_content_hash_and_actual_format_are_checked(store):
    r=record(store);f=file()
    with pytest.raises(ShippingError):proof.add(store,r,'receipt',[replace(f,media_type='application/pdf')])
    with pytest.raises(ShippingError):proof.add(store,r,'receipt',[replace(f,name='bad.pdf')])
    identifier=proof.add(store,r,'receipt',[f])[0]
    store.connection.execute('UPDATE proof_files SET original=? WHERE id=?',(b'corrupt',identifier));store.connection.commit()
    task(r,'영수증 처리').state='done'
    with pytest.raises(ShippingError):store.save(r)
    assert task(store.get(r.id),'영수증 처리').state=='pending'


def test_export_is_exact_and_never_overwrites_existing_files(tmp_path):
    f=file();path=tmp_path/'new.png';export(f,path);assert path.read_bytes()==f.data
    with pytest.raises(ShippingError,match='덮어쓰지'):export(file('blue'),path)
    assert path.read_bytes()==f.data
    path.write_bytes(b'not an image')
    with pytest.raises(ShippingError):load_file(path)


def test_backup_restore_and_reopen_include_originals_deleted_files_and_history(store,tmp_path):
    r=record(store);ids=proof.add(store,r,'receipt',[file(),file('blue')]);proof.trash(store,r,ids[1],1)
    proof.set_pallet(store,r,'no',0);backup=store.backup(tmp_path/'backup.sqlite3')
    before=proof.history_text(store,r.id);proof.add(store,r,'receipt',[file('red')]);store.restore(backup)
    assert len(proof.listing(store,r.id,deleted=True))==2 and proof.context(store,r)['pallet']=='no'
    assert proof.history_text(store,r.id)==before and proof.load(store,r.id,ids[0])==file()
    assert proof.load(store,r.id,ids[1])==file('blue')


def test_legacy_migration_backs_up_and_keeps_prior_completion_exactly(tmp_path):
    path=tmp_path/'legacy.sqlite3';s=ShippingStore(path);r=record(s)
    s.connection.execute("UPDATE tasks SET state='done',completed_at='2026-11-01T10:00:00+09:00' WHERE shipment_id=? AND title='영수증 처리'",(r.id,))
    for table in ('proof_tasks','proof_events','proof_files','proof_pallets','proof_meta'):s.connection.execute('DROP TABLE '+table)
    from qa_company import remove_reference_profile_for_legacy
    remove_reference_profile_for_legacy(s.connection)
    s.connection.execute('PRAGMA user_version=4');s.connection.commit();s.close()
    with sqlite3.connect(path) as c:before=list(c.iterdump())
    s=ShippingStore(path,upgrade=True)
    try:
        with sqlite3.connect(s.migration_backup) as c:
            assert list(c.iterdump())==before and c.execute('PRAGMA user_version').fetchone()[0]==4
        r=s.get(r.id);original=task(r,'영수증 처리').completed_at;r.memo='추가 메모';r=s.save(r)
        assert task(r,'영수증 처리').state=='done' and task(r,'영수증 처리').completed_at==original
        assert proof.context(s,r)['pallet']=='unknown' and not proof.listing(s,r.id)
        task(r,'영수증 처리').state='pending';r=s.save(r);task(r,'영수증 처리').state='done'
        with pytest.raises(ShippingError):s.save(r)
    finally:s.close()


@pytest.mark.parametrize('failure',['backup','ddl'])
def test_failed_v5_migration_keeps_original_v4_database(tmp_path,monkeypatch,failure):
    path=tmp_path/'old.sqlite3';s=ShippingStore(path);r=record(s)
    for table in ('proof_tasks','proof_events','proof_files','proof_pallets','proof_meta'):s.connection.execute('DROP TABLE '+table)
    from qa_company import remove_reference_profile_for_legacy
    remove_reference_profile_for_legacy(s.connection)
    s.connection.execute('PRAGMA user_version=4');s.connection.commit();s.close()
    with sqlite3.connect(path) as c:before=list(c.iterdump())
    if failure=='backup':
        def fail(*a):raise ShippingError('합성 백업 실패')
        monkeypatch.setattr(ShippingStore,'backup',fail)
    else:
        original=proof.create_extension
        def fail(c):original(c);raise sqlite3.OperationalError('synthetic DDL failure')
        monkeypatch.setattr(proof,'create_extension',fail)
    with pytest.raises(ShippingError):ShippingStore(path,upgrade=True)
    with sqlite3.connect(path) as c:assert list(c.iterdump())==before and c.execute('PRAGMA user_version').fetchone()[0]==4


def test_deleted_shipment_keeps_documents_and_restores_their_links(store):
    r=record(store);f=file();identifier=proof.add(store,r,'receipt',[f])[0]
    store.set_trashed(r.id,r.version,True)
    with pytest.raises(ShippingError):proof.add(store,r,'statement',[file('blue')])
    store.set_trashed(r.id,store.get(r.id).version,False)
    assert proof.load(store,r.id,identifier)==f and proof.context(store,store.get(r.id))['receipt']==1


@pytest.mark.parametrize('kind',['general','visit'])
def test_receipt_evidence_works_for_general_and_visit_shipments(store,kind):
    r=store.save(Shipment(customer='합성 증빙',shipping_company='jiwoo',shipment_type=kind,visit_date='2030-06-03' if kind=='visit' else ''))
    proof.add(store,r,'receipt',[file()]);task(r,'영수증 처리').state='done';r=store.save(r)
    assert task(r,'영수증 처리').state=='done'
    assert task(r,'배차 접수').state==('na' if kind=='visit' else 'pending')


@pytest.mark.parametrize('status',['completed','cancelled'])
def test_post_delivery_or_cancelled_case_can_receive_documents_without_status_changes(store,status):
    r=store.save(Shipment(customer='합성 후속 증빙',shipping_company='jiwoo',status=status,cancel_reason='합성 취소' if status=='cancelled' else ''))
    before=asdict(r);proof.add(store,r,'receipt',[file()])
    assert asdict(store.get(r.id))==before


@pytest.mark.parametrize('column,value',[('name',b'invalid'),('revision',0),('sha256','bad')])
def test_untrusted_metadata_is_rejected_as_a_safe_error(store,column,value):
    r=record(store);identifier=proof.add(store,r,'receipt',[file()])[0]
    store.connection.execute('UPDATE proof_files SET '+column+'=? WHERE id=?',(value,identifier));store.connection.commit()
    with pytest.raises(ShippingError,match='저장 정보'):proof.listing(store,r.id)
