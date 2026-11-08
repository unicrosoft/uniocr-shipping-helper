"""Pure advisory decisions. No persistence, automatic dispatch, routing API or date writes."""
from dataclasses import dataclass,asdict
from datetime import date,datetime,time,timedelta
from collections.abc import Mapping
from .dispatch_rules import Rules,validate,REGIONS
from .dispatch_regions import recognize
from .shipping_arrival import arrival,arrival_bounds,minute
from .shipping_priority import dispatch_state,valid_day

STATUS_LABELS={'planned':'배차 준비 예정','today':'오늘 배차 필요','due':'지금 배차 확인 필요',
 'insufficient':'배차 판단 정보 부족','received':'배차 접수 완료','unnecessary':'배차 불필요','closed':'완료·취소 출고'}


@dataclass(frozen=True)
class Decision:
    status: str
    day: str = ''
    clock: str = ''
    loading_region: str = ''
    unloading_region: str = ''
    travel_minutes: int | None = None
    lead_minutes: int | None = None
    inferred_loading: str = ''
    conflict: bool = False
    reasons: tuple[str,...] = ()
    gaps: tuple[str,...] = ()
    warnings: tuple[str,...] = ()
    dispatch_state: str = ''

    def data(self):return asdict(self)


@dataclass(frozen=True)
class Policy:
    rules: Rules | None
    now: datetime
    warning: str = ''


def record_row(record):
    if isinstance(record,Mapping):return dict(record)
    fields=('status','shipment_type','loading_date','loading_time','unloading_date','unloading_time',
            'arrival_request','loading_place','unloading_place','urgent')
    row={k:getattr(record,k,'') for k in fields}
    row['dispatch_states']=[{'state':t.state,'excluded':t.excluded} for t in record.tasks if t.title.strip()=='배차 접수']
    return row


def stamp(day,clock):
    if not valid_day(day) or minute(clock) is None:return None
    return datetime.combine(date.fromisoformat(day),time(*map(int,clock.split(':'))))


