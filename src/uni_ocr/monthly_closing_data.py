"""Read-only DB12 report projections; no migrations, writes or inferred facts."""
from dataclasses import dataclass,asdict
from datetime import date,datetime
import hashlib,json

from closing_data import Reader,ReportSpec,opened,collect as freight_collect,details as freight_details,check_stop
from shipping_store import ShippingStore,ShippingError
from uni_data.sales import SalesStore
from uni_data.pallets import PalletStore
from uni_data.shipment_calculation import TAX,exact_sum
from uni_data.pallets.documents import validate_document
from uni_data.pallets.common import unpack

FREIGHT_BASES={'confirmed':'배차 확정일','loading':'상차 예정일','unloading':'하차 예정일'}
AJ_BASES={'sent':'전표 발송일','actual':'실제 이동일'}
STATES={'draft':'검수 사본','confirmed':'판매 확정','cancelled':'취소','ready':'정식 저장'}


@dataclass(frozen=True)
class Spec:
    start:str
    end:str
    company:str='all'
    customer:str='all'
    carrier:str='all'
    freight_basis:str='confirmed'
    aj_basis:str='sent'

    def validate(self):
        try:
            for raw in (self.start,self.end):
                if not isinstance(raw,str) or date.fromisoformat(raw).isoformat()!=raw:raise ValueError()
            if self.start>self.end:raise ValueError()
        except (ValueError,TypeError):raise ShippingError('조회 시작일과 종료일을 연도·월·일까지 확인해 주세요. 기존 자료는 유지합니다.') from None
        if (self.carrier not in ('all','jl','gosok') or self.freight_basis not in FREIGHT_BASES or self.aj_basis not in AJ_BASES
            or any(not isinstance(v,str) or '\0' in v for v in (self.company,self.customer))):
            raise ShippingError('월간 조회 조건을 다시 선택해 주세요.')


class ReadPalletStore(PalletStore):
    """Same domain validity rules, caching a source only inside one snapshot."""
    def capture_source(self,shipment_id,proof_id=None):
        key=(shipment_id,proof_id)
        if key not in self.owner.source_cache:
            self.owner.source_cache[key]=super().capture_source(shipment_id,proof_id)
        return self.owner.source_cache[key]


class ReportReader(Reader):
    references=ShippingStore.references
    catalog=ShippingStore.catalog
    has_request=ShippingStore.has_request

    def __init__(self,path):
        super().__init__(path);self.source_cache={}
        def day(value):
            try:return value if isinstance(value,str) and date.fromisoformat(value).isoformat()==value else ''
            except ValueError:return ''
        self.connection.create_function('monthly_day',1,day,deterministic=True)

    @property
    def sales(self):return SalesStore(self)

    @property
    def pallets(self):return ReadPalletStore(self)


def _range(spec,expression):
    return '('+expression+'>=? AND '+expression+"<=? OR COALESCE("+expression+",'')='')",[spec.start,spec.end]


def _groups(rows,keys,value,names):
    grouped={}
    for row in rows:
        k=tuple(row[n] for n in keys)
        entry=grouped.setdefault(k,dict(keys=k,labels=[[] for _ in names],values=[]))
        for i,n in enumerate(names):
            if row[n] not in entry['labels'][i]:entry['labels'][i].append(row[n])
        entry['values'].append(row[value])
    return [dict(keys=v['keys'],labels=[' / '.join(s) for s in v['labels']],amount=exact_sum(v['values'])) for v in grouped.values()]


