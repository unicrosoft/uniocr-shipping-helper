"""Read-only action projection over the existing calendar and workflow decisions.

No new persisted states, scheduling inference, or replacement dispatch/proof policy.
The dashboard counts and filters are derived from the very same row memberships.
"""
from collections import defaultdict
from dataclasses import dataclass
import json

from uni_data.shipping_store import database_read
from shipping_summary import missing_information,priority_work
from shipping_priority import dispatch_state,valid_day
from visit_shipping import is_visit

CARDS={
    'dispatch':('배차 준비','접수 전 확인'),
    'delivery':('배송 확인','배송·수령 사용자 확인'),
    'proof':('증빙 미해결','첨부·검수 필요'),
    'schedule':('일정 확인','일정·장소 확인'),
    'closing':('전표 마감','마감 업무 대기'),
    'all':('선택일 일정','확인된 상차·하차·방문 일정'),
}


@database_read
def attach_context(store,rows):
    """Batch only the displayed calendar's metadata; never read source BLOBs."""
    if not rows:return
    identities=json.dumps([r['id'] for r in rows]);args=(identities,)
    metadata={r['id']:dict(r) for r in store.connection.execute('''SELECT s.id,COALESCE(d.completed_at,'') completed_at,
        COALESCE(p.state,'unknown') pallet FROM shipments s LEFT JOIN delivery_state d ON d.shipment_id=s.id
        LEFT JOIN proof_pallets p ON p.shipment_id=s.id WHERE s.id IN (SELECT value FROM json_each(?))''',args)}
    confirmed={r[0] for r in store.connection.execute(
        'SELECT shipment_id FROM jl_confirmations WHERE shipment_id IN (SELECT value FROM json_each(?))',args)}
    tasks=defaultdict(list)
    for entry in store.connection.execute('''SELECT t.shipment_id,t.id,t.title,t.state,t.excluded,p.family
        FROM tasks t LEFT JOIN proof_tasks p ON p.task_id=t.id
        WHERE t.shipment_id IN (SELECT value FROM json_each(?)) ORDER BY t.position''',args):
        tasks[entry['shipment_id']].append(dict(entry))
    # Existing regional metadata already covers loading/unloading date holds.
    # Visit evidence uses the same provenance decoder, including reclassification.
    from uni_data.date_contracts import read_provenance
    from shipping_store import ShippingError
    holds=defaultdict(set);by_id={r['id']:r for r in rows}
    tables={r[0] for r in store.connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    join=' LEFT JOIN request_intakes i ON i.shipment_id=b.shipment_id' if 'request_intakes' in tables else ''
    projection='i.assignments_json' if join else "'[]' AS assignments_json"
    evidence=store.connection.execute('SELECT b.shipment_id,b.classification_json,'+projection+
        ' FROM request_bundles b'+join+' WHERE b.shipment_id IN (SELECT value FROM json_each(?))',args) if 'request_bundles' in tables else ()
    for entry in evidence:
        try:
            provenance=read_provenance(json.loads(entry['classification_json']).get('date_provenance',{}))
            assignments=json.loads(entry['assignments_json'] or '[]')
            row=by_id[entry['shipment_id']]
            for change in assignments:
                if change.get('method')!='reclassification':continue
                evidence=change.get('evidence',{});proposed=evidence.get('proposed',{})
                for key,value in read_provenance(evidence.get('date_provenance',{})).items():
                    if key in change.get('fields',()) and proposed.get(key)==row.get(key):provenance[key]=value
            for key,value in provenance.items():
                if value['kind']=='needs_review' and value['reason']!='missing' and (not row.get(key) or row.get(key)==value['value']):
                    holds[row['id']].add(key)
        except (ValueError,TypeError,AttributeError,KeyError):
            raise ShippingError('업무 현황의 날짜 근거를 읽지 못했습니다. 기존 출고와 원문은 변경하지 않았습니다.') from None
    for row in rows:
        row['dashboard_delivery_at']=metadata[row['id']]['completed_at']
        row['dashboard_pallet']=metadata[row['id']]['pallet']
        row['dashboard_dispatch_confirmed']=row['id'] in confirmed
        row['dashboard_tasks']=tasks[row['id']]
        row['dashboard_date_holds']=tuple(set(row.get('dispatch_date_holds',()))|holds[row['id']])


def schedule_issues(row):
    if row['status']!='active':return ()
    result=[caption+' 확인 필요' for caption in missing_information(row)]
    result.extend(row.get('sort_gaps',()))
    holds=row.get('dashboard_date_holds',row.get('dispatch_date_holds',()))
    titles={'loading_date':'상차일','unloading_date':'하차일','visit_date':'방문일'}
    for key in holds:
        if key in titles and (key=='visit_date')==is_visit(row):result.append(titles[key]+' 근거 확인 필요')
    for key,title in ((('visit_place','방문 장소'),) if is_visit(row) else (('loading_place','상차지'),('unloading_place','하차지'))):
        if not str(row.get(key,'')).strip():result.append(title+' 확인 필요')
    if not is_visit(row) and row.get('regional_result',{}).get('conflict'):result.append('일정 충돌 가능성 확인')
    return tuple(dict.fromkeys(result))


def needs_dispatch(row):
    return (row['status']=='active' and not is_visit(row) and not row.get('dashboard_dispatch_confirmed') and dispatch_state(row)=='pending'
            and bool(row.get('dispatch_on_date') or row.get('morning_dispatch_on_date')))


def needs_delivery(row,day):
    field='visit_date' if is_visit(row) else 'unloading_date'
    due=valid_day(row.get(field))
    return bool(row['status']!='cancelled' and due and due<=day and
                field not in row.get('dashboard_date_holds',row.get('dispatch_date_holds',())) and
                not row.get('dashboard_delivery_at'))


def memberships(row,day):
    result=['all']
    if row['status']=='cancelled':return tuple(result)
    if needs_dispatch(row):result.append('dispatch')
    if needs_delivery(row,day):result.append('delivery')
    if row.get('proof_status',{}).get('warning'):result.append('proof')
    if schedule_issues(row):result.append('schedule')
    if row.get('dashboard_pallet')!='no' and any(t['state']=='pending' and not t['excluded'] and (t['title'].strip()=='전표 마감' or t.get('family')=='slip')
           for t in row.get('dashboard_tasks',())):result.append('closing')
    return tuple(result)


def project(rows,day):
    groups={key:[] for key in CARDS};seen=set()
    for row in rows:
        if row['id'] in seen:continue
        seen.add(row['id'])
        for key in memberships(row,day):groups[key].append(row)
    return groups


@dataclass(frozen=True)
class WorkAction:
    label:str
    target:str
    field:str=''


def actions(row,day):
    if row['status']=='cancelled':return ()
    result=[]
    fields={'상차지':'loading_place','하차지':'unloading_place','상차일':'loading_date','상차시간':'loading_time',
            '하차일':'unloading_date','도착 요청시간':'arrival_request','방문일':'visit_date','방문시간':'visit_start',
            '방문 장소':'visit_place','거래처':'customer'}
    pending_tasks=[t for t in row.get('dashboard_tasks',()) if not t['excluded'] and t['state']=='pending'
                   and not (row.get('dashboard_pallet')=='no' and (t['title'].strip()=='전표 마감' or t.get('family')=='slip'))]
    tasks={}
    for task in pending_tasks:tasks.setdefault(task['title'],task)
    for text in (*priority_work(row,limit=None),*schedule_issues(row)):
        field=next((value for title,value in fields.items() if text.startswith(title)),None)
        if field:action=WorkAction(text,'edit',field)
        elif '충돌' in text or '배차 일정' in text:action=WorkAction(text,'dispatch')
        else:
            title=next((name for name in tasks if name==text or (name=='물품 및 수량 확인' and text=='수량 확인 대기')
                        or (name=='배차 접수' and text=='배차 접수 확인')),None)
            if not title:continue
            if title=='배차 접수':action=WorkAction(text,'dispatch')
            else:action=WorkAction(text,'task',tasks[title]['id'])
        result.append(action)
    if needs_dispatch(row):result.append(WorkAction('배차 준비 확인','dispatch'))
    if needs_delivery(row,day):result.append(WorkAction('수령 확인' if is_visit(row) else '배송 확인','delivery'))
    if row.get('proof_status',{}).get('warning'):result.append(WorkAction('증빙 확인','proof'))
    for task in pending_tasks:
        result.append(WorkAction(task['title'],'task',task['id']))
    unique={}
    for action in result:unique.setdefault((action.target,action.field),action)
    return tuple(unique.values())

