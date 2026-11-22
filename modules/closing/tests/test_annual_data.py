from copy import deepcopy
from dataclasses import replace
from pathlib import Path
from threading import Event
import pytest,sqlite3,time
from shipping_store import ShippingStore,ShippingError
from annual_closing_data import Spec,read,collect,project,opened,ReportReader,evidence,fresh
from annual_closing_preview import document
from annual_closing_probe_data import seed
from monthly_closing_data import read as monthly_read
from closing_data import Cancelled


@pytest.fixture
def annual(tmp_path):
    s=ShippingStore(tmp_path/'synthetic.sqlite3');v=seed(s)
    yield s,v
    s.close()


def test_full_year_monthly_conservation_manual_history_and_readonly(annual):
    s,v=annual;before=s.connection.serialize();r=read(s.path,Spec(2026))
    g=next(g for g in r['groups'] if g['key']==('jiwoo',v['customer']['id'],'excluded'))
    assert len(g['months'])==12
    assert [(g['months'][m-1]['amount']) for m in (1,2,11,12)]==['111111','222222','900000','333333']
    assert g['amount']=='1566666' and g['months'][10]['excluded']==0
    cancelled=next(g for g in r['groups'] if g['key']==('jiwoo',v['customer']['id'],'unknown'))
    assert cancelled['months'][10]['excluded']==2 and cancelled['amount'] is None
    assert len(r['unknown'])==2 and len(r['rows'])==12
    assert s.connection.serialize()==before and '900,000원' in document(r)
    for m in range(1,13):
        monthly=monthly_read(s.path,Spec(2026).range_spec().__class__(f'2026-{m:02}-01',f'2026-{m:02}-'+str(__import__('calendar').monthrange(2026,m)[1])))
        expected=next((x['amount'] for x in monthly['totals']['sales'] if x['keys']==g['key']),None)
        assert g['months'][m-1]['amount']==expected


@pytest.mark.parametrize('kind,basis',[('freight','confirmed'),('freight','loading'),('aj','sent'),('aj','actual')])
def test_existing_freight_and_aj_meanings_unchanged(annual,kind,basis):
    s,v=annual;spec=Spec(2026,kind=kind,basis=basis);r=read(s.path,spec);monthly=monthly_read(s.path,spec.range_spec())
    assert r['rows']==monthly[kind] and r['unknown']==monthly['unknown'][kind]
    for g in r['groups']:
        expected=next((x['amount'] for x in monthly['totals'][kind] if x['keys']==g['key']),None)
        assert g['amount']==expected
    if kind=='freight':assert any(x['fare']==0 for x in r['rows'])
    else:
        assert any(not x['actual_valid'] for x in r['rows'])
        for g in r['groups']:
            if not g['key'][1] or not g['key'][2]:assert '미확인' in ' / '.join(g['labels'])


def test_leap_empty_undated_and_invalid_years(annual,tmp_path):
    s,v=annual;r=read(s.path,Spec(2024));assert r['groups'][0]['months'][1]['amount']=='444444'
    assert not read(s.path,Spec(2025))['groups']
    assert read(s.path,Spec(2025))['unknown']
    for year in (0,10000,True):
        with pytest.raises(ShippingError):read(s.path,Spec(year))
    with pytest.raises(ShippingError):read(tmp_path/'missing.db',Spec(2026))
    assert not(tmp_path/'missing.db').exists()
    s.connection.execute('PRAGMA user_version=99');s.connection.commit();old=s.connection.serialize()
    with pytest.raises(ShippingError):read(s.path,Spec(2026))
    assert s.connection.serialize()==old


def test_company_tax_and_same_name_different_identity(annual):
    s,v=annual;spec=Spec(2026);source=monthly_read(s.path,spec.range_spec());old=deepcopy(source)
    same=dict(source['sales'][0],customer_id='synthetic-distinct',customer_business='0000000001')
    source['sales'].append(same);r=project(source,spec)
    assert len(r['groups'])==5 and any('0000000001' in label for g in r['groups'] for label in g['labels'])
    source['sales'].pop();assert source==old
    only=read(s.path,Spec(2026,company='hyundai'));assert all(g['key'][0]=='hyundai' for g in only['groups'])


def test_snapshot_recheck_specific_data_and_source_evidence(annual):
    s,v=annual;spec=Spec(2026);r=read(s.path,spec)
    with opened(s.path,reader_type=ReportReader) as reader:
        e=evidence(reader,r,r['rows'][0]);assert e['history']
    # Unrelated AJ cancellation must not mark annual sales stale.
    s.pallets.cancel_document(v['aj']['id'],v['aj']['revision'],why='합성 관련 없는 AJ 취소')
    with opened(s.path,reader_type=ReportReader) as reader:assert fresh(reader,r)['token']==r['token']
    s.sales.cancel(v['sale']['id'],v['sale']['revision'],'합성 판매 변경')
    with opened(s.path,reader_type=ReportReader) as reader:
        with pytest.raises(ShippingError,match='변경'):fresh(reader,r)
    r=read(s.path,spec)
    with opened(s.path,reader_type=ReportReader) as reader:
        with pytest.raises(ShippingError,match='선택'):evidence(reader,r,dict(id='outside',revision=1))


def test_consistent_snapshot_and_cancel(annual):
    s,v=annual;s.connection.execute('PRAGMA journal_mode=WAL');spec=Spec(2026)
    with opened(s.path,reader_type=ReportReader) as reader:
        a=collect(reader,spec);s.sales.cancel(v['sale']['id'],v['sale']['revision'],'합성 동시 수정');assert collect(reader,spec)['token']==a['token']
        with pytest.raises(sqlite3.OperationalError):reader.connection.execute("UPDATE sales_records SET day='2026-01-01'")
    stop=Event();stop.set()
    with pytest.raises(Cancelled):read(s.path,spec,stop)


def test_whole_result_over_100_and_large_exact_values(annual,tmp_path):
    from uuid import uuid4
    s,v=annual
    for i in range(101):
        record=s.get(v['source'].id);record.id=uuid4().hex;record.version=0;record.created_at='';record.tasks=[];record=s.save(record)
        sale=s.sales.candidate(record.id);sale['day']='2026-04-15';sale['lines'][0]['manual_amount']='999999999999999999999999999999.25';s.sales.save(sale,confirm=True)
    start=time.monotonic();r=read(s.path,Spec(2026));elapsed=time.monotonic()-start
    g=next(g for g in r['groups'] if g['key']==('jiwoo',v['customer']['id'],'unknown'))
    assert g['months'][3]['lines']==202 and g['months'][3]['sources']==101
    cents=101*(99999999999999999999999999999925+200000)
    assert g['amount']==str(cents//100)+'.'+str(cents%100).zfill(2)
    body=document(r);assert '101' in body and '202' in body and '4월' in body and '12월' in body
    (tmp_path/'annual-timing.txt').write_text(str(elapsed))


def test_literal_html_and_unknown_not_zero(annual):
    s,v=annual;r=read(s.path,Spec(2026));r['groups'][0]['labels']=['<img src="https://invalid.test">']
    body=document(r);assert '<img' not in body and '&lt;img' in body
    assert '날짜 미확인' in body and '합산할 확인값 없음' in body
