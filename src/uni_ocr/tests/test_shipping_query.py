from shipping_store import SCHEMA_VERSION
from dataclasses import asdict,replace
from datetime import date
from contextlib import closing
import json,sqlite3
import pytest
from shipping_store import Shipment,Item,ShippingStore,ShippingError
from shipping_query import Inquiry,fetch,period_range,SORTS,DATE_BASES
import delivery_storage as delivery
import jl_storage
from jl_dispatch import Confirmation

@pytest.fixture
def store(tmp_path):
    s=ShippingStore(tmp_path/'inquiry.sqlite3')
    yield s
    s.close()

def new(s,**kw):
    values=dict(customer='합성 거래처 10',shipping_company='jiwoo',loading_date='2026-11-09',loading_time='11:00',
                unloading_date='2026-11-10',arrival_request='09:00까지',items=[Item('합성 품목','2','박스')])
    values.update(kw);return s.save(Shipment(**values))

def receive(s,r):
    next(t for t in r.tasks if t.title=='배차 접수').state='done'
    return s.save(r)

def confirm(s,r,at=''):
    value=Confirmation(driver='가상 기사',vehicle='합성 차량 12가3456',phone='010-1234-5678',confirmed_fare='123000',confirmed_at=at)
    jl_storage.save_confirmation(s,r,value,0);return value

def ids(s,**kw):return [r['id'] for r in fetch(s,Inquiry(**kw))['rows']]

def test_views_keep_independent_states_including_completed_cancelled_and_visits(store):
    waiting=new(store);received=receive(store,new(store,dispatch_method='gosok'))
    confirmed=receive(store,new(store));confirm(store,confirmed)
    visit=new(store,shipment_type='visit',visit_date='2026-11-09',visit_start='10:00')
    cancelled=new(store,status='cancelled',cancel_reason='합성 취소')
    completed=new(store,status='completed')
    delivery.set_completed(store,confirmed,True,0);delivery.set_completed(store,visit,True,0)
    assert set(ids(store,view='waiting'))=={waiting.id,cancelled.id,completed.id}
    assert ids(store,view='received')==[received.id]
    assert ids(store,view='confirmed')==[confirmed.id]
    assert set(ids(store,view='delivered'))=={confirmed.id,visit.id}
    assert len(ids(store))==6
    store.set_trashed(waiting.id,waiting.version,True)
    assert waiting.id not in ids(store) and waiting.id not in ids(store,view='waiting')
    store.set_trashed(waiting.id,store.get(waiting.id).version,False);assert waiting.id in ids(store)

@pytest.mark.parametrize('query',['합성 거래처 10','합성 품목','수신 합성','상차 합성','하차 합성','가상 기사','12가3456','010-1234-5678'])
def test_search_combines_filters_and_confirmation_contacts(store,query):
    r=receive(store,new(store,recipient='수신 합성',loading_place='상차 합성',unloading_place='하차 합성',dispatch_method='jl'))
    confirm(store,r)
    assert ids(store,query=query,company='jiwoo',method='jl',shipment_type='general',status='active')==[r.id]
    assert ids(store,query=query,company='hyundai')==[]
    assert ids(store,query=r.id)==[r.id]

@pytest.mark.parametrize('query', ["%' OR 1=1 --",'%','_',"'",'not present'])
def test_search_is_literal_and_does_not_inject_or_expand_wildcards(store,query):
    new(store);assert ids(store,query=query)==[]

def test_unassigned_company_is_queryable_without_overwriting_legacy_values(store):
    r=new(store)
    store.connection.execute("UPDATE shipments SET shipping_company='' WHERE id=?",(r.id,));store.connection.commit()
    assert ids(store,company='')==[r.id];assert store.get(r.id).shipping_company==''

def test_na_and_visit_excluded_from_waiting_but_queryable_as_not_required(store):
    r=new(store);next(t for t in r.tasks if t.title=='배차 접수').state='na';r=store.save(r)
    v=new(store,shipment_type='visit')
    assert ids(store,view='waiting')==[]
    assert set(ids(store,method='na'))=={r.id,v.id}
    assert set(ids(store,method='unknown'))=={r.id,v.id}

def test_confirmation_presence_is_authoritative_and_invalid_fields_are_warning(store):
    r=receive(store,new(store));value=confirm(store,r)
    data=asdict(value);data['driver']=''
    store.connection.execute('UPDATE jl_confirmations SET payload_json=? WHERE shipment_id=?',(json.dumps(data),r.id));store.connection.commit()
    result=fetch(store,Inquiry(view='confirmed'))
    assert result['count']==1 and '정보 확인 필요' in result['rows'][0]['confirmation_warning']
    assert not ids(store,view='received')

