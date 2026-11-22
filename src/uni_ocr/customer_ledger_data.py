"""Read-only customer ledger over saved sales revisions; no receivables or fax."""
from dataclasses import dataclass,asdict
from datetime import datetime
from itertools import chain
import hashlib,json
from monthly_closing_data import Spec as RangeSpec,ReportReader,_sales,choices
from closing_data import opened,check_stop
from shipping_store import ShippingError
from uni_data.shipment_calculation import TAX,exact_sum


@dataclass(frozen=True)
class Spec:
    start:str
    end:str
    company:str='all'
    query:str=''

    def validate(self):
        RangeSpec(self.start,self.end,self.company).validate()
        if not isinstance(self.query,str) or '\0' in self.query:raise ShippingError('거래처 검색어를 확인해 주세요. 기존 표시는 유지합니다.')


def group_key(r):
    # Incomplete drafts cannot become one fictitious customer merely because
    # both lack an explicit reference. Keep each such source separately.
    return (r['company_id'],r['customer_id'],'' if r['company_id'] and r['customer_id'] else r['id'])


def project(rows,unknown,spec,companies,stop=None):
    spec.validate();groups={}
    for r,missing in chain(((r,False) for r in rows),((r,True) for r in unknown)):
        check_stop(stop);key=group_key(r)
        g=groups.setdefault(key,dict(key=key,companies=[],customers=[],businesses=[],rows=[],excluded=[],unknown=[],totals={}))
        for field,value in [('companies',r['company'] or '우리 업체 미연결'),('customers',r['customer'] or '거래처 미연결'),('businesses',r['customer_business'] or '사업자번호 미확인')]:
            if value not in g[field]:g[field].append(value)
        g['unknown' if missing else 'rows' if r['state']=='confirmed' else 'excluded'].append(r)
    selected=[];needle=spec.query.strip().casefold()
    for g in groups.values():
        check_stop(stop)
        # Search identifies a group; it must not silently discard earlier
        # historical names/lines of that same selected customer.
        if needle not in ' '.join(g['customers']+g['businesses']).casefold():continue
        g['count']=len({r['id'] for r in g['rows']});g['lines']=len(g['rows'])
        for tax in TAX:
            values=[r['final'] for r in g['rows'] if r['tax']==tax]
            if values:g['totals'][tax]=exact_sum(values)
        selected.append(g)
    result=dict(spec=spec,created_at=datetime.now().astimezone().isoformat(timespec='seconds'),companies=companies,groups=selected)
    result['token']=token(result);return result


def token(value):
    return hashlib.sha256(json.dumps({k:v for k,v in value.items() if k not in ('created_at','token','companies')},default=asdict,ensure_ascii=False,sort_keys=True).encode('utf-8')).hexdigest()


def collect(reader,spec,stop=None):
    spec.validate();check_stop(stop);companies,_=choices(reader)
    if spec.company!='all' and spec.company not in companies:raise ShippingError('조회할 우리 업체를 다시 선택해 주세요.')
    rows,unknown=_sales(reader,RangeSpec(spec.start,spec.end,spec.company),stop)
    return project(rows,unknown,spec,companies,stop)


def read(path,spec,stop=None):
    spec.validate()
    with opened(path,stop,reader_type=ReportReader) as reader:return collect(reader,spec,stop)


def fresh(reader,snapshot,stop=None):
    current=collect(reader,snapshot['spec'],stop)
    if current['token']!=snapshot['token']:raise ShippingError('조회 후 판매 자료가 변경됐습니다. 다시 조회한 뒤 선택 거래처의 미리보기를 확인해 주세요. 기존 기록은 유지합니다.')
    return current


def selected(snapshot,key):
    group=next((g for g in snapshot['groups'] if g['key']==key),None)
    if group is None:raise ShippingError('현재 조회의 거래처를 다시 선택해 주세요.')
    return group


def evidence(reader,snapshot,key,row,stop=None):
    g=selected(fresh(reader,snapshot,stop),key)
    if not any((r['id'],r['revision'],r['line_key'])==(row['id'],row['revision'],row['line_key']) for r in g['rows']+g['excluded']+g['unknown']):
        raise ShippingError('선택한 거래처에 연결된 판매 기록을 다시 선택해 주세요.')
    return dict(record=reader.sales.get(row['id']),history=reader.sales.history(row['id']))
