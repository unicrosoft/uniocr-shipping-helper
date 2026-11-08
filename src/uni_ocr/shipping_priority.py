"""Legacy display adapter and shared eligibility helpers; UI uses regional_calendar ordering."""
from datetime import date,timedelta
from shipping_arrival import arrival,minute

SORT_MODES={'priority':'상차일순','arrival':'도착 요청일시순','registered':'등록순'}


def valid_day(value):
    try:return value if isinstance(value,str) and date.fromisoformat(value).isoformat()==value else ''
    except ValueError:return ''


def dispatch_state(row):
    entries=row.get('dispatch_states',())
    if not isinstance(entries,(tuple,list)) or any(not isinstance(e,dict) for e in entries):return 'unknown'
    states=[e.get('state') for e in entries if not e.get('excluded')]
    if not states or any(s not in ('pending','done','na') for s in states):return 'unknown'
    if 'pending' in states:return 'pending'
    return 'done' if 'done' in states else 'na'


def morning_due(row,on_date):
    day=valid_day(on_date)
    if not day or row.get('status')!='active' or row.get('shipment_type')=='visit' or dispatch_state(row)!='pending':return False
    try:tomorrow=(date.fromisoformat(day)+timedelta(days=1)).isoformat()
    except OverflowError:return False
    return valid_day(row.get('unloading_date'))==tomorrow and arrival(row).period=='am'


def _optional(value):return (not bool(value),value or '')


def _clock(value):return (value is None,value if value is not None else 0)


def _registration(row,index):return (row.get('created_at',''),row.get('registration_order',index))


def information_gaps(row,clock):
    if row.get('shipment_type')=='visit':return ()
    result=[]
    if dispatch_state(row)=='unknown':result.append('배차 접수 업무 상태 확인')
    for key,title in (('loading_date','상차일'),('unloading_date','하차일')):
        if not valid_day(row.get(key)):result.append(title+' 미확인')
    if not str(row.get('loading_place') or '').strip():result.append('상차지 미확인')
    if not str(row.get('unloading_place') or '').strip():result.append('하차지 미확인')
    if not clock.period:result.append('도착 오전·오후 확인')
    if not valid_day(row.get('dispatch_day')):result.append('배차 준비 예정·권장일 없음')
    if row.get('dispatch_needs_review'):result.append('상차 변경 후 배차 예정 재확인')
    return tuple(result)


def ordered(rows,on_date,mode='priority'):
    if mode not in SORT_MODES:raise ValueError('Unknown display sort')
    if not valid_day(on_date):raise ValueError('A confirmed calendar day is required')
    result=[]
    for index,source in enumerate(rows):
        row=dict(source);visiting=row.get('shipment_type')=='visit';closed=row.get('status')!='active'
        clock=arrival(row);state=dispatch_state(row);gaps=information_gaps(row,clock)
        visit_day=valid_day(row.get('visit_date'));unloading=valid_day(row.get('unloading_date'))
        visit_clock=minute(row.get('visit_start',''))
        today_visit=visiting and visit_day==on_date
        today_arrival=not visiting and unloading==on_date
        morning=morning_due(row,on_date)
        preparation=not visiting and state=='pending' and row.get('dispatch_day')==on_date
        if closed:label,kind,group=('완료' if row.get('status')=='completed' else '취소'),'completed' if row.get('status')=='completed' else 'cancelled',9
        elif today_visit:label,kind,group='방문출고','active',0
        elif today_arrival:label,kind,group=('배차 접수 완료' if state=='done' else '배차 불필요' if state=='na' else '긴급 배차' if row.get('urgent') else '배차 확인 필요'),'dispatch',1
        elif morning:label,kind,group='오늘 배차 필요','dispatch',2
        elif not visiting and state=='pending' and row.get('urgent'):label,kind,group='긴급 배차','urgent',3
        elif preparation:label,kind,group='배차 준비 필요','dispatch',4
        elif visiting:label,kind,group='방문출고','active',6
        elif state in ('done','na'):label,kind,group=('배차 접수 완료' if state=='done' else '배차 불필요'),'active',6
        else:label,kind,group=('배차 판단 정보 부족' if gaps else '배차 확인 필요'),'attention' if gaps else 'dispatch',5
        if not closed and not visiting and gaps and not morning and not row.get('urgent') and state not in ('done','na'):
            label,kind='배차 판단 정보 부족','attention'
        reasons=['선택일 '+on_date]
        if today_visit:reasons.append('선택일 방문 · 시작시간순 · 긴급 표시는 순서를 바꾸지 않음')
        elif today_arrival:reasons.append('선택일 도착 · 도착 요청시간순 · 긴급 표시는 순서를 바꾸지 않음')
        elif morning:reasons.append('익일 오전 도착 미배차 · 전날 16:00경 준비 권장(마감 아님)')
        elif preparation:reasons.append('선택일 배차 준비 · '+('직접 지정 우선' if row.get('dispatch_origin')=='manual' else '기존 권장일'))
        elif closed:reasons.append('완료·취소는 항상 마지막')
        else:reasons.append('당일 방문·도착·익일 오전 배차 이후 기존 배차 준비 기준')
        reasons.append('방문출고는 배차 대상 제외' if visiting else '배차 접수: '+{'pending':'미완료','done':'완료','na':'해당 없음','unknown':'확인 필요'}[state])
        if not visiting:reasons.append(clock.reason+' · 정확한 시간이 없으면 임의 시각을 사용하지 않음')
        if row.get('dispatch_day'):reasons.append('기존 배차 준비: '+row['dispatch_day']+' '+(row.get('dispatch_clock') or '시간 미정')+' · '+row.get('dispatch_origin',''))
        if gaps:reasons.append('배차 판단 정보 부족: '+' · '.join(gaps))
        reasons.append('상·하차지 입력 여부만 확인 · 이동시간·마감시간 계산 없음')
        row.update(priority_label=label,priority_kind=kind,priority_reason='\n'.join(reasons),priority_gaps=gaps)
        registration=_registration(row,index)
        if mode=='registered':key=(closed,registration)
        elif mode=='arrival':key=(closed,_optional(visit_day if visiting else unloading),_clock(visit_clock if visiting else clock.minute),registration)
        elif group in (0,1,2):key=(group,_clock(visit_clock if group==0 else clock.minute),registration)
        elif closed:key=(group,registration)
        else:
            key=(group,_optional(valid_day(row.get('dispatch_day'))),_clock(minute(row.get('dispatch_clock',''))),
                 _optional(valid_day(row.get('loading_date'))),_clock(minute(row.get('loading_time',''))),
                 _optional(unloading),_clock(clock.minute),registration)
        result.append((key,row))
    return [row for _,row in sorted(result,key=lambda value:value[0])]
