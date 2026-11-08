"""Parse explicit loading/unloading phrases, retaining vague periods as source notes."""
import re

DAY = r'(?:\d{4}\s*[./-]\s*\d{1,2}\s*[./-]\s*\d{1,2}|\d{1,2}\s*(?:[./-]|월)\s*\d{1,2}\s*일?)'
DAYS = re.compile(r'(?<!\d)'+DAY+r'(?![\dA-Za-z])')
PREFIX = re.compile(r'^\s*('+DAY+r')\s*(?:\(([월화수목금토일])(?:요일)?\)|([월화수목금토일])요일)?')
CLOCK = r'(?:(?:오전|오후)\s*)?\d{1,2}\s*(?::\s*\d{2}|시(?:\s*\d{1,2}\s*분)?)'
RANGE = r'(?:(?:오전|오후)\s*)?\d{1,2}(?:\s*(?::\s*\d{2}|시(?:\s*\d{1,2}\s*분)?))?\s*[~∼～–-]\s*'+CLOCK
WINDOW = re.compile(r'^\s*'+RANGE+r'\s*$')
EXPLICIT_CLOCK = re.compile(r'^\s*\d{2}\s*:\s*\d{2}\s*$')


def arrival_time_value(raw):
    """Approved arrival convention only; manual/loading/visit parsers stay unchanged."""
    from request_classification import TIME,time_value,normalized
    match=TIME.fullmatch(normalized(raw))
    if not match:return ''
    period,hour,_=match.groups();hour=int(hour)
    parsed=time_value(raw)
    if not parsed or period or EXPLICIT_CLOCK.fullmatch(raw) or hour==0 or hour>12:return parsed
    if 1<=hour<=5:return f'{hour+12:02d}'+parsed[2:]
    return parsed if 6<=hour<=11 else ''


def apply_arrival_clock(record,candidates,warnings):
    """Keep literal evidence, reconcile exact arrival clocks, never reduce a window."""
    if not record.unloading_date:return
    from request_classification import DATE,normalized
    from request_dates import PARTIAL
    raw_clocks=[]
    for candidate in candidates.get('unloading_date',()):
        match=DATE.fullmatch(normalized(candidate.value)) or PARTIAL.fullmatch(normalized(candidate.value))
        if match and match.groups()[-1]:raw_clocks.append(match.groups()[-1])
    raw_clocks.extend(c.value for c in candidates.get('unloading_time',()))
    for candidate in candidates.get('arrival_request',()):
        match=re.fullmatch(r'\s*('+CLOCK+r')\s*(?:(?:하차|도착)(?:\s*(?:요망|요청))?|로\s*꼭\s*해주세요)?\s*',candidate.value)
        if match:raw_clocks.append(match.group(1))
    if not raw_clocks:return
    clocks={arrival_time_value(raw) for raw in raw_clocks}
    if '' in clocks or len(clocks)!=1:
        record.unloading_time=''
        warnings.append('unloading_time: 시각이 모호하거나 서로 다릅니다. 날짜와 원문은 유지하고 시각은 확인 필요로 남겼습니다.')
        return
    record.unloading_time=clocks.pop()
    if any(not re.search(r'오전|오후',raw) and not EXPLICIT_CLOCK.fullmatch(raw) and
           1<=int(re.search(r'\d+',raw).group())<=11 for raw in raw_clocks):
        warnings.append('unloading_time: 도착·하차 시각에 승인한 업무 기준(1~5시 오후, 6~11시 오전)을 적용했습니다. OCR 원문은 유지합니다.')


def calendar_prefix(raw):
    """One literal day and weekday; unknown/malformed trailing dates are not repaired."""
    if len(DAYS.findall(raw))!=1:return None
    match=PREFIX.match(raw)
    if not match or raw[match.end():].lstrip().startswith('('):return None
    day,w1,w2=match.groups()
    day=re.sub(r'\s','',day)
    if w1 or w2:
        weekday=w1 or w2
        day+=(' ('+weekday+')') if re.match(r'^\d{4}[./-]',day) else ' '+weekday+'요일'
    return day,raw[match.end():].strip()


def transport_value(raw):
    """An explicit single vehicle kind only; alternatives are still unknown."""
    if re.search(r'(?<![A-Za-z])or(?![A-Za-z])|또는|혹은',raw,re.IGNORECASE):return ''
    if re.search(r'미정|미확정|아님|아니|불가|확인\s*필요|검토|취소|\?',raw):return ''
    kinds=set(re.findall(r'자차|용차',raw))
    # An OCR-damaged alternative can touch a readable kind (e.g. 자자어용차).
    # A substring in an unknown Korean word is insufficient vehicle evidence.
    for match in re.finditer(r'자차|용차',raw):
        prefix=raw[:match.start()]
        if prefix and re.search(r'[가-힣]$',prefix) and not prefix.endswith('톤'):return ''
    return next(iter(kinds)) if len(kinds)==1 else ''


def dispatch_schedule(raw):
    """A dispatch column is loading by default; literal actions override it.

    Multiple alternatives never collapse to the first day. Loading and unloading
    are separated only when each printed date has its own explicit action.
    """
    matches=list(DAYS.finditer(raw));segments=[]
    for n,match in enumerate(matches):
        segment=raw[match.start():matches[n+1].start() if n+1<len(matches) else len(raw)].strip()
        actions=set(re.findall(r'상차|하차',segment))
        if len(actions)>1 or (len(matches)>1 and len(actions)!=1):return {}
        field='unloading_date' if actions=={'하차'} else 'loading_date'
        parsed=calendar_prefix(segment)
        if not parsed:return {}
        day,tail=parsed
        # The printed period stays in candidates; no invented 09:00 or 16:00.
        tail=re.sub(r'\s*[/,]?\s*\d+(?:\.\d+)?\s*톤\s*(?:자차|용차)\s*$','',tail)
        exact=schedule_value(segment if not re.search(r'톤\s*(?:자차|용차)',segment) else day+' '+tail,
                             '하차일' if field=='unloading_date' else '상차일')
        content=exact[0] if exact else day
        segments.append((field,content))
    if len({field for field,_ in segments})!=len(segments):return {}
    return dict(segments)


def schedule_value(raw,kind):
    """Return a date candidate and literal arrival request; never supply a year or hour."""
    match=re.fullmatch(r'\s*('+DAY+r')\s*'
        r'(?:\(([월화수목금토일])(?:요일)?\)|([월화수목금토일])요일)?\s*'
        r'(?:(오전|오후)\s*)?(?:(\d{1,2})\s*(?:시|:)\s*(\d{1,2})?\s*분?)?\s*'
        r'(상차|하차)?\s*',raw)
    if not match:return None
    day,w1,w2,period,hour,minute,action=match.groups()
    if action and action!=('상차' if kind=='상차일' else '하차'):return None
    day=re.sub(r'\s','',day)
    if w1 or w2:
        weekday=w1 or w2
        day+=(' ('+weekday+')') if re.match(r'^\d{4}[./-]',day) else ' '+weekday+'요일'
    clock=((period or '')+' '+hour+(':'+minute if minute else '시')).strip() if hour else ''
    if clock:day+=' '+clock
    return day,(clock+' 하차' if kind=='하차일' and clock else '')
