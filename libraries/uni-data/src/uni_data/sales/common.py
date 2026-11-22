"""Detached sales values; exact existing shipment math, no GUI or default paths."""
from copy import deepcopy
from datetime import date,datetime
import hashlib,json
from ..shipping_store import ShippingError,STATUSES
from .. import shipment_calculation as calc

PROFILE=1
STATES=('draft','confirmed','cancelled')
MAX_JSON=4*1024*1024
PARTIES=('company_id','customer_id','place_id','company_name','customer_name','place_name','place_address','company_business','customer_business','company_state','customer_state','company_active','customer_active')
SOURCE=('id','version','parties','status','dates','loading_place','unloading_place','items','calculation','documents')
DATES=('loading_date','unloading_date','visit_date')
LINE=('key','original','name','specification','quantity','unit','unit_price','manual_amount','tax','note','calculated','final')
FIELDS=('profile','source_id','basis','parties','day','lines','memo','state','reason','confirmed_at','first_confirmed_at','reactivation','checked_basis')


def text(value):
    if not isinstance(value,str)or '\0'in value:raise ShippingError('판매 입력 내용을 다시 확인해 주세요. 입력은 유지합니다.')
    return value


def pack(value):
    try:
        raw=json.dumps(value,ensure_ascii=False,sort_keys=True,allow_nan=False)
        if len(raw.encode('utf-8'))>MAX_JSON:raise ValueError()
        return raw
    except (ValueError,TypeError,OverflowError,UnicodeError,RecursionError):
        raise ShippingError('판매 기록의 내용이 너무 크거나 올바르지 않습니다. 입력은 유지합니다.') from None


def unpack(raw):
    try:
        if not isinstance(raw,str)or len(raw.encode('utf-8'))>MAX_JSON:raise ValueError()
        value=json.loads(raw,parse_constant=lambda _:(_ for _ in()).throw(ValueError()))
        if not isinstance(value,dict):raise ValueError()
        return value
    except (ValueError,TypeError,UnicodeError,RecursionError):raise ShippingError('판매 저장값을 확인하지 못했습니다. 기존 자료는 보존합니다.') from None


def day(raw,optional=True):
    text(raw)
    if not raw and optional:return ''
    value=raw.replace('.','-')
    try:
        if date.fromisoformat(value).isoformat()!=value:raise ValueError()
    except ValueError:raise ShippingError('판매일을 연도·월·일까지 직접 선택해 주세요.') from None
    return value


def fingerprint(source):
    return hashlib.sha256(pack({k:v for k,v in source.items()if k!='version'}).encode('utf-8')).hexdigest()


def line_keys(source):
    lines=(source['calculation']or{}).get('lines',[])
    return [lines[i]['key']if i<len(lines)else'legacy-'+str(i)for i in range(len(source['items']))]


def parties(value):
    if not isinstance(value,dict)or set(value)!=set(PARTIES):raise ValueError()
    for key,v in value.items():
        if key.endswith('_active'):
            if type(v)is not bool:raise ValueError()
        else:text(v)


def source(value):
    if not isinstance(value,dict)or set(value)!=set(SOURCE)or type(value['version'])is not int or value['version']<1:raise ValueError()
    for key in ('id','status','loading_place','unloading_place'):text(value[key])
    if not value['id']or value['status']not in STATUSES:raise ValueError()
    parties(value['parties'])
    if set(value['dates'])!=set(DATES):raise ValueError()
    for v in value['dates'].values():
        if day(v)!=v:raise ValueError()
    if not isinstance(value['items'],list):raise ValueError()
    for item in value['items']:
        if not isinstance(item,dict)or set(item)!=set(calc.ITEM):raise ValueError()
        for v in item.values():text(v)
    calc.validate(value['calculation'],value['items'])
    if not isinstance(value['documents'],list):raise ValueError()
    for d in value['documents']:
        if not isinstance(d,dict)or set(d)!={'id','name','sha256'}:raise ValueError()
        for v in d.values():text(v)


