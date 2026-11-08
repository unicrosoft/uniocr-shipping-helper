"""Visit pickup policy. No clock/date inference and no writes outside the caller transaction."""
import json
from datetime import datetime

SHIPMENT_TYPES={'general':'일반 출고','visit':'방문출고'}
VISIT_COLUMNS=('shipment_type','visit_date','visit_start','visit_end','visit_place','visit_dispatch_snapshot')


def is_visit(record):
    return (record.get('shipment_type','general') if isinstance(record,dict) else getattr(record,'shipment_type','general'))=='visit'


def snapshot(value):
    from shipping_store import ShippingError,TASK_STATES
    if not value:return {}
    try:
        data=json.loads(value)
        if not isinstance(data,dict):raise ValueError()
        for key,entry in data.items():
            if not isinstance(key,str) or set(entry)!= {'state','completed_at'} or entry['state'] not in TASK_STATES or not isinstance(entry['completed_at'],str):raise ValueError()
            if entry['completed_at']:datetime.fromisoformat(entry['completed_at'])
            if bool(entry['completed_at']) != (entry['state']=='done'):raise ValueError()
        return data
    except (ValueError,TypeError,KeyError):
        raise ShippingError('방문출고의 이전 배차 기록을 확인하지 못했습니다. 기존 기록은 변경하지 않았습니다.') from None


def dispatch_task(task,record):
    return task.title.strip()=='배차 접수' or task.id in snapshot(getattr(record,'visit_dispatch_snapshot',''))


def locked_task(task,record):return is_visit(record) and dispatch_task(task,record)


def prepare(record,before):
    """Return exact restored timestamps, retaining a pre-visit state by stable task ID."""
    saved=snapshot(before.visit_dispatch_snapshot if before else '')
    restored={}
    if is_visit(record):
        old={t.id:t for t in before.tasks} if before else {}
        for task in record.tasks:
            if task.title.strip()!='배차 접수' and task.id not in saved:continue
            if task.id not in saved:
                previous=old.get(task.id)
                saved[task.id]={'state':previous.state if previous else 'pending','completed_at':previous.completed_at if previous else ''}
            task.state='na';task.completed_at=''
        record.visit_dispatch_snapshot=json.dumps(saved,ensure_ascii=False,sort_keys=True) if saved else ''
    elif before and is_visit(before):
        for task in record.tasks:
            if task.id in saved:
                task.state=saved[task.id]['state'];task.completed_at=saved[task.id]['completed_at']
                if task.state=='done':restored[task.id]=task.completed_at
        record.visit_dispatch_snapshot=''
    else:record.visit_dispatch_snapshot=''
    return restored


def caption(record):
    get=record.get if isinstance(record,dict) else lambda key:getattr(record,key)
    day=get('visit_date') or '방문일 미확인'
    start,end=get('visit_start'),get('visit_end')
    clock=(start+'~'+end if start and end else start or ('종료 '+end if end else '시간 미확인'))
    return day+' · '+clock