def test_confirmation_date_uses_explicit_then_original_event_not_later_edit(store):
    r=receive(store,new(store));value=confirm(store,r)
    store.connection.execute("UPDATE jl_events SET at='2026-11-01T09:00:00+09:00' WHERE shipment_id=?",(r.id,));store.connection.commit()
    value.driver='수정 기사';jl_storage.save_confirmation(store,r,value,1)
    assert ids(store,date_basis='confirmed',start='2026-11-01',end='2026-11-01')==[r.id]
    value.confirmed_at='2026-11-02T10:00:00';jl_storage.save_confirmation(store,r,value,2)
    assert ids(store,date_basis='confirmed',start='2026-11-02',end='2026-11-02')==[r.id]
    assert ids(store,date_basis='confirmed',start='2026-11-01',end='2026-11-01')==[]

@pytest.mark.parametrize('basis',list(DATE_BASES))
def test_all_date_bases_and_missing_dates_remain_uninvented(store,basis):
    r=receive(store,new(store,shipment_type='general',visit_date='2026-11-11'))
    confirm(store,r,'2026-11-12T13:00:00');delivery.set_completed(store,r,True,0)
    today=date.today().isoformat()
    day={'loading':'2026-11-09','unloading':'2026-11-10','visit':'2026-11-11','confirmed':'2026-11-12'}.get(basis,today)
    assert ids(store,date_basis=basis,start=day,end=day)==[r.id]
    unknown=new(store,loading_date='',loading_time='',unloading_date='',visit_date='')
    if basis not in ('registered',):assert unknown.id not in ids(store,date_basis=basis,start=day,end=day)
    assert unknown.id in ids(store)

@pytest.mark.parametrize('sort',list(SORTS))
def test_sorting_is_stable_unknown_last_and_read_only(store,sort):
    a=new(store);b=new(store);unknown=new(store,loading_date='',loading_time='',unloading_date='')
    before=[asdict(store.get(r.id)) for r in (a,b,unknown)]
    first=ids(store,sort=sort);assert ids(store,sort=sort)==first
    if sort in ('scheduled','loading','arrival'):assert first[-1]==unknown.id
    assert [asdict(store.get(r.id)) for r in (a,b,unknown)]==before
    assert not store.connection.in_transaction

def test_paging_counts_shipments_not_items_and_clamps_after_removal(store):
    records=[new(store,items=[Item('one'),Item('two')]) for _ in range(23)]
    pages=[fetch(store,Inquiry(page=n,page_size=10)) for n in range(3)]
    assert [p['count'] for p in pages]==[23]*3 and [len(p['rows']) for p in pages]==[10,10,3]
    assert len({r['id'] for p in pages for r in p['rows']})==23
    assert fetch(store,Inquiry(page=99,page_size=10))['page']==2

def test_delivery_manual_reversal_history_conflict_and_reopen_preserve_shipment(store):
    r=new(store);before=asdict(r)
    assert delivery.read(store,r.id)=={'completed_at':'','revision':0}
    marked=delivery.set_completed(store,r,True,0);assert marked['completed_at']
    assert asdict(store.get(r.id))==before
    assert delivery.set_completed(store,r,True,1)==marked
    with pytest.raises(ShippingError,match='변경'):delivery.set_completed(store,r,False,0)
    reverted=delivery.set_completed(store,r,False,1);assert reverted=={'completed_at':'','revision':2}
    history=store.history(r.id);assert {e['action'] for e in history}>={'배송 완료 확인','배송 완료 해제'}
    path=store.path;store.close();other=ShippingStore(path)
    try:assert delivery.read(other,r.id)==reverted and asdict(other.get(r.id))==before
    finally:other.close()

def test_delivery_failure_rolls_back_and_trash_is_protected(store):
    r=new(store);store.set_trashed(r.id,r.version,True)
    with pytest.raises(ShippingError):delivery.set_completed(store,r,True,0)
    assert delivery.read(store,r.id)['revision']==0
    store.set_trashed(r.id,store.get(r.id).version,False);r=store.get(r.id)
    store.connection.execute("CREATE TRIGGER fail_delivery BEFORE INSERT ON delivery_events BEGIN SELECT RAISE(ABORT,'synthetic');END");store.connection.commit()
    with pytest.raises(ShippingError):delivery.set_completed(store,r,True,0)
    assert delivery.read(store,r.id)['revision']==0

