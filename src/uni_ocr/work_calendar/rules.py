"""Bounded date projection. No occurrence rows or completion states are generated."""
from calendar import monthrange
from dataclasses import dataclass
from datetime import date, timedelta
from .colors import DEFAULT_COLOR, COLORS


class CalendarError(Exception):
    """User-readable error that never includes document contents or SQL."""


KINDS = {'once':'반복 없음', 'daily':'매일', 'weekly':'매주 지정 요일',
         'monthly':'매월 지정 날짜', 'month_end':'매월 말일', 'bimonthly':'2개월마다 지정 날짜'}
WEEKDAYS = ('월요일','화요일','수요일','목요일','금요일','토요일','일요일')


def day(value):
    try:
        if not isinstance(value,str) or date.fromisoformat(value).isoformat()!=value:
            raise ValueError()
        return date.fromisoformat(value)
    except (TypeError,ValueError):
        raise CalendarError('날짜를 다시 선택해 주세요.') from None


@dataclass(frozen=True)
class Event:
    title: str
    anchor: str
    details: str = ''
    kind: str = 'once'
    weekday: int = 0
    color_key: str = DEFAULT_COLOR

    def validate(self):
        if not isinstance(self.title,str) or not self.title.strip():
            raise CalendarError('일정명을 입력해 주세요.')
        if not isinstance(self.details,str):raise CalendarError('일정 내용을 글자로 입력해 주세요.')
        if not isinstance(self.color_key,str) or self.color_key not in COLORS:
            raise CalendarError('일정의 표시 색상을 다시 선택해 주세요.')
        return self.validate_timing()

    def validate_timing(self):
        day(self.anchor)
        if not isinstance(self.kind,str) or self.kind not in KINDS:raise CalendarError('반복 주기를 다시 선택해 주세요.')
        if type(self.weekday) is not int or not 0<=self.weekday<=6:
            raise CalendarError('반복할 요일을 다시 선택해 주세요.')
        return self


def occurs(event, value, *, missing_day):
    """The caller must supply an explicitly selected missing-day policy."""
    event.validate_timing(); target=day(value); anchor=day(event.anchor)
    if missing_day not in ('skip','last_day'):raise CalendarError('반복 날짜 처리 기준을 확인해 주세요.')
    if target<anchor:return False
    if event.kind=='once':return target==anchor
    if event.kind=='daily':return True
    if event.kind=='weekly':return target.weekday()==event.weekday
    if event.kind=='month_end':return target.day==monthrange(target.year,target.month)[1]
    months=(target.year-anchor.year)*12+target.month-anchor.month
    if event.kind=='bimonthly' and months%2:return False
    wanted=anchor.day
    if missing_day=='last_day':wanted=min(wanted,monthrange(target.year,target.month)[1])
    return target.day==wanted


def dates(event, first, last, *, missing_day):
    """At most the requested inclusive range; safe at date.max."""
    begin,end=day(first),day(last)
    if end<begin:raise CalendarError('조회 날짜 범위를 다시 선택해 주세요.')
    current=max(begin,day(event.anchor))
    while current<=end:
        if occurs(event,current.isoformat(),missing_day=missing_day):yield current.isoformat()
        if current==date.max:break
        current+=timedelta(days=1)


def description(event):
    anchor=day(event.anchor)
    if event.kind=='weekly':return '매주 '+WEEKDAYS[event.weekday]
    if event.kind=='monthly':return f'매월 {anchor.day}일'
    if event.kind=='bimonthly':return f'2개월마다 {anchor.day}일 · 기준 {anchor.year}.{anchor.month:02}'
    return KINDS[event.kind]


def first_date(event,not_before=None):
    begin=max(day(event.anchor),day(not_before) if not_before else day(event.anchor))
    end=min(begin.toordinal()+62,date.max.toordinal())
    return next(dates(event,begin.isoformat(),date.fromordinal(end).isoformat(),missing_day='last_day'),None)
