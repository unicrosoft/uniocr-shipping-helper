"""User-confirmed advisory completeness rule. It never fills or changes a record."""
from visit_shipping import is_visit,caption as visit_caption
REQUIRED_INFORMATION = (
    ('loading_date', '상차일'),
    ('loading_time', '상차시간'),
    ('unloading_date', '하차일'),
    ('arrival_request', '도착 요청시간'),
)


def shipment_title(row):
    title=row.get('customer') or '거래처 미확인'
    if is_visit(row):title='[방문출고] '+title
    number,count=row.get('request_row',0),row.get('request_row_count',0)
    if type(number) is int and type(count) is int and 1<=number<=count:title+=f' · 표 {number}행'
    return title


def missing_information(record):
    get = record.get if isinstance(record, dict) else lambda key: getattr(record, key)
    if get('status') != 'active':
        return ()
    required=(('visit_date','방문일'),('visit_start','방문시간')) if is_visit(record) else REQUIRED_INFORMATION
    return tuple(caption for key, caption in required if not get(key).strip())


DISPATCH_TASKS={'배차 필요 여부 확인','배차 접수','차량 및 기사 확인'}

def work_signals(row):
    if row['status']!='active':return ()
    result=[]
    if row['urgent']:result.append('★ 긴급')
    if not is_visit(row) and (row.get('dispatch_needs_review') or any(t in DISPATCH_TASKS for t in row.get('pending_titles',()))):
        result.append('배차 확인 필요')
    if missing_information(row):result.append('일정 미확인')
    return tuple(result)

def next_work(row, *, include_count=True):
    if row['status']!='active':return '완료된 출고' if row['status']=='completed' else '취소된 출고'
    titles=list(row.get('pending_titles',()))
    if is_visit(row):titles=[t for t in titles if t not in DISPATCH_TASKS]
    if row.get('dispatch_on_date') or row.get('morning_dispatch_on_date') or row.get('dispatch_needs_review'):
        titles=sorted(titles,key=lambda t:t not in DISPATCH_TASKS)
    if not titles:return '남은 체크리스트 없음'
    return ' · '.join(titles[:2])+(f' 외 {len(titles)-2}개' if include_count and len(titles)>2 else '')

def arrival_caption(row, *, compact=False):
    if is_visit(row):return '방문 예정 '+visit_caption(row)
    return ('' if compact else '도착 요청 ')+(row['unloading_date'] or '날짜 미확인')+' · '+(row['arrival_request'] or '시간 미확인')


TASK_CAPTIONS={'물품 및 수량 확인':'수량 확인 대기','배차 접수':'배차 접수 확인',
               '차량 및 기사 확인':'차량·기사 확인'}


def priority_work(row, *, limit=2):
    """At most two read-only hints; never invent tasks, deadlines or actual dispatch facts."""
    if row['status']!='active':return ()
    pending=list(row.get('pending_titles',()))
    if is_visit(row):pending=[t for t in pending if t not in DISPATCH_TASKS]
    reasons=set(row.get('date_reasons',()))
    candidates=[]
    def add(rank,text):candidates.append((rank,len(candidates),text))
    changed=row.get('dispatch_needs_review',False)
    if changed:add(0,'배차 일정 변경 확인')
    if not row.get('customer','').strip():add(5,'거래처 확인 필요')
    missing=set(missing_information(row))
    # One useful date issue first; avoid asking for a clock before its date is known.
    schedule=[]
    if is_visit(row):
        for name in ('방문일','방문시간'):
            if name in missing:schedule.append(name)
    if '상차일' in missing:schedule.append('상차일')
    elif '상차시간' in missing:schedule.append('상차시간')
    if '하차일' in missing:schedule.append('하차일')
    elif '도착 요청시간' in missing:schedule.append('도착 요청시간')
    if 'unloading' in reasons:schedule.sort(key=lambda name:name not in ('하차일','도착 요청시간'))
    for i,name in enumerate(schedule):add(10 if i==0 else 50,name+' 확인 필요')
    dispatch=next((title for title in pending if title in DISPATCH_TASKS),None)
    if dispatch and not changed:
        add(15 if row.get('urgent') or row.get('dispatch_on_date') or row.get('morning_dispatch_on_date') or 'unloading' in reasons else 40,
            TASK_CAPTIONS.get(dispatch,dispatch))
    for title in pending:
        if title in DISPATCH_TASKS:continue
        rank=60
        if title=='물품 및 수량 확인':rank=20 if 'loading' in reasons else 35
        elif title=='상차시간 조율' and 'loading' in reasons:rank=22
        elif title=='특이사항 전달 및 확인' and row.get('special','').strip():rank=25
        add(rank,TASK_CAPTIONS.get(title,title))
    result=tuple(dict.fromkeys(text for _,_,text in sorted(candidates)))
    return result if limit is None else result[:limit]


def calendar_caption(row, *, compact=False):
    """Explain existing membership metadata, without changing the calendar query."""
    if row.get('delivery_scope_caption'):return row['delivery_scope_caption']
    from dispatch_calendar import REASON_LABELS
    labels=[]
    for reason in row.get('date_reasons',()):
        if reason=='dispatch':
            labels.append('배차 준비('+('직접 지정' if row.get('dispatch_origin')=='manual' else '권장')+')')
        else:labels.append('접수일' if compact and reason=='received' else REASON_LABELS[reason])
    return ' · '.join(labels)


def card_arrival(row):
    """Only omit the year when it matches the explicitly selected calendar year."""
    from datetime import date
    day=(row.get('visit_date') if is_visit(row) else row.get('unloading_date')) or '날짜 미확인'
    try:
        actual=date.fromisoformat(day)
        selected=date.fromisoformat(row.get('display_day',''))
        if actual.year==selected.year:day=f'{actual.month}/{actual.day}'
    except (ValueError,TypeError):pass
    if is_visit(row):
        start,end=row.get('visit_start',''),row.get('visit_end','')
        return day+' · '+(start+('~'+end if end else '') if start else '시간 미확인')+' 방문'
    return day+' · '+(row.get('arrival_request') or '시간 미확인')


def card_hints(row):
    short={'상차일 확인 필요':'상차일 확인','상차시간 확인 필요':'상차시간 확인',
           '하차일 확인 필요':'하차일 확인','도착 요청시간 확인 필요':'도착시간 확인',
           '거래처 확인 필요':'거래처 확인','배차 필요 여부 확인':'배차 확인',
           '배차 접수 확인':'배차 접수 확인','수량 확인 대기':'수량 확인',
           '배차 일정 변경 확인':'배차 일정 확인','특이사항 전달 및 확인':'특이사항 확인'}
    hints=tuple(dict.fromkeys((*row.get('sort_gaps',()),*priority_work(row))))[:2]
    return ' · '.join(short.get(hint,hint) for hint in hints)


def card_status(row):
    if row.get('priority_label'):return row['priority_label'],row['priority_kind']
    if row['status']=='completed':return '완료','completed'
    if row['status']=='cancelled':return '취소','cancelled'
    signals=work_signals(row)
    if '★ 긴급' in signals:return '긴급','urgent'
    if '일정 미확인' in signals:return '일정 미확인','attention'
    if '배차 확인 필요' in signals:return '배차 미확인','dispatch'
    if is_visit(row):return '방문출고','active'
    return '진행 중','active'
