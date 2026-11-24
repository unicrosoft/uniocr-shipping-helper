"""3.29 contracts with synthetic records, isolated databases and clipboard outcomes."""
from dataclasses import asdict,replace
from copy import deepcopy
import json,sqlite3
from contextlib import closing
import pytest
from shipping_store import Shipment,ShippingStore,ShippingError,Item
from jl_dispatch import Draft,Confirmation,seed,text,issues,copy_issues,amount,quantity,confirmation_issues
import jl_storage as storage


@pytest.fixture
def store(tmp_path):
    result=ShippingStore(tmp_path/'synthetic.sqlite3')
    yield result
    result.close()


def record(store,**changes):
    return store.save(Shipment(customer='가상 거래처',shipping_company='jiwoo',dispatch_method='jl',
        loading_place='충북 음성군 대소읍 합성로 1',unloading_place='경기 가상시 합성로 2',
        loading_date='2026-11-10',loading_time='11:00',special='원문\n수작업',items=[Item('종이컵','40','박스')],**changes))


def draft(record,**changes):
    result=seed(record)
    result.destination_phone='010-1234-5678';result.reference_fare='150,000원';result.payment='착불';result.vehicle='5톤 윙'
    for key,value in changes.items():setattr(result,key,value)
    result.body=text(result,record.shipping_company)
    return result


def task(record):return next(t for t in record.tasks if t.title=='배차 접수')


@pytest.mark.parametrize('value',('-1','1.5','1,00','금액','1e3','9'*100))
def test_invalid_fares_are_rejected(value):assert amount(value) is None


@pytest.mark.parametrize('value',('-1','0','수량','1+2'))
def test_invalid_quantities_are_not_invented(value):assert quantity(value) is None


def test_new_company_required_and_ocr_never_selects_company(store):
    with pytest.raises(ShippingError,match='출고 회사'):store.save(Shipment(customer='가상'))
    assert not store.list()
    from request_classification import classify
    from test_request_document import packet
    assert classify(packet(['출고 회사: (주)지우','거래처: 가상'])).record.shipping_company==''


@pytest.mark.parametrize('company',['jiwoo','hyundai'])
def test_companies_are_independent_of_method_and_survive_restart(store,company):
    value=store.save(Shipment(customer='가상',shipping_company=company,dispatch_method='gosok'))
    store.close();reopened=ShippingStore(store.path)
    assert reopened.get(value.id)==value;reopened.close()


def test_output_palettes_boxes_and_optional_company_have_no_example_defaults(store):
    r=record(store);d=draft(r,pallet_kind='아주파레트',pallet_specification='11A',pallet_quantity='8')
    assert '파레트 : AJ 8p 11a' in d.body and '박스 수 : 40box' in d.body
    assert '(주)지우' not in d.body and not copy_issues(d,r.shipping_company,r.dispatch_method)
    d.include_company=True;assert text(d,r.shipping_company).startswith('출고 회사 : (주)지우')
    assert '150,000원 *착불' in d.body and '원문\n수작업' in d.body
    empty=seed(Shipment());assert not empty.reference_fare and not empty.pallet_quantity and not empty.boxes


def test_validation_collects_all_missing_fields_and_checks_modified_body(store):
    r=record(store);missing=issues(Draft(),'','unknown')
    assert len(missing)>=12 and any('특이사항' in s for s in missing)
    d=draft(r);d.body=d.body.replace(r.loading_place,'다른 장소')
    assert any('본문' in s for s in copy_issues(d,r.shipping_company,r.dispatch_method))
    assert issues(draft(r,loading_date='2026-02-30'),r.shipping_company,r.dispatch_method)


def test_draft_save_and_copy_are_distinct_atomic_idempotent_and_preserve_original(store):
    r=record(store);before=asdict(r);d=draft(r)
    r,revision=storage.save_draft(store,r,d,0)
    assert task(store.get(r.id)).state=='pending' and asdict(r)==before
    copied,revision=storage.copied(store,r,d,revision)
    assert task(copied).state=='done' and task(copied).completed_at
    after=asdict(copied);events=storage.history(store,r.id);main_history=store.history(r.id)
    again,_=storage.copied(store,copied,d,revision)
    assert asdict(again)==after and storage.history(store,r.id)==events and store.history(r.id)==main_history
    after['tasks']=before['tasks'];after['version']=before['version'];after['updated_at']=before['updated_at']
    assert after==before
    assert any('전송·기사 배정 확인 아님' in row['action'] for row in main_history)


