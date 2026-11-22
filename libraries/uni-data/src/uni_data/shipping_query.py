"""Bounded local inquiry. SQL reads metadata only; existing details load one page."""
from dataclasses import dataclass
from datetime import date,timedelta,datetime
from functools import lru_cache
from contextlib import contextmanager
import json
from .shipping_store import ShippingError,database_read,STATUSES
from .shipping_priority import valid_day
from .jl_dispatch import COMPANIES,METHODS,Confirmation,decode,confirmation_issues,amount

VIEWS={'all':'전체 출고','waiting':'배차 대기','received':'배차 접수','confirmed':'배차 완료','delivered':'배송 완료'}
DATE_BASES={'loading':'상차 예정일','unloading':'하차 예정일','visit':'방문 예정일','registered':'등록일',
            'received':'배차 접수일','confirmed':'배차 완료일','delivered':'배송 완료일'}
PERIODS={'all':'전체 기간','today':'오늘','week':'이번 주','month':'이번 달','last_month':'지난달','custom':'사용자 지정'}
SORTS={'scheduled':'출고 예정일순 · 최근','newest':'최근 등록순','oldest':'오래된 등록순','loading':'상차시간순',
       'arrival':'하차 요청시간순','received':'배차 접수일순','confirmed':'배차 완료일순','delivered':'배송 완료일순'}


@dataclass(frozen=True)
class Inquiry:
    view:str='all'
    query:str=''
    company:str='all'
    method:str='all'
    shipment_type:str='all'
    status:str=''
    date_basis:str='loading'
    start:str=''
    end:str=''
    sort:str='scheduled'
    page:int=0
    page_size:int=100
    unreviewed:bool=False
    scope:str='all'  # Existing selected-day and undated searches remain available.
    day:str=''
    proof_only:bool=False

    def validate(self,companies=None):
        if (self.view not in VIEWS or self.company not in ('all',*(COMPANIES if companies is None else companies)) or self.method not in ('all','na',*METHODS)
            or self.shipment_type not in ('all','general','visit') or self.status not in ('',*STATUSES)
            or self.date_basis not in DATE_BASES or self.sort not in SORTS or self.scope not in ('all','day','undated')
            or type(self.page) is not int or self.page<0 or type(self.page_size) is not int or not 1<=self.page_size<=100
            or not isinstance(self.query,str) or type(self.unreviewed) is not bool or type(self.proof_only) is not bool):
            raise ShippingError('조회 조건을 다시 선택해 주세요.')
        if any(v and not valid_day(v) for v in (self.start,self.end,self.day)) or (self.start and self.end and self.start>self.end):
            raise ShippingError('조회 시작일과 종료일을 확인해 주세요.')


def period_range(period,today):
    if period not in PERIODS:raise ShippingError('조회 기간을 선택해 주세요.')
    if period in ('all','custom'):return ('','')
    if period=='today':return (today.isoformat(),today.isoformat())
    if period=='week':start=today-timedelta(days=today.weekday());end=start+timedelta(days=6)
    elif period=='month':
        start=today.replace(day=1);end=(start.replace(day=28)+timedelta(days=4)).replace(day=1)-timedelta(days=1)
    else:
        end=today.replace(day=1)-timedelta(days=1);start=end.replace(day=1)
    return start.isoformat(),end.isoformat()


def stamp_day(value):
    if not value:return ''
    try:
        if len(value)==10:return valid_day(value)
        return datetime.fromisoformat(value).date().isoformat()
    except (ValueError,TypeError):return ''


def confirmation_warning(payload,fare):
    if not payload:return ''
    try:
        value=decode(Confirmation,json.loads(payload))
        errors=confirmation_issues(value)
        if amount(value.confirmed_fare)!=fare:errors.append('확정 운임 저장값')
        return '정보 확인 필요: '+' · '.join(errors) if errors else ''
    except (ShippingError,ValueError,TypeError):return '정보 확인 필요: 배차 완료 저장값'


@database_read
def fetch(store,spec,*,policy=None):
    return _fetch(store,spec,policy=policy)


