"""Review-only address suggestions from warnings, never inferred shipping values."""
import re
from request_tables import blocks,text
from request_layout import bounds

SUGGESTIONS='unloading_place_suggestion'
CAPTION='하차지 후보 · 확인 필요'
ROAD=re.compile(r'[가-힣0-9·.]+(?:대로|로|길)\s*\d+(?:-\d+)?(?!\d)')
REGION=re.compile(r'서울|부산|대구|인천|광주|대전|울산|세종|경기|강원|충북|충남|전북|전남|경북|경남|제주|[가-힣]{2,}(?:시|군|구|읍|면|동)')
OTHER_ROLE=re.compile(r'상차|출발지|반품|청구|세금|사업자|발신|발주|문의|본사|회수|주소\s*변경')
COMPANY=re.compile(r'(?:산업|유통|상사|물류|주식회사|㈜|센터|창고|공장)')


def suggestions(page,excluded,instructions):
    """Require a region and a road number in the existing warnings/footer area.

    Keep source word indices. Do not include phone continuation lines, combine
    different destinations, or reuse explicitly assigned/custom-label values.
    """
    assigned={i for v in instructions if v.field!='special' for i in v.words}
    groups=[[e for e in g if e[0] in excluded and e[0] not in assigned] for g in blocks(page)]
    groups=[g for g in groups if g and re.sub(r'\s','',text(g)).strip(':：') not in ('주의해야할사항','주의사항','특이사항')]
    found=[]
    for n,group in enumerate(groups):
        raw=text(group);content=raw.lstrip(' *★•·-')
        road=ROAD.search(content)
        if not road or not REGION.search(content[:road.end()]) or OTHER_ROLE.search(content):continue
        # A caption identifies a different relationship; ordinary rules own it.
        if re.match(r'[^:：]{1,24}[:：]',content):continue
        selected=group
        if n:
            previous=groups[n-1];prior=text(previous);a,b=bounds(previous),bounds(group)
            height=max(1,a[3]-a[1],b[3]-b[1])
            if (prior.startswith(('*','★','•','·')) and COMPANY.search(prior) and not ROAD.search(prior)
                    and not OTHER_ROLE.search(prior) and ':' not in prior and '：' not in prior
                    and abs(a[0]-b[0])<=2*height and 0<=b[1]-a[3]<=1.5*height):
                content=prior.lstrip(' *★•·-')+' '+content;selected=previous+group
        from request_layout import FieldValue
        found.append(FieldValue('unloading_place',content,'',tuple(i for i,_ in selected),selected[0][1].line,text(selected)))
    return found


def archived_suggestions(packet,dictionary=(),scope=None):
    """Inspect saved OCR only; no OCR initialization, writes, or new archive keys."""
    from request_classification import ALIASES,EXTRA_ALIASES,Candidate
    from request_tables import extract_instructions
    aliases={**EXTRA_ALIASES,**ALIASES}
    rules={e.expression:e.target for e in dictionary if e.kind=='label'};aliases.update(rules)
    result=[]
    for source in packet.sources:
        for page in source.pages:
            if scope is not None and (source.id,page.index)!=(scope.get('source_id'),scope.get('page')):continue
            instructions,excluded=extract_instructions(page,aliases,rules)
            for v in suggestions(page,excluded,instructions):
                result.append(Candidate(v.field,v.value,source.id,page.index,v.line,v.words,v.raw_line))
            result.extend(approved_suggestions(page,source.id,dictionary,aliases,instructions))
    unique={}
    for candidate in result:
        key=(candidate.source_id,candidate.page,candidate.words,candidate.value)
        if key not in unique or candidate.dictionary_ids:unique[key]=candidate
    return list(unique.values())


def approved_suggestions(page,source_id,dictionary,aliases,instructions):
    """One exact pass over complete OCR lines (or two aligned adjacent lines)."""
    from request_dictionary import destination_key
    from request_classification import Candidate,ALIASES,EXTRA_ALIASES
    from request_layout import label_pattern,row_values
    entries=[e for e in dictionary if e.kind=='destination']
    if not entries:return []
    by_expression={e.expression:e for e in entries}
    blocked={i for v in instructions if v.field!='special' for i in v.words}
    builtins=(set(ALIASES)|set(EXTRA_ALIASES))-{e.expression for e in dictionary if e.kind=='label'}
    pattern,names=label_pattern(aliases,builtins)
    eligible=[]
    for group in blocks(page):
        raw=text(group)
        if re.sub(r'\s','',raw).strip(':：') in ('주의해야할사항','주의사항','특이사항'):continue
        if any(i in blocked for i,_ in group) or OTHER_ROLE.search(raw):
            eligible.append(None);continue
        fields=row_values(group,pattern,names,aliases)
        if any(v.field!='special' for v in fields):eligible.append(None);continue
        content=fields[0].value if fields else raw
        eligible.append((destination_key(content),group))
    result=[]
    for n,current in enumerate(eligible):
        if current is None:continue
        key,group=current
        options=[(key,group)]
        if n+1<len(eligible) and eligible[n+1] is not None:
            other,following=eligible[n+1];a,b=bounds(group),bounds(following)
            height=max(1,a[3]-a[1],b[3]-b[1])
            if abs(a[0]-b[0])<=2*height and 0<=b[1]-a[3]<=1.5*height:
                options.append((key+' '+other,group+following))
        for expression,selected in options:
            entry=by_expression.get(expression)
            if entry is None:continue
            result.append(Candidate('unloading_place',entry.target,source_id,page.index,selected[0][1].line,
                tuple(i for i,_ in selected),text(selected),expression,(entry.id,)))
    return result