@pytest.mark.parametrize('method,shipment_type',[('gosok','general'),('unknown','general'),('jl','visit')])
def test_copy_excludes_gosok_unselected_and_visits(store,method,shipment_type):
    r=record(store);r.dispatch_method=method;r.shipment_type=shipment_type;r=store.save(r);d=draft(r)
    before=store.history(r.id)
    with pytest.raises(ShippingError):storage.copied(store,r,d,0)
    assert store.history(r.id)==before and storage.read(store,r.id)==(None,0)


def test_confirmed_fare_and_assignment_are_separate_from_reference_and_delivery(store):
    r=record(store);d=draft(r)
    with pytest.raises(ShippingError,match='접수'):storage.save_confirmation(store,r,Confirmation('기사','차량','010-1234-5678','170000'),0)
    r,revision=storage.copied(store,r,d,0);original=deepcopy(r)
    value=Confirmation('가상 기사','가상 5톤','010-1234-5678','170000','선불','메모')
    revision=storage.save_confirmation(store,r,value,0)
    assert store.get(r.id)==original and r.status=='active'
    value.phone='010-2345-6789';value.confirmed_fare='180,000원'
    storage.save_confirmation(store,r,value,revision)
    assert storage.read(store,r.id)[0].reference_fare=='150,000원'
    assert len([e for e in storage.history(store,r.id) if '배차 완료' in e['action']])==2
    assert store.connection.execute('SELECT confirmed_fare_won FROM jl_confirmations').fetchone()[0]==180000


def test_incomplete_confirmation_and_stale_revision_leave_previous_data(store):
    r=record(store);r,_=storage.copied(store,r,draft(r),0)
    with pytest.raises(ShippingError):storage.save_confirmation(store,r,Confirmation(),0)
    value=Confirmation('기사','차량','010-1234-5678','100000')
    storage.save_confirmation(store,r,value,0)
    with pytest.raises(ShippingError):storage.save_confirmation(store,r,replace(value,phone='bad'),1)
    with pytest.raises(ShippingError):storage.save_confirmation(store,r,replace(value,driver='수정'),0)
    assert storage.read(store,r.id,confirmation=True)[0]==value


def test_copy_transaction_failure_does_not_partially_complete_task(store):
    r=record(store);d=draft(r);before=list(store.connection.iterdump())
    store.connection.execute("CREATE TRIGGER reject_copy BEFORE INSERT ON jl_events WHEN NEW.action='제이엘 요청문 복사' BEGIN SELECT RAISE(ABORT,'synthetic failure'); END")
    with pytest.raises(ShippingError):storage.copied(store,r,d,0)
    assert task(store.get(r.id)).state=='pending' and storage.read(store,r.id)==(None,0)
    assert len(store.history(r.id))==1


def legacy3(path):
    store=ShippingStore(path);r=record(store);task(r).state='done';r=store.save(r)
    old=asdict(r);old.pop('shipping_company');old.pop('dispatch_method')
    for table in ('jl_events','jl_confirmations','jl_drafts','jl_meta'):store.connection.execute('DROP TABLE '+table)
    from qa_company import remove_reference_profile_for_legacy
    remove_reference_profile_for_legacy(store.connection)
    old.pop('reference',None)
    for column in ('shipping_company','dispatch_method'):store.connection.execute('ALTER TABLE shipments DROP COLUMN '+column)
    for row in store.connection.execute('SELECT * FROM history').fetchall():
        changed=[]
        for key in ('before_json','after_json'):
            value=json.loads(row[key]) if row[key] else None
            if value is not None:value.pop('shipping_company');value.pop('dispatch_method')
            changed.append(json.dumps(value,ensure_ascii=False) if value is not None else '')
        store.connection.execute('UPDATE history SET before_json=?,after_json=? WHERE id=?',(*changed,row['id']))
    store.connection.execute('PRAGMA user_version=3');store.connection.commit();history=store.history(r.id);store.close()
    return old,history


