"""DB12 annual read-only projection over the existing consistent range snapshot."""
from dataclasses import dataclass,asdict
from datetime import date
import hashlib,json
from monthly_closing_data import Spec as RangeSpec,ReportReader,collect as range_collect
from monthly_closing_data import opened,FREIGHT_BASES,AJ_BASES
from closing_data import check_stop,ReportSpec,details
from shipping_store import ShippingError
from uni_data.shipment_calculation import TAX,exact_sum

KINDS={'sales':'판매','freight':'확정 운임','aj':'AJ 실제 수량'}
BASES={'sales':{'day':'판매일'},'freight':FREIGHT_BASES,'aj':AJ_BASES}


@dataclass(frozen=True)
class Spec:
    year:int
    company:str='all'
    kind:str='sales'
    basis:str='day'

    def validate(self):
        if (type(self.year)is not int or not 1<=self.year<=9999 or self.kind not in KINDS
            or self.basis not in BASES[self.kind] or not isinstance(self.company,str) or '\0' in self.company):
            raise ShippingError('연도와 자료별 날짜 기준을 확인해 주세요. 기존 자료는 유지합니다.')

    @property
    def start(self):return date(self.year,1,1).isoformat()

    @property
    def end(self):return date(self.year,12,31).isoformat()

    def range_spec(self):
        self.validate()
        return RangeSpec(self.start,self.end,self.company,freight_basis=self.basis if self.kind=='freight' else 'confirmed',aj_basis=self.basis if self.kind=='aj' else 'sent')


def eligible(kind,r):
    return r['state']=='confirmed' if kind=='sales' else r['fare'] is not None if kind=='freight' else r['actual_valid']


def amount(kind,r):return r['final'] if kind=='sales' else str(r['fare']) if kind=='freight' else r['actual']


def key(kind,r):
    if kind=='sales':return (r['company_id'],r['customer_id'],r['tax'])
    if kind=='freight':return (r['company_id'],r['carrier'])
    return (r['company_id'],r['kind'],r['direction'])


def day(spec,r):
    if spec.kind=='freight':return r[{'confirmed':'confirmation_date','loading':'loading_verified','unloading':'unloading_verified'}[spec.basis]]
    return r['day']


def _label(kind,r):
    if kind=='sales':return r['customer']+' · '+TAX[r['tax']]+'\n'+(r.get('customer_business') or '사업자번호 미확인')
    if kind=='freight':return {'jl':'제이엘','gosok':'고쏙'}[r['carrier']]
    return (r['kind'] or '종류·규격 미확인')+' · '+(r['direction'] or '방향 미확인')


def project(source,spec,stop=None):
    spec.validate();kind=spec.kind;groups={};rows=source[kind]
    for r in rows:
        check_stop(stop);k=key(kind,r)
        g=groups.setdefault(k,dict(key=k,companies=[],labels=[],rows=[],months=[]))
        for field,value in [('companies',r['company']),('labels',_label(kind,r))]:
            if value not in g[field]:g[field].append(value)
        g['rows'].append(r)
    for g in groups.values():
        buckets=[[] for _ in range(12)]
        for r in g['rows']:
            check_stop(stop)
            raw=day(spec,r)
            try:
                parsed=date.fromisoformat(raw)
                if parsed.year!=spec.year or parsed.isoformat()!=raw:raise ValueError()
            except (TypeError,ValueError):raise ShippingError('연간 자료의 날짜 근거를 확인하지 못했습니다. 다시 조회해 주세요.') from None
            buckets[parsed.month-1].append(r)
        for month,items in enumerate(buckets,1):
            good=[r for r in items if eligible(kind,r)]
            g['months'].append(dict(month=month,rows=items,sources=len({r['id'] for r in items}),lines=len(items),excluded=len(items)-len(good),amount=exact_sum(amount(kind,r) for r in good) if good else None))
        values=[m['amount'] for m in g['months'] if m['amount'] is not None]
        g['amount']=exact_sum(values) if values else None
    result=dict(spec=spec,created_at=source['created_at'],companies=source['companies'],groups=list(groups.values()),rows=rows,unknown=source['unknown'][kind])
    result['token']=token(result);return result


def token(snapshot):
    return hashlib.sha256(json.dumps({k:v for k,v in snapshot.items() if k not in ('created_at','token','companies')},default=asdict,ensure_ascii=False,sort_keys=True).encode('utf-8')).hexdigest()


def collect(reader,spec,stop=None):
    return project(range_collect(reader,spec.range_spec(),stop),spec,stop)


def read(path,spec,stop=None):
    spec.validate()
    with opened(path,stop,reader_type=ReportReader) as reader:return collect(reader,spec,stop)


def fresh(reader,snapshot,stop=None):
    newer=collect(reader,snapshot['spec'],stop)
    if newer['token']!=snapshot['token']:raise ShippingError('조회 후 연간 자료가 변경됐습니다. 다시 조회한 뒤 원기록·미리보기를 확인해 주세요. 기존 기록은 유지합니다.')
    return newer


def evidence(reader,snapshot,selected,stop=None):
    current=fresh(reader,snapshot,stop);kind=current['spec'].kind
    revision=lambda r:r.get('revision',r.get('version'))
    row=next((r for r in (*current['rows'],*current['unknown']) if r['id']==selected['id'] and revision(r)==revision(selected)),None)
    if row is None:raise ShippingError('현재 조회에 있는 원기록을 선택해 주세요.')
    if kind=='sales':return dict(record=reader.sales.get(row['id']),history=reader.sales.history(row['id']))
    if kind=='aj':return dict(record=reader.pallets.document(row['id']),history=reader.pallets.history(row['id']),files=reader.pallets.files(row['id']),source=reader.pallets.source(row['id']),warnings=reader.pallets.document_health(reader.pallets.document(row['id'])))
    return dict(row=row,detail=details(reader,row,ReportSpec(row['carrier'],current['spec'].basis,current['spec'].start,current['spec'].end,current['spec'].company),stop))