def validate(value,*,edited=False):
    try:
        if not isinstance(value,dict)or set(value)!=set(FIELDS)or type(value['profile'])is not int or value['profile']!=PROFILE:raise ValueError()
        source(value['basis']);parties(value['parties'])
        for k in ('source_id','day','memo','state','reason','confirmed_at','first_confirmed_at','checked_basis'):text(value[k])
        if value['source_id']!=value['basis']['id']or value['state']not in STATES or day(value['day'])!=value['day']or type(value['reactivation'])is not bool:raise ValueError()
        for key in ('confirmed_at','first_confirmed_at'):
            if value[key]and datetime.fromisoformat(value[key]).tzinfo is None:raise ValueError()
        if value['checked_basis']and (len(value['checked_basis'])!=64 or any(c not in '0123456789abcdef'for c in value['checked_basis'])):raise ValueError()
        if not isinstance(value['lines'],list)or len(value['lines'])!=len(value['basis']['items']):raise ValueError()
        if [l['key']for l in value['lines']]!=line_keys(value['basis']):raise ValueError()
        for l in value['lines']:
            if set(l)!=set(LINE)or set(l['original'])!=set(calc.ITEM)or l['tax']not in calc.TAX:raise ValueError()
            for k,v in l.items():
                if k=='original':
                    for x in v.values():text(x)
                else:text(v)
        pack(value)
        if value['state']in ('confirmed','cancelled')and not edited:
            if issues(value):raise ValueError()
            for l in value['lines']:
                a=amounts(l)
                if l['calculated']!=a['calculated']or l['final']!=a['final']:raise ValueError()
        if value['state']in ('confirmed','cancelled')and(not value['confirmed_at']or not value['first_confirmed_at']):raise ValueError()
        if value['state']=='cancelled'and not value['reason'].strip():raise ValueError()
    except (KeyError,ValueError,TypeError,AttributeError,ShippingError,RecursionError):
        raise ShippingError('판매 기록의 연결·품목·저장값이 올바르지 않습니다. 기존 자료는 보존합니다.') from None


def amounts(line):
    return calc.calculate(dict(name=line['name'],quantity=line['quantity'],unit=line['unit'],specification=line['specification']),None,line['unit_price'],line['manual_amount'])


def issues(value):
    result=[];p=value['parties']
    if not p['company_id']or not p['customer_id']:result.append('우리 업체·거래처를 원래 출고에서 명시적으로 연결해 주세요.')
    if not value['day']:result.append('판매일을 직접 선택해 주세요. 예정일은 참고입니다.')
    if not value['lines']:result.append('판매할 품목이 없습니다.')
    for i,l in enumerate(value['lines'],1):
        if not l['name'].strip():result.append(str(i)+'행 품목명을 확인해 주세요.')
        try:amounts(l)
        except ShippingError as exc:result.append(str(i)+'행: '+str(exc))
    if any(p[k]!=value['basis']['parties'][k]for k in ('company_id','customer_id')):result.append('거래처/업체가 바뀌었습니다. 현재 출고 후보를 다시 비교해 주세요.')
    return result


def candidate(snapshot):
    rows=(snapshot['calculation']or{}).get('lines',[]);lines=[]
    for i,item in enumerate(snapshot['items']):
        applied=rows[i]['applied']if i<len(rows)else None
        # Only previously applied values are candidates. Current catalog prices
        # and unconfirmed calculation proposals never silently become sales.
        a=applied or{}
        lines.append(dict(key=line_keys(snapshot)[i],original=deepcopy(item),name=item['name'],specification=item['specification'],quantity=item['quantity'],unit=item['unit'],unit_price=a.get('unit_price',''),manual_amount=a.get('manual_amount',''),tax=a.get('tax','unknown'),note=a.get('note',''),calculated='',final=''))
    return dict(profile=PROFILE,source_id=snapshot['id'],basis=deepcopy(snapshot),parties=deepcopy(snapshot['parties']),day='',lines=lines,memo='',state='draft',reason='',confirmed_at='',first_confirmed_at='',reactivation=False,checked_basis='')