def test_migration_backup_preserves_existing_unassigned_data_history_and_restore(tmp_path):
    path=tmp_path/'legacy.sqlite3';old,history=legacy3(path)
    with closing(sqlite3.connect(path)) as c:before=list(c.iterdump())
    store=ShippingStore(path,upgrade=True);backup=store.migration_backup
    with closing(sqlite3.connect(backup)) as c:assert list(c.iterdump())==before and c.execute('PRAGMA user_version').fetchone()[0]==3
    value=store.get(old['id']);after=asdict(value)
    ref=after.pop('reference');assert ref['company_id'] is None and ref['customer_id'] is None and ref['phone']==''
    assert after.pop('shipping_company')=='' and after.pop('dispatch_method')=='unknown' and after==old
    assert store.history(value.id)==history and storage.read(store,value.id)==(None,0)
    store.restore(backup);assert store.get(value.id).shipping_company=='';store.close()


def test_failed_backup_never_migrates_real_or_test_database(tmp_path,monkeypatch):
    path=tmp_path/'legacy.sqlite3';legacy3(path);before=path.read_bytes()
    def fail(*a):raise ShippingError('synthetic backup failure')
    monkeypatch.setattr(ShippingStore,'backup',fail)
    with pytest.raises(ShippingError):ShippingStore(path,upgrade=True)
    assert path.read_bytes()==before


def test_year_review_requires_explicit_dates_and_reconfirmation_after_source_change(store,monkeypatch):
    r=record(store);d=draft(r)
    monkeypatch.setattr(storage,'holds',lambda *a:('loading_date','unloading_date'))
    with pytest.raises(ShippingError):storage.copied(store,r,d,0)
    d.date_confirmed=True;d.date_basis=storage.date_basis(store,r)
    with pytest.raises(ShippingError,match='하차일'):storage.copied(store,r,d,0)
    d.unloading_date='2026-11-11';d.body=text(d,r.shipping_company)
    saved,revision=storage.copied(store,r,d,0)
    saved.loading_date='2026-11-12';saved=store.save(saved)
    with pytest.raises(ShippingError,match='재확인'):storage.copied(store,saved,d,revision)


def test_boxes_only_sum_unambiguous_positive_numeric_box_units():
    assert seed(Shipment(items=[Item('가','2','박스'),Item('나','3','box')])).boxes=='5'
    for items in ([Item('가','2+3','박스')],[Item('가','2','박스'),Item('나','3','개')],[Item('가','','박스')]):
        assert not seed(Shipment(items=items)).boxes


def test_failed_schema_upgrade_rolls_back_every_added_column(tmp_path,monkeypatch):
    import shipping_store
    path=tmp_path/'legacy.sqlite3';legacy3(path)
    with closing(sqlite3.connect(path)) as c:before=list(c.iterdump())
    def fail(c):
        c.execute("ALTER TABLE shipments ADD COLUMN shipping_company TEXT NOT NULL DEFAULT ''")
        raise ShippingError('synthetic column failure')
    monkeypatch.setattr(shipping_store,'_upgrade_dispatch_columns',fail)
    with pytest.raises(ShippingError):ShippingStore(path)
    with closing(sqlite3.connect(path)) as c:assert list(c.iterdump())==before and c.execute('PRAGMA user_version').fetchone()[0]==3


@pytest.mark.parametrize('field,value',[('boxes','-1'),('pallet_quantity','-2'),('reference_fare','-100'),('loading_time','25:00')])
def test_invalid_copy_never_writes_a_draft_or_completes_dispatch(store,field,value):
    r=record(store);d=draft(r,**{field:value});before=list(store.connection.iterdump())
    with pytest.raises(ShippingError):storage.copied(store,r,d,0)
    assert list(store.connection.iterdump())==before