def adjust_to_work(value,rules):
    """Previous available whole minute; lunch/end are exclusive, every day applies."""
    clock=value.hour*60+value.minute;day=value.date()
    if clock<rules.work_start:
        day-=timedelta(days=1);clock=rules.work_end-1;reason='업무 시작 전 → 전날 업무 종료 직전(1분 단위)'
    elif rules.lunch_start<=clock<rules.lunch_end:
        clock=rules.lunch_start-1;reason='점심시간 → 점심 시작 직전(1분 단위)'
    elif clock>=rules.work_end:
        clock=rules.work_end-1;reason='업무 종료 이후 → 당일 업무 종료 직전(1분 단위)'
    else:return value.replace(second=0,microsecond=0),''
    return datetime.combine(day,time(clock//60,clock%60)),reason


def previous_day(day):
    try:return (date.fromisoformat(day)-timedelta(days=1)).isoformat()
    except (ValueError,TypeError,OverflowError):return ''


def date_only(row):
    """Keep confirmed day-level morning preparation; never invent a loading clock."""
    unloading=valid_day(row.get('unloading_date'));loading=valid_day(row.get('loading_date'))
    if loading and minute(row.get('loading_time')) is not None and row['loading_time']<'12:00':
        return previous_day(loading),'기존 오전 상차의 전날 준비 날짜 유지 · 정확한 권장시각은 보류'
    if unloading and arrival(row).period=='am':return previous_day(unloading),'익일 오전 하차의 전날 준비 · 상차시각은 확정하지 않음'
    return '',''


def evaluate(record,rules,now):
    row=record_row(record);state=dispatch_state(row)
    if row.get('shipment_type')=='visit':return Decision('unnecessary',reasons=('방문출고는 배차 대상에서 제외합니다.',),dispatch_state=state)
    if row.get('status')!='active':return Decision('closed',reasons=('완료·취소 출고는 신규 배차 요청 대상이 아닙니다.',),dispatch_state=state)
    if state in ('done','na'):return Decision('received' if state=='done' else 'unnecessary',reasons=('기존 배차 접수 상태를 사용하며 새 배차 요청을 만들지 않습니다.',),dispatch_state=state)
    if rules is None:return Decision('insufficient',gaps=('배차 규칙 설정 확인 필요',),dispatch_state=state)
    validate(rules)
    if not isinstance(now,datetime) or now.tzinfo is not None:raise ValueError('Local calendar time is required')
    reasons=[];gaps=[];warnings=[];conflict=False
    loading=recognize(row.get('loading_place'));unloading=recognize(row.get('unloading_place'))
    origin_matches=loading.eumseong if rules.origin=='음성권' else loading.province==rules.origin
    route=rules.route(unloading.province if unloading.province in REGIONS else '기타')
    travel=route.maximum if origin_matches and loading.located and unloading.located else None
    if state!='pending':gaps.append('배차 접수 업무 상태 확인 필요')
    if not loading.province or not loading.located:gaps.append('상차지·상차 권역 확인 필요')
    if not unloading.province or not unloading.located:gaps.append('하차지·하차 권역 확인 필요')
    reasons.extend(('상차 권역: '+(loading.province or '미확인')+' · '+loading.reason,
                    '하차 권역: '+(unloading.province or '미확인')+' · '+unloading.reason))
    if travel is None:
        warnings.append('이동시간 미설정 또는 기준 출발권역 불일치 · 하차시간 역산·운송시간 충돌 계산 보류')
    else:reasons.append(f'{rules.origin} 출발 → {unloading.province} 경험 범위 {route.minimum}~{route.maximum}분 · 사용 가능한 상한 {travel}분')
    reasons.append('운송 패턴: '+{'same_day':'당일 상차·당일 하차','overnight':'오후 상차·익일 오전 하차 빈번','review':'확인 필요'}[route.pattern])
    holds=row.get('dispatch_date_holds',())
    held=bool(holds)
    if held:gaps.append('연도 또는 원문 날짜 확인 필요: '+' · '.join(holds))
    load=stamp(row.get('loading_date'),row.get('loading_time'))
    end_day=valid_day(row.get('unloading_date'));clock_info=arrival(row)
    start,end=arrival_bounds(row);stored=minute(row.get('unloading_time'))
    # A consistent explicit scheduled clock is usable; vague text itself never gets a clock.
    if stored is not None and '다름' not in clock_info.reason and ((not row.get('arrival_request')) or
        (start is not None and start<=stored<=end) or
        (start is None and clock_info.period==('am' if stored<720 else 'pm'))):end=stored
    deadline=datetime.combine(date.fromisoformat(end_day),time(end//60,end%60)) if end_day and end is not None else None
    if not valid_day(row.get('loading_date')):warnings.append('상차일 미지정')
    if minute(row.get('loading_time')) is None:warnings.append('상차시간 확인 필요')
    if not end_day:warnings.append('하차일 확인 필요')
    if deadline is None:warnings.append('정확한 하차 마감시각 미확인 · 요청 원문을 보존하며 임의 시각을 만들지 않음')
    if '다름' in clock_info.reason or '확인 필요' in clock_info.reason and row.get('arrival_request'):
        warnings.append(clock_info.reason)
    if route.pattern=='overnight' and load and end_day==load.date().isoformat():
        warnings.append('장거리 당일 하차 요청 예외 · 가능 여부 직접 확인(금지·불가능 판정 아님)')
    inferred=None;candidate=None
    eligible=state=='pending' and not held and loading.province and loading.located and unloading.province and unloading.located
    try:
        if load:
            if eligible:
                if rules.safety_enabled and load.hour*60+load.minute==rules.safety_loading:
                    candidate=datetime.combine(load.date(),time(rules.safety_request//60,rules.safety_request%60))
                    reasons.append(f"{load:%H:%M} 상차 예정 / 안전 권장 규칙 → {candidate:%H:%M} 배차 권장(마감 아님)")
                else:
                    candidate=load-timedelta(minutes=rules.lead)
                    reasons.append(f"{load:%Y-%m-%d %H:%M} 명시 상차 − 기사 섭외 여유 {rules.lead}분")
            if deadline and load>deadline and not held:
                conflict=True;warnings.append('일정 충돌 가능성: 명시 상차가 하차 마감 뒤에 있음')
            if deadline and travel is not None and not held:
                inferred=deadline-timedelta(minutes=travel)
                if load>inferred:
                    conflict=True;warnings.append('일정 충돌 가능성: 명시 상차시각이 이동시간 상한으로 역산한 상차 가능시각보다 늦음 · 원본 일정은 변경하지 않음')
        elif deadline and travel is not None and eligible:
            inferred=deadline-timedelta(minutes=travel);candidate=inferred-timedelta(minutes=rules.lead)
            reasons.append(f"하차 기준 {deadline:%Y-%m-%d %H:%M} − 이동시간 상한 {travel}분 → 상차 가능시각 {inferred:%Y-%m-%d %H:%M}(계산값)")
            reasons.append(f'계산한 상차 가능시각 − 기사 섭외 여유 {rules.lead}분 · 원본 상차일시에 저장하지 않음')
        if candidate is not None:
            candidate,adjustment=adjust_to_work(candidate,rules)
            if adjustment:reasons.append(adjustment)
    except (OverflowError,ValueError):
        candidate=None;gaps.append('설정값과 일정의 날짜 계산 범위 확인 필요')
    reasons.append(f'업무 {rules.work_start//60:02}:{rules.work_start%60:02}~{rules.work_end//60:02}:{rules.work_end%60:02} / 점심 {rules.lunch_start//60:02}:{rules.lunch_start%60:02}~{rules.lunch_end//60:02}:{rules.lunch_end%60:02} / 매일 적용 · 공휴일 자동 이동 없음')
    reasons.append('업무 경험에 따른 권장값이며 도로 소요시간·배차 가능 여부를 보장하지 않습니다. 자동 배차·마감·완료 처리를 하지 않습니다.')
    day=clock=''
    if candidate is not None:
        day=candidate.date().isoformat();clock=candidate.strftime('%H:%M')
        status='due' if candidate<=now else 'today' if candidate.date()==now.date() else 'planned'
    else:
        if not held and state=='pending':day,why=date_only(row);reasons.extend([why] if why else [])
        if not gaps:gaps.append('상차일시 또는 하차 마감시각·적용 가능한 이동시간 확인 필요')
        status='insufficient'
    return Decision(status,day,clock,loading.province,unloading.province,travel if inferred is not None else None,rules.lead if candidate is not None else None,
        inferred.isoformat(timespec='minutes') if inferred else '',conflict,tuple(reasons),tuple(gaps),tuple(warnings),state)
