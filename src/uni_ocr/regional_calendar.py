"""Read-only adapter from regional decisions to existing calendar/list metadata."""
from datetime import date,datetime,timedelta
from math import ceil
from types import SimpleNamespace
from regional_dispatch import evaluate,stamp
from shipping_arrival import arrival,minute
from shipping_priority import valid_day


def horizon(policy):
    if policy.rules is None:return 1
    rules=policy.rules
    maximum=max((r.maximum or 0 for r in rules.routes),default=0)
    return ceil(max(maximum+rules.lead,rules.safety_loading-rules.safety_request)/1440)+2


def future_day(day,policy):
    try:return (date.fromisoformat(day)+timedelta(days=horizon(policy))).isoformat()
    except OverflowError:return date.max.isoformat()


def date_holds(row,traces,assignments):
    from request_dates import read_provenance
    from shipping_store import ShippingError
    try:
        current=read_provenance(traces)
        if not isinstance(assignments,list):raise ValueError()
        for item in assignments:
            if not isinstance(item,dict) or item.get('method')!='reclassification':continue
            evidence=item.get('evidence',{});proposed=evidence.get('proposed',{})
            more=read_provenance(evidence.get('date_provenance',{}))
            for key,entry in more.items():
                if ((key in item.get('fields',()) and proposed.get(key)==row.get(key)) or
                    (entry['reason']=='year_boundary' and not row.get(key))):current[key]=entry
        return tuple(key for key,entry in current.items() if key in ('loading_date','unloading_date')
            and entry['kind']=='needs_review' and entry['reason']!='missing' and (not row.get(key) or row.get(key)==entry['value']))
    except (ValueError,TypeError,AttributeError,KeyError) as exc:
        raise ShippingError('배차 판단에 필요한 날짜 근거를 확인하지 못했습니다. 원문과 기존 날짜는 변경하지 않았습니다.') from exc


def annotate(row,plan,policy):
    result=evaluate(row,policy.rules,policy.now);data=result.data()
    manual=bool(plan and plan.day and row.get('status')=='active' and row.get('shipment_type')!='visit')
    day,clock=(plan.day,plan.clock) if manual else (result.day,result.clock)
    reason=list(result.reasons)
    if result.gaps:reason.append('정보 부족: '+' · '.join(result.gaps))
    reason.extend(result.warnings)
    if policy.warning:reason.append(policy.warning)
    if manual:
        reason.append('직접 지정: '+day+' '+(clock or '시간 미정')+' · 기존 지정 우선, 계산 권장은 별도 표시')
    if plan and plan.day:
        data['saved_manual_day'],data['saved_manual_clock']=plan.day,plan.clock
        from dispatch_plan import needs_review
        if needs_review(SimpleNamespace(**row),plan):
            data['schedule_changed']=True
            reason.append('상차 일정이 바뀌었습니다. 직접 지정한 배차 예정일시를 다시 확인해 주세요.')
    data['reason_text']='\n'.join(reason)
    data['manual']=manual
    row.update(regional_result=data,dispatch_day=day,dispatch_clock=clock,
        dispatch_origin='manual' if manual else 'recommended' if day else '')
    return row


def captions(row,on_date,now):
    result=row['regional_result'];day=row.get('dispatch_day','');clock=row.get('dispatch_clock','')
    if row.get('status')!='active':return ('완료' if row['status']=='completed' else '취소'),'completed' if row['status']=='completed' else 'cancelled'
    if row.get('shipment_type')=='visit':return '방문출고','active'
    if result['status']=='received':return '배차 접수 완료','active'
    if result['status']=='unnecessary':return '배차 불필요','active'
    due=stamp(day,clock)
    if due is not None:
        if due<=now:return '배차 시각 경과','attention'
        prefix='오늘 ' if day==now.date().isoformat() else day[5:].replace('-','/')+' '
        return prefix+clock+(' 지정' if result['manual'] else ' 권장'),'dispatch'
    if day==on_date and row.get('morning_dispatch_on_date'):return '오늘 배차 필요','dispatch'
    return '배차 판단 정보 부족','attention'


def detail_text(row,now):
    result=row['regional_result'];label,_=captions(row,row.get('display_day',''),now)
    lines=[label]
    if result['day']:lines.append('권장: '+result['day']+' '+(result['clock']+'경' if result['clock'] else '시각 확인 필요'))
    if result['manual']:lines.append('직접 지정: '+row['dispatch_day']+' '+(row['dispatch_clock'] or '시간 미정'))
    elif result.get('saved_manual_day'):lines.append('보존된 직접 지정: '+result['saved_manual_day']+' '+result['saved_manual_clock'])
    if not result['day']:lines.append('정확한 권장시각 제안 없음')
    if result.get('schedule_changed'):lines.append('상차 일정 변경 · 직접 지정을 다시 확인해 주세요.')
    if result['conflict']:lines.append('일정 충돌 가능성 · 원본 일정 유지')
    return '\n'.join(lines)


def ordered(rows,on_date,mode,now):
    from shipping_priority import _clock,_optional,_registration
    from shipping_loading_sort import schedule
    if mode not in ('priority','arrival','registered'):raise ValueError('Unknown display sort')
    pairs=[]
    for index,source in enumerate(rows):
        row=dict(source);closed=row['status']!='active';visiting=row['shipment_type']=='visit'
        scheduled=schedule(row)
        arrival_clock=minute(row.get('visit_start')) if visiting else arrival(row).minute
        registration=_registration(row,index)
        if mode=='registered':key=(closed,registration)
        elif mode=='arrival':key=(closed,_optional(valid_day(row.get('visit_date') if visiting else row.get('unloading_date'))),_clock(arrival_clock),registration)
        else:key=scheduled.key(row,index)
        if closed:sort_reason='완료·취소는 마지막 · 등록순 유지'
        elif mode=='priority':sort_reason=scheduled.reason()
        elif mode=='registered':sort_reason='등록순 · 기존 등록 정보 사용'
        else:sort_reason='도착 요청일시순 · 정확한 시각 미정은 뒤'
        label,kind=captions(row,on_date,now)
        row.update(priority_label=label,priority_kind=kind,priority_reason=row['regional_result']['reason_text'],
            priority_gaps=tuple(row['regional_result']['gaps']),regional_caption=detail_text(row,now),
            sort_gaps=scheduled.gaps if not closed else (),sort_overnight=scheduled.overnight,
            sort_reason=sort_reason)
        pairs.append((key,row))
    return [r for _,r in sorted(pairs,key=lambda pair:pair[0])]
