"""Prefer a source's printed year; otherwise use the saved intake-year proposal."""
from datetime import date
import re
from request_layout import bounds,clean

PARTIAL=re.compile(r'^(\d{1,2})\s*(?:[./-]|월)\s*(\d{1,2})\s*일?(?:\s*\(([월화수목금토일])(?:요일)?\)|\s*([월화수목금토일])요일)?(?:\s+(.+))?$')
REFERENCE='year_reference_date'
YEAR_DATE=re.compile(r'^\s*\d{4}\s*[년./-]\s*\d')
DATE_FIELDS=('request_date','loading_date','unloading_date','visit_date')
BASIS_CAPTIONS={'explicit':'원문 연도 명시','current_year':'접수 연도 적용','context':'문서 문맥 추정','needs_review':'확인 필요'}


def today():return date.today()


def with_reference(packet):
    from dataclasses import replace
    return packet if REFERENCE in packet.engine else replace(packet,engine={**packet.engine,REFERENCE:today().isoformat()})


def reference_date(packet):
    if REFERENCE not in packet.engine:return today()  # Explicitly requested reclassification of older evidence.
    value=packet.engine[REFERENCE]
    try:
        parsed=date.fromisoformat(value)
        return parsed if parsed.isoformat()==value else None
    except (ValueError,TypeError):return None


def estimated(context):return bool(context) and all(page==-1 and not words for _,page,words in context)


def read_estimates(values):
    if not isinstance(values,dict) or set(values)-{'request_date','loading_date','unloading_date','visit_date'}:raise ValueError('invalid year estimates')
    for value in values.values():
        if not isinstance(value,str) or date.fromisoformat(value).isoformat()!=value:raise ValueError('invalid year reference')
    return dict(values)


def estimate_warning(field,day,reference):
    return f'{field}: 문서에 연도가 없어 접수 기준일 {reference}의 현재 연도 {day[:4]}로 추정했습니다. 원문과 대조해 주세요.'


def source_years(packet,candidates,limits,parse_full,aliases=None,builtin_aliases=None):
    result={s.id:[] for s in packet.sources}
    uncertain=set()
    blocked={}
    for field,choices in candidates.items():
        for c in choices:
            if field in ('request_date','loading_date','unloading_date'):
                day,_=parse_full(c.value)
                if day:result[c.source_id].append((int(day[:4]),c.page,c.words))
                elif YEAR_DATE.match(c.value):uncertain.add(c.source_id)
            else:blocked.setdefault((c.source_id,c.page),set()).update(c.words)
    for source in packet.sources:
        for page in source.pages:
            groups={}
            for i,w in enumerate(page.words):groups.setdefault(w.line,[]).append((i,w))
            for entries in groups.values():
                if bounds(entries)[1]>=limits.get((source.id,page.index),float('inf')):continue
                if any(i in blocked.get((source.id,page.index),()) for i,_ in entries):continue
                raw=clean(' '.join(w.text for _,w in sorted(entries,key=lambda e:e[1].order)))
                day,_=parse_full(raw)
                if day:result[source.id].append((int(day[:4]),page.index,tuple(i for i,_ in entries)))
                elif YEAR_DATE.match(raw):uncertain.add(source.id)
            # A clearly captioned document/order date can be inside a table body.
            # It supplies a year, never a guessed shipping/request date.
            from request_tables import extract_instructions,table_sections,text
            from request_classification import ALIASES,EXTRA_ALIASES
            aliases=aliases if aliases is not None else {**EXTRA_ALIASES,**ALIASES}
            _,excluded=extract_instructions(page,aliases)
            for section in table_sections(page,aliases,excluded,set(aliases) if builtin_aliases is None else builtin_aliases):
                for header,column in zip(section['band'],section['columns']):
                    if re.sub(r'\s','',text(header[0]))!='작업주문일' or header[2]:continue
                    for i,w in column:
                        day,_=parse_full(clean(w.text))
                        if day:result[source.id].append((int(day[:4]),page.index,(i,)))
                        elif YEAR_DATE.match(clean(w.text)):uncertain.add(source.id)
    reference=reference_date(packet)
    if reference:
        for source_id,context in result.items():
            if not context and source_id not in uncertain:result[source_id]=[(reference.year,-1,())]
    return result


