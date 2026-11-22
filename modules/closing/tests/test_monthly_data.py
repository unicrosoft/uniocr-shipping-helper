"""Actual DB12 report invariants using generated records, never user paths."""
from dataclasses import replace
from threading import Event
from pathlib import Path
import sqlite3,time
import pytest
from shipping_store import ShippingStore,ShippingError
from monthly_closing_data import Spec,read,opened,ReportReader,collect
from monthly_closing_preview import document
from monthly_closing_probe_data import seed
from closing_data import Cancelled


@pytest.fixture
def monthly(tmp_path):
    s=ShippingStore(tmp_path/'test.sqlite3');v=seed(s)
    yield s,v
    s.close()


def spec(**kw):return replace(Spec('2026-11-01','2026-11-30'),**kw)


def test_real_sales_snapshot_manual_tax_company_and_cancel(monthly):
    s,v=monthly;before=s.connection.serialize();r=read(s.path,spec())
    assert len(r['sales'])==6 and len(r['unknown']['sales'])==2
    g=r['totals']['sales'];assert len(g)==3
    assert next(x['amount'] for x in g if x['keys']==('jiwoo',v['customer']['id'],'excluded'))=='900000'
    assert next(x['amount'] for x in g if x['keys']==('jiwoo',v['customer']['id'],'included'))=='2000'
    assert next(x['amount'] for x in g if x['keys'][0]=='hyundai')=='902000'
    assert s.connection.serialize()==before


def test_aj_three_quantities_latest_valid_only_and_unknown(monthly):
    s,v=monthly;r=read(s.path,spec());g=r['totals']['aj']
    assert len(r['aj'])==5 and len(r['unknown']['aj'])==1
    assert g[0]['amount']=='20'  # 12 + valid actual8, not review10/stale4/cancel5
    diff=next(x for x in r['aj'] if x['id']==v['difference']['id'])
    assert diff['actual_valid'] and diff['actual']=='8' and diff['reviewed']=='10'
    assert any('다름' in w for w in diff['warnings'])
    actual=read(s.path,spec(aj_basis='actual'))
    assert len(actual['aj'])==4 and len(actual['unknown']['aj'])==2
    assert '1O' in document(actual,('aj',))


def test_carrier_and_customer_isolation_date_meanings_and_zero(monthly):
    s,v=monthly;a=read(s.path,spec());b=read(s.path,spec(carrier='jl',customer=v['customer']['id']))
    assert a['aj']==b['aj'] and a['sales']==b['sales']
    assert all(x['carrier']=='jl' for x in b['freight'])
    assert any(x['fare']==0 for x in a['freight'])
    assert v['legacy']['missing'].id in {x['id'] for x in a['unknown']['freight']}
    one=read(s.path,spec(start='2026-11-09',end='2026-11-09'))
    assert len(one['freight'])==2
    loading=read(s.path,spec(start='2026-11-09',end='2026-11-09',freight_basis='loading'))
    assert not loading['freight']


def test_metadata_only_no_original_blobs_and_no_writes(monthly):
    import re
    s,v=monthly
    with opened(s.path,reader_type=ReportReader) as r:
        seen=[]
        connection=r.connection
        class MetadataOnly:
            def __getattr__(self,name):return getattr(connection,name)
            def execute(self,sql,*args):
                # SQLite length(BLOB) obtains its stored byte length without
                # returning/loading the content. An authorizer alone cannot
                # distinguish that metadata operation from a raw BLOB read.
                plain=re.sub(r'length\s*\(\s*original\s*\)','metadata_size',sql,flags=re.I)
                assert not re.search(r'\b(original|image)\b|SELECT\s+\*\s+FROM\s+(proof_files|pallet_files|request_sources|request_pages)',plain,re.I),sql
                seen.append(sql);return connection.execute(sql,*args)
        r.connection=MetadataOnly()
        snapshot=collect(r,spec());assert snapshot['totals']['aj']
        assert seen and any('length(original)' in sql for sql in seen)
        with pytest.raises(sqlite3.OperationalError):r.connection.execute("UPDATE sales_records SET day='2026-01-01'")


def test_consistent_read_transaction_and_source_change_warning(monthly):
    s,v=monthly
    # WAL allows a concurrent writer while the report owns a stable read point.
    s.connection.execute('PRAGMA journal_mode=WAL')
    with opened(s.path,reader_type=ReportReader) as reader:
        first=collect(reader,spec())
        changed=s.get(v['source'].id);changed.unloading_place+=' · 합성 변경';s.save(changed)
        same=collect(reader,spec());assert same['token']==first['token']
    newer=read(s.path,spec());assert newer['token']!=first['token']
    assert any(r['warning'] for r in newer['sales'] if r['id']==v['sale']['id'])
    assert not next(r for r in newer['aj'] if r['id']==v['aj']['id'])['actual_valid']
    assert next(g for g in newer['totals']['sales'] if g['keys'][2]=='excluded')['amount']=='900000'


def test_html_literal_and_snapshot_recheck(monthly):
    from monthly_closing_data import evidence
    s,v=monthly;r=read(s.path,spec());row=next(x for x in r['sales'] if x['id']==v['sale']['id'])
    data=evidence(s.path,r,'sales',row['id'],row['revision']);assert data['history']
    with pytest.raises(ShippingError,match='선택'):evidence(s.path,r,'sales','not-in-result',1)
    s.sales.cancel(v['sale']['id'],v['sale']['revision'],'합성 취소')
    with pytest.raises(ShippingError,match='바뀌'):evidence(s.path,r,'sales',row['id'],row['revision'])
    r['sales'][0]['name']='<img src="https://invalid.test">'
    body=document(r,('sales',));assert '<img' not in body and '&lt;img' in body


