from qa_company import synthetic_company
from dataclasses import asdict
import pytest
from shipping_store import ShippingStore,Shipment,ShippingError,Item
from request_classification import classify
from request_storage import RegistrationEvidence
from test_request_document import packet


@pytest.fixture
def store(tmp_path):
    store=ShippingStore(tmp_path/'synthetic.sqlite3')
    yield store
    store.close()

def test_trash_preserves_case_evidence_plan_tasks_and_restores_after_restart(store):
    source=packet(['거래처: 가상상사','상차일: 2030-06-04 09:00','하차일: 2030-06-05'])
    record=store.register_request(synthetic_company(classify(source).record),RegistrationEvidence(source,classify(source).evidence()),automatic=True)
    record.tasks[0].state='done';record=store.save(synthetic_company(record))
    plan=store.save_dispatch_plan(record.id,'2030-06-03','16:00',shipment_version=record.version)
    archive=store.request_evidence(record.id);tasks=asdict(record)['tasks'];items=asdict(record)['items']
    moved=store.set_trashed(record.id,record.version,True)
    assert not store.list() and not store.list(on_date='2030-06-03') and not store.pending_intake_count()
    assert store.request_evidence(record.id)==archive and store.dispatch_plan(record.id)==plan
    assert asdict(store.get(record.id))['tasks']==tasks and asdict(store.get(record.id))['items']==items
    assert len(store.trash_entries())==1 and list(store.path.parent.glob('before-trash-*.sqlite3'))
    path=store.path;store.close();store.__init__(path)
    assert not store.list() and store.trash_entries()[0]['id']==record.id
    restored=store.set_trashed(record.id,moved.version,False)
    assert len(store.list())==1 and not store.trash_entries() and store.pending_intake_count()==1
    assert restored.status==record.status and store.request_evidence(record.id)==archive
    assert store.list(on_date='2030-06-03')[0]['id']==record.id
    assert [h['action'] for h in store.history(record.id)][:2]==['휴지통에서 복원','휴지통으로 이동']

def test_stale_edit_and_dispatch_cannot_modify_trashed_case(store):
    record=store.save(synthetic_company(Shipment(customer='가상상사',loading_date='2030-06-04',loading_time='09:00')))
    moved=store.set_trashed(record.id,record.version,True)
    for r in (record,moved):
        with pytest.raises(ShippingError):store.save(synthetic_company(r))
    with pytest.raises(ShippingError):store.save_dispatch_plan(moved.id,'2030-06-03','16:00',shipment_version=moved.version)
    with pytest.raises(ShippingError):store.set_trashed(record.id,record.version,False)
    assert not store.dispatch_plan(record.id) and len(store.trash_entries())==1

@pytest.mark.parametrize('status,reason',[('active',''),('completed',''),('cancelled','가상 취소 사유')])
def test_trash_does_not_change_business_status_or_create_duplicate_records(store,status,reason):
    record=store.save(synthetic_company(Shipment(customer='가상상사',status=status,cancel_reason=reason,items=[Item('합성품','1')])))
    a=store.set_trashed(record.id,record.version,True)
    assert store.set_trashed(record.id,a.version,True)==a
    b=store.set_trashed(record.id,a.version,False)
    assert b.status==status and b.cancel_reason==reason and len(store.list())==1

def test_backup_restore_includes_trash_state_and_never_initializes_on_read(store,tmp_path):
    record=store.save(synthetic_company(Shipment(customer='가상상사')))
    assert store.trash_entries()==[]
    assert not store.connection.execute("SELECT name FROM sqlite_master WHERE name='shipment_trash'").fetchone()
    moved=store.set_trashed(record.id,record.version,True);backup=tmp_path/'backup.sqlite3';store.backup(backup)
    store.set_trashed(record.id,moved.version,False);store.restore(backup)
    assert not store.list() and len(store.trash_entries())==1

def test_failed_first_trash_write_rolls_back_extension_and_record(store):
    record=store.save(synthetic_company(Shipment(customer='가상상사')));before=asdict(record)
    store.connection.execute("CREATE TRIGGER fail_trash BEFORE UPDATE ON shipments BEGIN SELECT RAISE(ABORT,'synthetic failure'); END")
    with pytest.raises(ShippingError):store.set_trashed(record.id,record.version,True)
    assert asdict(store.get(record.id))==before and len(store.list())==1
    assert not store.connection.execute("SELECT name FROM sqlite_master WHERE name='shipment_trash'").fetchone()

def test_incomplete_trash_schema_fails_closed_without_reset(store):
    store.connection.execute('CREATE TABLE shipment_trash_meta (version INTEGER NOT NULL)');store.connection.commit()
    with pytest.raises(ShippingError):store.list()

def test_pending_titles_preserve_custom_order_and_exclude_done_and_na(store):
    r=Shipment(customer='가상상사');r.tasks[1].state='done';r.tasks[2].state='na';r.tasks[3].excluded=True
    r=store.save(synthetic_company(r));row=store.list()[0]
    assert row['pending_titles']==[t.title for t in r.tasks if t.state=='pending' and not t.excluded]
    assert row['pending_count']==len(row['pending_titles'])
