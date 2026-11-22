from copy import deepcopy
from dataclasses import replace
from threading import Event
import pytest,sqlite3
from shipping_store import ShippingStore,ShippingError
from customer_ledger_data import Spec,read,collect,project,opened,ReportReader,fresh,evidence
from customer_ledger_preview import document
from customer_ledger_probe_data import seed,add_sale
from closing_data import Cancelled


@pytest.fixture
def ledger(tmp_path):
    s=ShippingStore(tmp_path/'synthetic.sqlite3');v=seed(s)
    yield s,v
    s.close()


def key(v):return ('jiwoo',v['customer']['id'],'')


def test_saved_values_identity_tax_cancel_unknown_and_readonly(ledger):
    s,v=ledger;before=s.connection.serialize();r=read(s.path,Spec('2026-11-01','2026-11-30'));g=next(g for g in r['groups'] if g['key']==key(v))
    assert len(r['groups'])==3 and (g['count'],g['lines'])==(3,6)
    assert g['totals']==dict(included='2000',excluded='1050000',unknown='0')
    assert len(g['excluded'])==2 and len(g['unknown'])==2
    html=document(r,key(v));assert '900,000원' in html and '14,000원' in html
    assert '70,000원' not in html and '123,456원' not in html
    assert '지우' in html and '선택 거래처 1곳' in html
    assert s.connection.serialize()==before


@pytest.mark.parametrize('start,end',[('','2026-11-30'),('2026-11-30','2026-11-01'),('2026-02-30','2026-11-30')])
def test_invalid_period_and_missing_database_do_not_create(ledger,tmp_path,start,end):
    s,_=ledger
    with pytest.raises(ShippingError):read(s.path,Spec(start,end))
    with pytest.raises(ShippingError):read(tmp_path/'missing.db',Spec('2026-11-01','2026-11-30'))
    assert not(tmp_path/'missing.db').exists()


def test_company_group_search_and_undated_not_assigned(ledger):
    s,v=ledger;spec=Spec('2026-11-01','2026-11-30')
    only=read(s.path,replace(spec,company='hyundai'));assert len(only['groups'])==1 and only['groups'][0]['key'][0]=='hyundai'
    same=read(s.path,replace(spec,query='0000000001'));assert len(same['groups'])==1 and same['groups'][0]['key'][1]==v['same_name']['id']
    assert not read(s.path,replace(spec,query='일치없음'))['groups']
    r=read(s.path,replace(spec,start='2025-01-01',end='2025-12-31'));assert len(r['groups'])==1 and r['groups'][0]['unknown'] and not r['groups'][0]['rows']


def test_group_historical_name_variants_and_incomplete_drafts(ledger):
    s,v=ledger;spec=Spec('2026-11-01','2026-11-30')
    with opened(s.path,reader_type=ReportReader) as reader:
        from monthly_closing_data import _sales,Spec as RangeSpec
        rows,unknown=_sales(reader,RangeSpec(spec.start,spec.end),None)
    old=deepcopy(rows);rows[0]=dict(rows[0],customer='옛 거래처 이름',company='옛 업체',customer_business='옛 번호')
    p=project(rows,unknown,replace(spec,query='옛 거래처'),{});assert len(p['groups'])==1
    g=p['groups'][0];assert g['lines']==6 and len(g['customers'])==2
    body=document(p,g['key']);assert '옛 거래처 이름' in body and v['customer']['name'] in body and '당시 옛 업체' in body
    drafts=[dict(old[0],id=n,customer_id='',state='draft') for n in ('missing-a','missing-b')]
    assert len(project(drafts,[],spec,{})['groups'])==2
    assert rows[1:]==old[1:]


def test_current_prices_and_source_changes_never_recalculate_history(ledger):
    s,v=ledger;spec=Spec('2026-11-01','2026-11-30');before=s.sales.get(v['sale']['id']);history=s.sales.history(v['sale']['id'])
    from uni_data import shipment_calculation as calc
    r=s.get(v['source'].id);r.items[0].quantity='999';line=r.calculation['lines'][0];line['item']=calc.item_value(r.items[0])
    calc.confirm(line,v['customer']['id'],dict(unit_price='20000',manual_amount='999000',manual_confirm=True,note='합성 현재 값 변경'),customer={k:v['customer'][k] for k in calc.CUSTOMER})
    s.save(r)
    report=read(s.path,spec);g=next(g for g in report['groups'] if g['key']==key(v));row=next(r for r in g['rows'] if r['id']==before['id'])
    assert row['final']=='900000' and row['quantity']=='65' and row['unit_price']=='14000' and row['warning']
    assert s.sales.get(before['id'])==before and s.sales.history(before['id'])==history


def test_staleness_evidence_scope_and_query_only_connection(ledger):
    s,v=ledger;spec=Spec('2026-11-01','2026-11-30');report=read(s.path,spec);g=next(g for g in report['groups'] if g['key']==key(v))
    with opened(s.path,reader_type=ReportReader) as reader:
        assert evidence(reader,report,key(v),g['rows'][0])['history']
        foreign=next(g for g in report['groups'] if g['key'][0]=='hyundai')['rows'][0]
        with pytest.raises(ShippingError,match='선택'):evidence(reader,report,key(v),foreign)
        with pytest.raises(sqlite3.OperationalError):reader.connection.execute("UPDATE sales_records SET day='2026-01-01'")
    s.sales.cancel(v['sale']['id'],v['sale']['revision'],'합성 변경')
    with opened(s.path,reader_type=ReportReader) as reader:
        with pytest.raises(ShippingError,match='변경'):fresh(reader,report)


def test_consistent_read_snapshot_cancel_and_unsupported_schema(ledger):
    s,v=ledger;s.connection.execute('PRAGMA journal_mode=WAL');spec=Spec('2026-11-01','2026-11-30')
    with opened(s.path,reader_type=ReportReader) as reader:
        r=collect(reader,spec);s.sales.cancel(v['sale']['id'],v['sale']['revision'],'합성 동시 변경');assert collect(reader,spec)['token']==r['token']
    stop=Event();stop.set()
    with pytest.raises(Cancelled):read(s.path,spec,stop)
    s.connection.execute('PRAGMA user_version=99');s.connection.commit();before=s.connection.serialize()
    with pytest.raises(ShippingError):read(s.path,spec)
    assert s.connection.serialize()==before


def test_whole_selected_over_100_lines_exact_sum_html_and_empty(ledger):
    s,v=ledger
    for _ in range(51):add_sale(s,v,day='2026-10-01',amount='999999999999999999999999999999.25')
    r=read(s.path,Spec('2026-10-01','2026-10-31'));g=next(g for g in r['groups'] if g['key']==key(v))
    assert (g['count'],g['lines'])==(51,102)
    cents=51*99999999999999999999999999999925
    assert g['totals']['excluded']==str(cents//100)+'.'+str(cents%100).zfill(2)
    g['rows'][0]=dict(g['rows'][0],note='<img src="https://invalid.test/x">')
    html=document(r,g['key']);assert '&lt;img' in html and '<img' not in html and '51건' in html and '102행' in html
    assert '입금·이월·미수·잔액' in html and '계산하지 않습니다' in html