@pytest.mark.parametrize('start,end',[('','2026-11-30'),('2026-11-30','2026-11-01'),('2026-02-30','2026-11-30')])
def test_invalid_date_no_default(monthly,start,end):
    s,v=monthly
    with pytest.raises(ShippingError):read(s.path,spec(start=start,end=end))


def test_cancel_empty_missing_and_schema_never_migrate(monthly,tmp_path):
    s,v=monthly;stop=Event();stop.set()
    with pytest.raises(Cancelled):read(s.path,spec(),stop)
    result=read(s.path,spec(start='2027-01-01',end='2027-01-31'));assert not result['sales'] and not result['aj']
    assert result['unknown']['sales'] and '조회된 내용이 없습니다.' in document(result,('sales',))
    with pytest.raises(ShippingError):read(tmp_path/'missing.sqlite3',spec())
    assert not(tmp_path/'missing.sqlite3').exists()
    s.connection.execute('PRAGMA user_version=99');s.connection.commit();before=s.connection.serialize()
    with pytest.raises(ShippingError):read(s.path,spec())
    assert s.connection.serialize()==before


def test_over_100_whole_items_and_exact_large_amounts(monthly):
    from uuid import uuid4
    s,v=monthly
    for i in range(103):
        old=s.get(v['source'].id);old.id=uuid4().hex;old.version=0;old.created_at='';old.tasks=[];r=s.save(old)
        sale=s.sales.candidate(r.id);sale['day']='2026-11-22';sale['lines'][0]['manual_amount']='999999999999999999999999999999.25';s.sales.save(sale,confirm=True)
    start=time.monotonic();snapshot=read(s.path,spec());elapsed=time.monotonic()-start
    body=document(snapshot,('sales',));assert len(snapshot['sales'])==212
    assert body.count('합성 종이컵 1')>=104
    cents=103*(99999999999999999999999999999925+200000)
    expected=str(cents//100)+'.'+str(cents%100).zfill(2)
    assert next(g['amount'] for g in snapshot['totals']['sales'] if g['keys']==('jiwoo',v['customer']['id'],'unknown'))==expected
    # Save the measurement; no arbitrary timing threshold disguises slow hosts.
    (Path(s.path).parent/'report-timing.txt').write_text(str(elapsed))


def test_uncertain_draft_price_is_literal_not_a_render_error(monthly):
    from monthly_closing_preview import money
    s,v=monthly;draft=s.sales.get(v['draft']['id']);draft['value']['lines'][0]['unit_price']='가격 확인중'
    s.sales.save(draft['value'],identifier=draft['id'],revision=draft['revision'])
    result=read(s.path,spec());body=document(result,('sales',))
    assert '가격 확인중' in body and money('NaN')=='NaN · 확인 필요'
    assert next(x['amount'] for x in result['totals']['sales'] if x['keys']==('jiwoo',v['customer']['id'],'excluded'))=='900000'


def test_year_hold_is_separate_not_an_invented_freight_date(monthly):
    from dataclasses import asdict
    from hashlib import sha256
    from request_document import RequestPacket,SourceEvidence,PageEvidence
    from request_storage import RegistrationEvidence
    from uni_data.proof_storage import load
    from shipping_store import Shipment
    s,v=monthly;image=load(s,v['source'].id,v['proof']).data
    packet=RequestPacket((SourceEvidence('a'*32,'synthetic.png','image/png',image,sha256(image).hexdigest(),(PageEvidence(0,24,24,0,image,(),()),)),),{'engine':'synthetic','offline':True})
    r=Shipment(customer='합성 연도 보류',shipping_company='jiwoo',dispatch_method='gosok',loading_date='2026-11-16')
    trace=dict(kind='needs_review',reason='invalid_or_conflicting',value=r.loading_date,reference_date='2026-11-15',raw_values=['연도 확인 필요'],interpreted_values=[r.loading_date],origins=[],year_evidence=[])
    r=s.register_request(r,RegistrationEvidence(packet,{'proposed':asdict(r),'date_provenance':{'loading_date':trace}}))
    report=read(s.path,spec(freight_basis='loading'))
    assert r.id not in {x['id'] for x in report['freight']}
    assert r.id in {x['id'] for x in report['unknown']['freight']}


def test_unreviewed_aj_shows_linked_ocr_and_stale_review_warnings(monthly):
    from monthly_closing_data import evidence
    from monthly_closing_preview import evidence_document
    s,v=monthly
    link=s.pallets.capture_source(v['source'].id,v['proof'])
    draft=s.pallets.save_document(dict(number='합성 미검수 AJ',sent_day='2026-11-17',quantity='1O'),company_id='jiwoo',source=link)
    report=read(s.path,spec());data=evidence(s.path,report,'aj',draft['id'],draft['revision'])
    body=evidence_document('aj',data)
    assert '1O' in body and '현재 전표의 연결 당시' in body and '검수 미확인' in body and '실제 이동 확인 미확인' in body
    assert not next(r for r in report['aj'] if r['id']==draft['id'])['actual_valid']
    old=evidence(s.path,report,'aj',v['stale']['id'],v['stale']['revision'])
    assert '자료 변경' in evidence_document('aj',old)
