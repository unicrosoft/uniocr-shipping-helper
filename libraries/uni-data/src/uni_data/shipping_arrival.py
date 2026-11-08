"""Read-only arrival interpretation for display ordering. Never rewrites stored text."""
from dataclasses import dataclass
import re
import unicodedata


@dataclass(frozen=True)
class Arrival:
    minute: int | None = None
    period: str = ''
    reason: str = '정확한 도착시간 확인 필요'


CLOCK=r'(?:(?:오전|오후)\s*)?\d{1,2}(?::\s*\d{1,2}|시(?:\s*\d{1,2}\s*분)?)'
LEFT=r'(?:(?:오전|오후)\s*)?\d{1,2}(?::\s*\d{1,2}|시(?:\s*\d{1,2}\s*분)?)?'
SUFFIX=r'\s*(?:까지\s*)?(?:(?:도착|하차)(?:\s*(?:요청|예정|요망))?)?\s*'
WINDOW=re.compile(r'('+LEFT+r')\s*[~∼～–-]\s*('+CLOCK+r')'+SUFFIX)
EXACT=re.compile(r'('+CLOCK+r')'+SUFFIX)
PERIOD=re.compile(r'(오전|오후)(?:\s*(?:중(?:\s*(?:도착|하차))?|도착|하차)(?:\s*(?:요청|예정|요망))?)?')


def minute(value):
    if not isinstance(value,str) or not re.fullmatch(r'\d{2}:\d{2}',value):return None
    hour,clock=map(int,value.split(':'))
    return hour*60+clock if hour<24 and clock<60 else None


def _clock(raw,inherit=''):
    from .clock_contracts import arrival_time_value
    raw=raw.strip()
    if inherit and not re.search('오전|오후',raw):raw=inherit+' '+raw
    if re.fullmatch(r'(?:오전|오후)?\s*\d{1,2}',raw):raw+='시'
    return minute(arrival_time_value(raw))


def _period(value):return 'am' if value<720 else 'pm'


def arrival(row):
    raw=unicodedata.normalize('NFKC',str(row.get('arrival_request') or '')).strip()
    stored=minute(row.get('unloading_time',''))
    if not raw:
        return Arrival(stored,_period(stored),'저장된 하차 예정시각') if stored is not None else Arrival()
    period=PERIOD.fullmatch(raw)
    if period:
        value='am' if period[1]=='오전' else 'pm'
        if stored is not None and _period(stored)!=value:return Arrival(reason='도착 요청의 오전·오후와 하차 예정시각이 다름 · 확인 필요')
        return Arrival(None,value,'오전·오후 표현만 확인됨 · 정확한 시각은 미정')
    window=WINDOW.fullmatch(raw)
    if window:
        first,last=window.group(1,2)
        explicit=re.match(r'(오전|오후)',first)
        reverse=re.match(r'(오전|오후)',last)
        start=_clock(first,reverse[1] if reverse and not explicit else '')
        end=_clock(last,explicit[1] if explicit and not reverse else '')
        if start is None or end is None or end<start:return Arrival(reason='도착시간 범위 확인 필요')
        period=_period(start) if _period(start)==_period(end) else ''
        if stored is not None and not start<=stored<=end:return Arrival(reason='도착 요청 범위와 하차 예정시각이 다름 · 확인 필요')
        return Arrival(start,period,'도착 요청 범위의 시작시각'+(' · 오전·오후에 걸친 범위' if not period else ''))
    exact=EXACT.fullmatch(raw)
    if not exact:return Arrival(reason='도착 요청의 정확한 시각 또는 오전·오후 확인 필요')
    value=_clock(exact[1])
    if value is None:return Arrival(reason='도착 요청시각의 오전·오후 확인 필요')
    period=_period(value)
    if stored is not None and stored!=value:
        return Arrival(None,period if period==_period(stored) else '', '도착 요청시각과 하차 예정시각이 다름 · 확인 필요')
    reason='명시된 도착 요청시각'
    if not re.search('오전|오후',exact[1]) and not re.fullmatch(r'\d{2}:\d{2}',exact[1]):reason+=' · 기존 업무 시각 기준 적용'
    return Arrival(value,period,reason)


def arrival_bounds(row):
    """Numeric request range only; never assigns a clock to vague AM/PM text."""
    result=arrival(row)
    if result.minute is None:return None,None
    raw=unicodedata.normalize('NFKC',str(row.get('arrival_request') or '')).strip()
    window=WINDOW.fullmatch(raw)
    if not window:return result.minute,result.minute
    explicit=re.match(r'(오전|오후)',window[1]);reverse=re.match(r'(오전|오후)',window[2])
    end=_clock(window[2],explicit[1] if explicit and not reverse else '')
    return result.minute,end