@contextmanager
def read_snapshot(store):
    """One consistent read; never commit or roll back a caller's transaction."""
    connection=store.connection
    if connection is None:raise ShippingError('출고 데이터가 닫혀 있습니다.')
    owned=not connection.in_transaction
    if owned:connection.execute('BEGIN')
    try:
        yield
    finally:
        if owned:connection.rollback()  # Read-only snapshot; no business writes.


@database_read
def identifiers(store,spec,*,policy=None):
    """All matching identities in the same order as fetch, without loading BLOBs."""
    with read_snapshot(store):
        return tuple(dict.fromkeys(_fetch(store,spec,policy=policy,identities_only=True)))


@database_read
def undated_identifiers(store,spec):
    """Missing selected-basis dates, with the existing holds/visibility rules.

    No invented interval membership. The caller presents these separately from
    dated totals; all other company/method/status conditions remain in force.
    """
    from dataclasses import replace
    with read_snapshot(store):
        return tuple(dict.fromkeys(_fetch(store,replace(spec,start='',end=''),identities_only=True,missing_date=True)))


def _fetch(store,spec,*,policy=None,identities_only=False,missing_date=False):
    from .reference_data import company_choices
    companies=company_choices(store)
    spec.validate(companies);c=store.connection
    tables={r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    from .shipping_trash import visible_clause
    # Use the existing extension's actual table name rather than assuming its presence.
    from .request_intake import projection
    intake_join,_=projection(c,known_tables=tables)
    archive='request_bundles' in tables
    provenance="COALESCE(json_extract(bundle.classification_json,'$.date_provenance'),'{}')" if archive else "'{}'"
    assignments="COALESCE(intake.assignments_json,'[]')" if intake_join else "'[]'"

    @lru_cache(maxsize=2048)
    def held_dates(loading,unloading,visit,traces,edits):
        from .regional_calendar import date_holds
        from .date_contracts import read_provenance
        row={'loading_date':loading,'unloading_date':unloading,'visit_date':visit}
        parsed=json.loads(traces);assigned=json.loads(edits)
        held=set(date_holds(row,parsed,assigned))
        current=read_provenance(parsed)
        for entry in assigned:
            if entry.get('method')=='reclassification':
                evidence=entry.get('evidence',{})
                for key,value in read_provenance(evidence.get('date_provenance',{})).items():
                    if key in entry.get('fields',()) and evidence.get('proposed',{}).get(key)==row.get(key):current[key]=value
        entry=current.get('visit_date')
        if entry and entry['kind']=='needs_review' and entry['reason']!='missing' and (not visit or visit==entry['value']):held.add('visit_date')
        return held
    def schedule_day(key,loading,unloading,visit,traces,edits):
        if key in held_dates(loading,unloading,visit,traces,edits):return ''
        return valid_day({'loading_date':loading,'unloading_date':unloading,'visit_date':visit}[key])
    from .shipping_arrival import arrival
    c.create_function('inquiry_day',6,schedule_day)
    c.create_function('inquiry_stamp_day',1,stamp_day,deterministic=True)
    c.create_function('inquiry_arrival',2,lambda clock,text:arrival({'unloading_time':clock,'arrival_request':text}).minute,deterministic=True)
    day=lambda key:"inquiry_day('"+key+"',s.loading_date,s.unloading_date,s.visit_date,"+provenance+','+assignments+')'
    base='''SELECT s.id,s.rowid AS registration_order,s.created_at,s.shipping_company,s.dispatch_method,s.shipment_type,s.status,
        s.request_date,s.loading_date AS raw_loading_date,s.unloading_date AS raw_unloading_date,s.visit_date AS raw_visit_date,
        s.loading_time,s.unloading_time,s.arrival_request,
        CASE WHEN EXISTS(SELECT 1 FROM tasks t WHERE t.shipment_id=s.id AND trim(t.title)='배차 접수' AND excluded=0 AND state='pending') THEN 'pending'
             WHEN EXISTS(SELECT 1 FROM tasks t WHERE t.shipment_id=s.id AND trim(t.title)='배차 접수' AND excluded=0 AND state='done') THEN 'done'
             WHEN EXISTS(SELECT 1 FROM tasks t WHERE t.shipment_id=s.id AND trim(t.title)='배차 접수' AND excluded=0 AND state='na') THEN 'na' ELSE 'unknown' END AS receipt_state,
        (SELECT MAX(completed_at) FROM tasks t WHERE t.shipment_id=s.id AND trim(t.title)='배차 접수' AND excluded=0 AND state='done') AS receipt_at,
        jc.shipment_id IS NOT NULL AS confirmed,jc.payload_json AS confirmation_json,jc.confirmed_fare_won,
        CASE WHEN COALESCE(json_extract(jc.payload_json,'$.confirmed_at'),'')!='' THEN json_extract(jc.payload_json,'$.confirmed_at')
             ELSE COALESCE((SELECT MIN(at) FROM jl_events e WHERE e.shipment_id=s.id AND e.action='배차 완료 · 기사 배정 확인'),jc.recorded_at,'') END AS confirmation_at,
        COALESCE(del.completed_at,'') AS delivery_at,
        '''+day('loading_date')+' AS loading_day,'+day('unloading_date')+' AS unloading_day,'+day('visit_date')+''' AS visit_day
        FROM shipments s LEFT JOIN jl_confirmations jc ON jc.shipment_id=s.id
        LEFT JOIN delivery_state del ON del.shipment_id=s.id'''+intake_join+(' LEFT JOIN request_bundles bundle ON bundle.shipment_id=s.id' if archive else '')
    clauses=[visible_clause(c,known_tables=tables)];params=[]
    if spec.query.strip():
        escaped=spec.query.strip().casefold().replace('\\','\\\\').replace('%','\\%').replace('_','\\_')
        clauses.append("(lower(s.id)||char(10)||s.search_text||char(10)||lower(COALESCE(json_extract(jc.payload_json,'$.driver'),'')||char(10)||COALESCE(json_extract(jc.payload_json,'$.vehicle'),'')||char(10)||COALESCE(json_extract(jc.payload_json,'$.phone'),'')) LIKE ? ESCAPE '\\')")
        params.append('%'+escaped+'%')
    for name,value in (('shipping_company',spec.company),('dispatch_method',spec.method),('shipment_type',spec.shipment_type),('status',spec.status)):
        if value not in ('all','','na') or (name=='shipping_company' and value==''):
            clauses.append('s.'+name+'=?');params.append(value)
    if spec.unreviewed:
        clauses.append("intake.state='unreviewed'" if intake_join else '0')
    if spec.proof_only:
        from .proof_review import warning_clause
        clauses.append(warning_clause())
    base+=' WHERE '+' AND '.join(clauses)
    outer=[]
    if spec.method=='na':outer.append("(shipment_type='visit' OR receipt_state='na')")
    if spec.view=='waiting':outer.append("shipment_type='general' AND receipt_state IN ('pending','unknown') AND confirmed=0")
    elif spec.view=='received':outer.append("shipment_type='general' AND receipt_state='done' AND confirmed=0")
    elif spec.view=='confirmed':outer.append('confirmed=1')
    elif spec.view=='delivered':outer.append("delivery_at!=''")
    if spec.scope=='undated':outer.append("request_date='' AND raw_loading_date='' AND raw_unloading_date='' AND (shipment_type!='visit' OR raw_visit_date='')")
    elif spec.scope=='day':
        # Preserve the existing calendar membership definition, including intake and preparation days.
        ids=[r['id'] for r in store.list(on_date=spec.day,dispatch_policy=policy)]
        # Keep this compatibility filter read-only, using a single bound JSON value.
        outer.append('id IN (SELECT value FROM json_each(?))');params.append(json.dumps(ids))
    date_expression={'loading':'loading_day','unloading':'unloading_day','visit':'visit_day','registered':'inquiry_stamp_day(created_at)',
        'received':"CASE WHEN receipt_state='done' THEN inquiry_stamp_day(receipt_at) ELSE '' END",
        'confirmed':'inquiry_stamp_day(confirmation_at)','delivered':'inquiry_stamp_day(delivery_at)'}
    expression=date_expression[spec.date_basis]
    if missing_date:outer.append('COALESCE('+expression+",'')=''")
    for operator,value in (('>=',spec.start),('<=',spec.end)):
        if value:outer.extend([expression+"!=''",expression+operator+'?']);params.append(value)
    where=' WHERE '+' AND '.join(outer) if outer else ''
    sql='WITH inquiry AS ('+base+') '
    if not identities_only:
        count=c.execute(sql+'SELECT COUNT(*) FROM inquiry'+where,params).fetchone()[0]
        page=min(spec.page,max(0,(count-1)//spec.page_size))
    key={'scheduled':"CASE WHEN shipment_type='visit' THEN visit_day ELSE loading_day END",
         'newest':'created_at','oldest':'created_at','loading':'loading_day','arrival':'unloading_day',
         'received':date_expression['received'],'confirmed':date_expression['confirmed'],'delivered':date_expression['delivered']}[spec.sort]
    order=key+"='' ASC,"+key+(' DESC' if spec.sort in ('scheduled','newest','received','confirmed','delivered') else ' ASC')
    if spec.sort in ('scheduled','loading','arrival'):
        clock="NULLIF(loading_time,'')" if spec.sort in ('scheduled','loading') else 'inquiry_arrival(unloading_time,arrival_request)'
        # Visit start belongs to the actual stored visit schedule, never an invented time.
        if spec.sort=='scheduled':clock="CASE WHEN shipment_type='visit' THEN NULLIF((SELECT visit_start FROM shipments WHERE shipments.id=inquiry.id),'') ELSE NULLIF(loading_time,'') END"
        order+=','+clock+' IS NULL ASC,'+clock+' ASC'
    if identities_only:
        return [r['id'] for r in c.execute(sql+'SELECT id FROM inquiry'+where+' ORDER BY '+order+',registration_order ASC',params)]
    metadata=[dict(r) for r in c.execute(sql+'SELECT * FROM inquiry'+where+' ORDER BY '+order+',registration_order ASC LIMIT ? OFFSET ?',[*params,spec.page_size,page*spec.page_size])]
    rows={r['id']:r for r in store.list(identifiers=[r['id'] for r in metadata],dispatch_policy=policy)}
    result=[]
    for data in metadata:
        row=rows[data['id']];row.update(data)
        row['confirmation_warning']=confirmation_warning(data['confirmation_json'],data['confirmed_fare_won'])
        row['inquiry']=True;row['delivery_completed_at']=data['delivery_at']
        row['inquiry_company']=row.get('company_name') or companies[row['shipping_company']]
        receipt={'pending':'미접수','done':'접수','na':'해당 없음','unknown':'접수 확인 필요'}[row['receipt_state']]
        unnecessary=row['shipment_type']=='visit' or row['receipt_state']=='na'
        hint='';row['inquiry_overdue']=False
        if policy is not None and row.get('regional_result'):
            from .regional_calendar import captions
            caption,kind=captions(row,policy.now.date().isoformat(),policy.now)
            row.update(inquiry_recommendation=caption,inquiry_kind=kind,inquiry_reason=row['regional_result']['reason_text'])
            if row['status']=='active' and not unnecessary and row['receipt_state'] in ('pending','unknown') and not row['confirmed']:
                hint=caption
                if caption=='배차 시각 경과':hint='즉시 확인 필요';row['inquiry_overdue']=True
                if row.get('dispatch_day'):hint+=' · '+row['dispatch_day']+' '+(row.get('dispatch_clock') or '시간 미정')
        delivered=('수령' if row['shipment_type']=='visit' else '배송')+(' 완료' if row['delivery_at'] else ' 미확인')
        row['inquiry_status']=' · '.join(part for part in (hint,'배차 해당 없음' if unnecessary else METHODS[row['dispatch_method']]+' '+receipt,
             '배차 완료' if row['confirmed'] else '' if unnecessary else '배차 미확정',delivered) if part)
        result.append(row)
    return {'rows':result,'count':count,'page':page,'page_size':spec.page_size}