def test_v5_migration_backup_and_restore_leave_old_records_and_proofs_unchanged(tmp_path):
    from test_proof_storage import file
    import proof_storage
    path=tmp_path/'old5.sqlite3';s=ShippingStore(path);r=new(s);proof_storage.add(s,r,'statement',[file()]);before=asdict(s.get(r.id))
    from qa_company import remove_reference_profile_for_legacy
    remove_reference_profile_for_legacy(s.connection)
    for table in ('delivery_events','delivery_state','delivery_meta'):s.connection.execute('DROP TABLE '+table)
    from qa_company import remove_reference_profile_for_legacy
    remove_reference_profile_for_legacy(s.connection)
    s.connection.execute('PRAGMA user_version=5');s.connection.commit();s.close()
    with closing(sqlite3.connect(path)) as c:original_dump=list(c.iterdump())
    upgraded=ShippingStore(path,upgrade=True)
    try:
        backup=upgraded.migration_backup;assert backup
        with closing(sqlite3.connect(backup)) as c:assert list(c.iterdump())==original_dump and c.execute('PRAGMA user_version').fetchone()[0]==5
        assert upgraded.connection.execute('PRAGMA user_version').fetchone()[0]==SCHEMA_VERSION
        assert asdict(upgraded.get(r.id))==before and len(proof_storage.listing(upgraded,r.id))==1
        assert not delivery.read(upgraded,r.id)['completed_at']
        delivery.set_completed(upgraded,r,True,0);upgraded.restore(backup)
        assert asdict(upgraded.get(r.id))==before and not delivery.read(upgraded,r.id)['completed_at']
        assert len(proof_storage.listing(upgraded,r.id))==1
    finally:upgraded.close()

@pytest.mark.parametrize('period,expected', [('today',('2026-11-08','2026-11-08')),('week',('2026-11-02','2026-11-08')),
    ('month',('2026-11-01','2026-11-30')),('last_month',('2026-10-01','2026-10-31')),('all',('',''))])
def test_periods(period,expected):assert period_range(period,date(2026,11,8))==expected

@pytest.mark.parametrize('spec',[Inquiry(start='2026-02-30'),Inquiry(start='2026-11-09',end='2026-11-01'),Inquiry(sort='bad'),Inquiry(page=-1),Inquiry(page_size=1000)])
def test_invalid_filters_fail_closed(store,spec):
    with pytest.raises(ShippingError):fetch(store,spec)

def test_year_review_dates_stay_outside_period_until_manually_corrected(store):
    from request_classification import classify
    from request_storage import RegistrationEvidence
    from test_request_document import packet
    source=packet(['거래처: 합성 업체','상차일: 1/2'])
    source=replace(source,engine={**source.engine,'year_reference_date':'2026-12-30'})
    draft=classify(source);draft.record.shipping_company='jiwoo'
    saved=store.register_request(draft.record,RegistrationEvidence(source,draft.evidence()),automatic=True)
    original=store.request_evidence(saved.id)
    assert ids(store)==[saved.id] and not ids(store,start='2026-01-01',end='2027-12-31')
    saved.loading_date='2027-01-02';store.save(saved)
    assert ids(store,start='2027-01-02',end='2027-01-02')==[saved.id]
    assert store.request_evidence(saved.id)==original

def test_selected_calendar_day_compatibility_query_is_read_only(store):
    r=new(store);before=list(store.connection.iterdump())
    assert ids(store,scope='day',day='2026-11-09')==[r.id]
    assert not store.connection.in_transaction and list(store.connection.iterdump())==before

@pytest.mark.parametrize('failure',['backup','ddl'])
def test_failed_v6_migration_preserves_v5_exact_contents(tmp_path,monkeypatch,failure):
    path=tmp_path/'old5.sqlite3';s=ShippingStore(path);new(s)
    for table in ('delivery_events','delivery_state','delivery_meta'):s.connection.execute('DROP TABLE '+table)
    from qa_company import remove_reference_profile_for_legacy
    remove_reference_profile_for_legacy(s.connection)
    s.connection.execute('PRAGMA user_version=5');s.connection.commit();s.close()
    with closing(sqlite3.connect(path)) as c:before=list(c.iterdump())
    if failure=='backup':
        def fail(*args):raise ShippingError('합성 백업 실패')
        monkeypatch.setattr(ShippingStore,'backup',fail)
    else:
        original=delivery.create_extension
        def fail(c):original(c);raise sqlite3.OperationalError('synthetic DDL failure')
        monkeypatch.setattr(delivery,'create_extension',fail)
    with pytest.raises(ShippingError):ShippingStore(path)
    with closing(sqlite3.connect(path)) as c:assert list(c.iterdump())==before and c.execute('PRAGMA user_version').fetchone()[0]==5
