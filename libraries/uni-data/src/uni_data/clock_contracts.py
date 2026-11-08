"""Existing arrival-time convention used by read-only scheduling projections."""
import re

EXPLICIT_CLOCK = re.compile(r'^\s*\d{2}\s*:\s*\d{2}\s*$')


def arrival_time_value(raw):
    """Approved arrival convention only; manual/loading/visit parsers stay unchanged."""
    from .classification_contracts import TIME,time_value,normalized
    match=TIME.fullmatch(normalized(raw))
    if not match:return ''
    period,hour,_=match.groups();hour=int(hour)
    parsed=time_value(raw)
    if not parsed or period or EXPLICIT_CLOCK.fullmatch(raw) or hour==0 or hour>12:return parsed
    if 1<=hour<=5:return f'{hour+12:02d}'+parsed[2:]
    return parsed if 6<=hour<=11 else ''
