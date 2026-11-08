"""Read-only calendar: original dates, effective preparation, next-morning dispatch."""
from dataclasses import dataclass
from datetime import date,timedelta
from types import SimpleNamespace
from .dispatch_plan import validate_extension,decode_plan,suggest,needs_review


PLAN_COLUMNS=('shipment_id','day','clock','loading_date','loading_time','revision','created_at','updated_at')
REASON_LABELS={'request':'요청일','loading':'상차일','unloading':'하차일','dispatch':'배차 준비','received':'요청서 접수일','visit':'방문일','morning_dispatch':'익일 오전 도착 배차 준비'}


@dataclass(frozen=True)
class DayQuery:
    clause: str
    values: tuple
    join: str = ''
    projection: str = ''


def plan_projection(connection,known_tables=None):
    if not validate_extension(connection,known_tables=known_tables):return '',''
    return (' LEFT JOIN dispatch_plans cal ON cal.shipment_id=s.id',
        ''.join(',cal.'+name+' AS cal_'+name for name in PLAN_COLUMNS))


def query_for_day(connection,on_date, *, known_tables=None,policy=None):
    # Date-index candidate unions avoid loading every shipment or reading plans per row.
    parts=['SELECT id FROM shipments WHERE '+column+'=?' for column in ('request_date','loading_date','unloading_date')]
    values=[on_date]*3
    parts.append("SELECT id FROM shipments WHERE shipment_type='visit' AND visit_date=?")
    values.append(on_date)
    try:next_day=(date.fromisoformat(on_date)+timedelta(days=1)).isoformat()
    except (ValueError,TypeError,OverflowError):next_day=''
    if next_day:
        parts.append("SELECT id FROM shipments WHERE loading_date=? AND status='active'")
        values.append(next_day)
        parts.append("SELECT id FROM shipments WHERE unloading_date=? AND status='active' AND shipment_type='general'")
        values.append(next_day)
    if policy is not None:
        from .regional_calendar import future_day
        end=future_day(on_date,policy)
        for column in ('loading_date','unloading_date'):
            parts.append("SELECT id FROM shipments WHERE "+column+" BETWEEN ? AND ? AND status='active' AND shipment_type='general'")
            values.extend((on_date,end))
    join=projection=''
    from .request_intake import validate_extension as validate_intake
    if (validate_intake(connection) if known_tables is None else 'request_intakes' in known_tables):
        parts.append('SELECT shipment_id FROM request_intakes WHERE received_day=?')
        values.append(on_date)
    join,projection=plan_projection(connection,known_tables)
    if join:
        parts.append('SELECT shipment_id FROM dispatch_plans WHERE day=?')
        values.append(on_date)
    return DayQuery('s.id IN ('+' UNION '.join(parts)+')',tuple(values),join,projection)


def effective_preparation(record,plan):
    from .visit_shipping import is_visit
    if is_visit(record):return '','',''
    if record.status!='active':return '','',''
    if plan and plan.day:return plan.day,plan.clock,'manual'
    recommendation=suggest(record)
    return recommendation.day,recommendation.clock,'recommended' if recommendation.day else ''


def annotate_day(rows,on_date,policy=None):
    result=[]
    for row in rows:
        plan=decode_plan({name:row['cal_'+name] for name in PLAN_COLUMNS}) if row.get('cal_shipment_id') is not None else None
        for name in PLAN_COLUMNS:row.pop('cal_'+name,None)
        record=SimpleNamespace(status=row['status'],loading_date=row['loading_date'],loading_time=row['loading_time'],shipment_type=row.get('shipment_type','general'))
        day,clock,origin=effective_preparation(record,plan)
        if policy is not None:
            from .regional_calendar import annotate
            annotate(row,plan,policy)
            day,clock,origin=row['dispatch_day'],row['dispatch_clock'],row['dispatch_origin']
        reasons=[key for key,column in [('request','request_date'),('loading','loading_date'),('unloading','unloading_date')] if row[column]==on_date]
        if row.get('shipment_type')=='visit' and row.get('visit_date')==on_date:reasons.append('visit')
        if day==on_date:reasons.append('dispatch')
        if row.get('received_day')==on_date:reasons.append('received')
        from .shipping_priority import morning_due
        morning=morning_due(row,on_date) and (policy is None or not row.get('dispatch_date_holds'))
        if morning:reasons.append('morning_dispatch')
        if not reasons:continue  # Broader indexed candidates still pass the existing exact recommendation rule.
        row.update(dispatch_day=day,dispatch_clock=clock,dispatch_origin=origin,dispatch_on_date=day==on_date,
                   dispatch_needs_review=needs_review(record,plan),morning_dispatch_on_date=morning,date_reasons=tuple(reasons))
        result.append(row)
    return result


def preparation_caption(row):
    if row.get('regional_result'):
        if row.get('dispatch_on_date'):
            manual=row['dispatch_origin']=='manual'
            clock=(row['dispatch_clock'] if manual else row['dispatch_clock']+'경') if row['dispatch_clock'] else '시간 미정' if manual else '시각 확인 필요'
            return '배차 준비 · '+('직접 지정' if manual else '권장')+' '+clock+(' · 일정 확인' if row.get('dispatch_needs_review') else '')+' · 마감 아님'
        if row.get('morning_dispatch_on_date'):return '익일 오전 하차 · 배차 준비 날짜 · 정확한 시각 확인 필요'
        return ''
    if row.get('morning_dispatch_on_date'):return '오늘 배차 필요 · 익일 오전 도착 · 16:00경 준비 권장(마감 아님)'
    if not row.get('dispatch_on_date'):return ''
    kind='직접 지정' if row['dispatch_origin']=='manual' else '권장'
    clock=row['dispatch_clock'] or '시간 미정'
    if row['dispatch_origin']=='recommended':clock+='경'
    return '배차 준비 · '+kind+' '+clock+(' · 일정 확인' if row.get('dispatch_needs_review') else '')


def reason_caption(row):
    return ' · '.join(REASON_LABELS[key] for key in row.get('date_reasons',()))