def year_boundary(value,reference,field):
    match=PARTIAL.fullmatch(clean(value))
    return bool(reference and reference.month==12 and field in ('loading_date','unloading_date','visit_date')
                and match and int(match.group(1))==1)


def resolve(value,context,parse_full,parse_clock, *, reference=None,field=''):
    day,clock=parse_full(value)
    if day:return day,clock,False
    if year_boundary(value,reference,field):return '','',False
    years={entry[0] for entry in context}
    match=PARTIAL.fullmatch(clean(value))
    if len(years)!=1 or not match:return '','',False
    month,number,weekday1,weekday2,clock=match.groups()
    try:day=date(next(iter(years)),int(month),int(number))
    except ValueError:return '','',False
    weekday=weekday1 or weekday2
    if weekday and '월화수목금토일'[day.weekday()]!=weekday:return '','',False
    if clock and not parse_clock(clock):return '','',False
    return day.isoformat(),parse_clock(clock) if clock else '',True


def provenance(field,value,choices,years,reference,parse_full,parse_clock):
    """Decision evidence, separate from unchanged OCR words and saved date values."""
    contexts=[years.get(c.source_id,[]) for c in choices]
    resolved=[resolve(c.value,context,parse_full,parse_clock,reference=reference,field=field)
              for c,context in zip(choices,contexts)]
    kind=('current_year' if any(used and estimated(context) for (_,_,used),context in zip(resolved,contexts))
          else 'context' if any(used for _,_,used in resolved) else 'explicit') if value else 'needs_review'
    reason=({'explicit':'literal_year','current_year':'intake_year','context':'document_year'}[kind] if value else
            'year_boundary' if any(year_boundary(c.value,reference,field) for c in choices) else
            'missing' if not choices else 'invalid_or_conflicting')
    origins=[];year_evidence=[]
    for c,context,(_,_,used) in zip(choices,contexts,resolved):
        origin={'source_id':c.source_id,'page':c.page,'words':list(c.words),'version':'used'}
        if origin not in origins:origins.append(origin)
        for year,page,words in (() if value and not used else context):
            if page<0:continue
            entry={'source_id':c.source_id,'year':year,'page':page,'words':list(words),'version':'used'}
            if entry not in year_evidence:year_evidence.append(entry)
    return {'kind':kind,'reason':reason,'value':value,'reference_date':reference.isoformat() if reference else '',
            'raw_values':list(dict.fromkeys(c.original_value or c.value for c in choices)),
            'interpreted_values':list(dict.fromkeys(c.value for c in choices)),
            'origins':origins,'year_evidence':year_evidence}


def read_provenance(values):
    from copy import deepcopy
    if not isinstance(values,dict) or set(values)-set(DATE_FIELDS):raise ValueError('invalid date provenance')
    for entry in values.values():
        if not isinstance(entry,dict) or entry.get('kind') not in BASIS_CAPTIONS:raise ValueError('invalid date basis')
        if entry.get('reason') not in ('literal_year','intake_year','document_year','year_boundary','missing','invalid_or_conflicting'):raise ValueError('invalid date reason')
        for key in ('value','reference_date'):
            value=entry.get(key)
            if not isinstance(value,str) or (value and date.fromisoformat(value).isoformat()!=value):raise ValueError('invalid date value')
        for key in ('raw_values','interpreted_values'):
            if not isinstance(entry.get(key),list) or not all(isinstance(v,str) for v in entry[key]):raise ValueError('invalid date inputs')
        for key in ('origins','year_evidence'):
            if not isinstance(entry.get(key),list):raise ValueError('invalid date origins')
            for origin in entry[key]:
                if (not isinstance(origin,dict) or not isinstance(origin.get('source_id'),str) or not re.fullmatch('[0-9a-f]{32}',origin['source_id'])
                    or type(origin.get('page')) is not int or origin['page']<0 or not isinstance(origin.get('words'),list)
                    or not origin['words'] or any(type(i) is not int or i<0 for i in origin['words'])):raise ValueError('invalid date origin')
                if key=='year_evidence' and (type(origin.get('year')) is not int or not 1<=origin['year']<=9999):raise ValueError('invalid context year')
                if origin.get('version')!='used':raise ValueError('invalid OCR version')
    return deepcopy(values)