def _sales(reader,spec,stop):
    clause,params=_range(spec,'h.day');parts=[clause]
    for field,v in (('company_id',spec.company),('customer_id',spec.customer)):
        if v!='all':parts.append('h.'+field+'=?');params.append(v)
    ids=reader.connection.execute('SELECT h.id FROM sales_records h WHERE '+' AND '.join(parts)+' ORDER BY h.day,h.created_at,h.id',params)
    dated=[];unknown=[]
    for row in ids:
        check_stop(stop);record=reader.sales.get(row[0]);v=record['value'];p=v['parties']
        warning=reader.sales.health(v)
        target=dated if v['day'] else unknown
        lines=v['lines'] or [dict(key='',name='',specification='',quantity='',unit='',unit_price='',manual_amount='',final='',tax='unknown',note='')]
        for i,line in enumerate(lines):
            target.append(dict(id=record['id'],revision=record['revision'],line_key=line['key'],line_index=i,
                day=v['day'],company_id=p['company_id'],company=p['company_name'],customer_id=p['customer_id'],customer=p['customer_name'],customer_business=p['customer_business'],
                name=line['name'],specification=line['specification'],quantity=line['quantity'],unit=line['unit'],
                unit_price=line['unit_price'],manual_amount=line['manual_amount'],final=line['final'],tax=line['tax'],note=line['note'],
                state=v['state'],warning=warning,source_id=v['source_id']))
    return dated,unknown


def _aj(reader,spec,stop):
    expr="json_extract(r.payload_json,'$.fields.sent_day')" if spec.aj_basis=='sent' else "json_extract(r.payload_json,'$.actual.day')"
    expr='monthly_day('+expr+')'
    clause,params=_range(spec,expr)
    if spec.company!='all':clause+=" AND json_extract(r.payload_json,'$.company.id')=?";params.append(spec.company)
    sql='SELECT h.id,h.revision,r.payload_json FROM pallet_aj_documents h JOIN pallet_aj_revisions r ON r.document_id=h.id AND r.revision=h.revision WHERE '+clause+' ORDER BY '+expr+',h.rowid'
    dated=[];unknown=[]
    for item in reader.connection.execute(sql,params):
        check_stop(stop);doc=unpack(item['payload_json']);validate_document(doc);doc.update(id=item['id'],revision=item['revision'])
        f=doc['fields'];basis=reader.pallets.document_basis(doc);warnings=reader.pallets.document_health(doc)
        link_warning=reader.pallets.source_health(basis['source'])
        actual=doc['actual'];review=doc['review'];company=doc['company'] or {}
        valid=bool(doc['state']=='ready' and actual and actual['basis']==basis and not link_warning and not any(w.startswith('업체 연결') for w in warnings))
        day=f['sent_day'] if spec.aj_basis=='sent' else (actual or {}).get('day','')
        # Malformed draft dates cannot acquire interval membership by text order.
        if day:
            try:
                if date.fromisoformat(day).isoformat()!=day:raise ValueError()
            except (TypeError,ValueError):day=''
        row=dict(id=doc['id'],revision=doc['revision'],day=day,company_id=company.get('id',''),company=company.get('name','우리 업체 미연결'),
            number=f['number'],kind=f['pallet_type'],direction=f['direction'],sender=f['sender'],destination=f['destination'],
            stated=f['quantity'],reviewed=(review or {}).get('quantity',''),actual=(actual or {}).get('quantity',''),
            actual_valid=valid,review_valid=bool(review and review['basis']==basis),state=doc['state'],warnings=warnings,
            sent_day=f['sent_day'],actual_day=(actual or {}).get('day',''),
            source={k:basis['source'].get(k) for k in ('shipment_id','proof_id')} if basis['source'] else None,files=reader.pallets.files(doc['id']))
        (dated if day else unknown).append(row)
    return dated,unknown


def choices(reader):
    companies=dict(reader.company_choices());customers={}
    sql="SELECT h.customer_id,r.payload_json FROM sales_records h JOIN sales_revisions r ON r.sale_id=h.id AND r.revision=h.revision ORDER BY h.created_at,h.id"
    # Names are historical display values, never a join or an automatic relink.
    from uni_data.sales.common import unpack as read_sale
    for r in reader.connection.execute(sql):
        v=read_sale(r['payload_json']);p=v['parties']
        if p['company_id']:companies.setdefault(p['company_id'],p['company_name'])
        if r['customer_id']:customers[r['customer_id']]=p['customer_name']+(' · '+p['customer_business'] if p['customer_business'] else ' · 사업자번호 미확인')
    for r in reader.connection.execute("SELECT json_extract(r.payload_json,'$.company.id'),json_extract(r.payload_json,'$.company.name') FROM pallet_aj_documents h JOIN pallet_aj_revisions r ON r.document_id=h.id AND r.revision=h.revision"):
        if r[0]:companies.setdefault(r[0],r[1])
    return companies,customers


