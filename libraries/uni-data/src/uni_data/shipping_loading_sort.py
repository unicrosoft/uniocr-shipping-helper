"""Confirmed loading/visit schedules for display only; no dispatch calculation or writes."""
from dataclasses import dataclass
from datetime import date,timedelta
from .shipping_arrival import minute
from .shipping_priority import valid_day,_optional,_clock,_registration


@dataclass(frozen=True)
class Schedule:
    day: str
    clock: int | None
    visiting: bool
    overnight: bool
    gaps: tuple[str,...]

    def key(self,row,index):
        registration=_registration(row,index)
        if row.get('status')!='active':return (True,registration)
        # Missing dates are not a fictitious shared date group; retain registration order.
        if not self.day:return (False,_optional(''),0,_clock(None),registration)
        group=0 if self.visiting else 2 if self.overnight else 1
        return (False,_optional(self.day),group,_clock(self.clock),registration)

    def reason(self):
        if not self.day:return '일정 날짜 확인 필요 · 날짜를 만들지 않고 날짜 지정 건 뒤에서 등록순 유지'
        kind='방문출고 · 해당 날짜의 최상단' if self.visiting else '오후 상차·익일 하차 · 해당 상차일의 마지막 그룹' if self.overnight else '일반 상차'
        clock=f'{self.clock//60:02}:{self.clock%60:02}' if self.clock is not None else '시간 확인 필요 · 같은 그룹의 시간 지정 건 뒤'
        return self.day+' · '+kind+' · '+clock+' · 동일 조건은 등록순'


def schedule(row):
    visiting=row.get('shipment_type')=='visit';gaps=[]
    field='visit_date' if visiting else 'loading_date'
    holds=row.get('dispatch_date_holds',())
    day=valid_day(row.get(field)) if field not in holds else ''
    clock=minute(row.get('visit_start' if visiting else 'loading_time'))
    if not day:gaps.append(('방문일' if visiting else '상차일')+' 확인 필요')
    if clock is None:gaps.append(('방문시간' if visiting else '상차시간')+' 확인 필요')
    unloading=valid_day(row.get('unloading_date')) if 'unloading_date' not in holds else ''
    if not visiting and not unloading:gaps.append('하차일 확인 필요')
    overnight=False
    if not visiting and day and unloading and clock is not None and clock>=720:
        try:overnight=date.fromisoformat(unloading)==date.fromisoformat(day)+timedelta(days=1)
        except OverflowError:pass
    return Schedule(day,clock,visiting,overnight,tuple(gaps))