def collect(reader,spec,stop=None):
    spec.validate();check_stop(stop);companies,customers=choices(reader)
    if spec.company!='all' and spec.company not in companies:raise ShippingError('조회할 우리 업체를 다시 선택해 주세요.')
    if spec.customer!='all' and spec.customer not in customers:raise ShippingError('조회할 판매 거래처를 다시 선택해 주세요.')
    sales,sales_unknown=_sales(reader,spec,stop);aj,aj_unknown=_aj(reader,spec,stop)
    freight=[];freight_unknown=[]
    for method in (('jl','gosok') if spec.carrier=='all' else (spec.carrier,)):
        if spec.company!='all' and spec.company not in reader.company_choices():continue
        fs=ReportSpec(method,spec.freight_basis,spec.start,spec.end,spec.company)
        for missing,target in ((False,freight),(True,freight_unknown)):
            result=freight_collect(reader,fs,stop,missing_date=missing)
            for r in result['rows']:
                check_stop(stop)
                target.append(dict(r,carrier=method,company_id=r['shipping_company'],company=r.get('company_name') or companies.get(r['shipping_company'],'미지정')))
    sale_totals=_groups([r for r in sales if r['state']=='confirmed'],('company_id','customer_id','tax'),'final',('company','customer'))
    fare_totals=_groups([dict(r,fare=str(r['fare'])) for r in freight if r['fare'] is not None],('company_id','carrier'),'fare',('company',))
    pallet_totals=_groups([r for r in aj if r['actual_valid']],('company_id','kind','direction'),'actual',('company',))
    result=dict(spec=spec,created_at=datetime.now().astimezone().isoformat(timespec='seconds'),companies=companies,customers=customers,
        sales=sales,freight=freight,aj=aj,unknown=dict(sales=sales_unknown,freight=freight_unknown,aj=aj_unknown),
        totals=dict(sales=sale_totals,freight=fare_totals,aj=pallet_totals))
    result['token']=token(result);check_stop(stop);return result


def token(snapshot):
    return hashlib.sha256(json.dumps({k:v for k,v in snapshot.items() if k not in ('created_at','token','companies','customers')},default=lambda v:asdict(v),ensure_ascii=False,sort_keys=True).encode('utf-8')).hexdigest()


def read(path,spec,stop=None):
    with opened(path,stop,reader_type=ReportReader) as reader:return collect(reader,spec,stop)


def evidence(path,snapshot,kind,identity,revision,stop=None):
    with opened(path,stop,reader_type=ReportReader) as reader:
        current=collect(reader,snapshot['spec'],stop)
        if current['token']!=snapshot['token']:raise ShippingError('조회 후 자료가 바뀌었습니다. 다시 조회한 뒤 근거를 확인해 주세요. 기존 기록은 보존합니다.')
        if kind not in ('sales','freight','aj') or not any(r['id']==identity and r.get('revision',r.get('version'))==revision for r in (*snapshot[kind],*snapshot['unknown'][kind])):
            raise ShippingError('현재 조회에서 선택한 기록의 근거만 확인할 수 있습니다. 다시 선택해 주세요.')
        if kind=='sales':return dict(record=reader.sales.get(identity),history=reader.sales.history(identity))
        if kind=='aj':
            doc=reader.pallets.document(identity)
            return dict(record=doc,history=reader.pallets.history(identity),files=reader.pallets.files(identity),
                source=reader.pallets.source(identity),warnings=reader.pallets.document_health(doc))
        row=next((r for r in (*snapshot['freight'],*snapshot['unknown']['freight']) if r['id']==identity and r['version']==revision),None)
        if row is None:raise ShippingError('선택한 운임의 연결 근거를 찾지 못했습니다. 다시 조회해 주세요.')
        fs=ReportSpec(row['carrier'],snapshot['spec'].freight_basis,snapshot['spec'].start,snapshot['spec'].end,snapshot['spec'].company)
        return dict(row=row,detail=freight_details(reader,row,fs,stop))
