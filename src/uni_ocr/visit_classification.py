"""Conservative visit pickup proposals, retaining original source words and provenance."""
from datetime import date
import re
from request_layout import visual_rows,clean,bounds
from request_schedule import DAYS

PHRASE=re.compile(r'방\s*문\s*출\s*고|방문\s*수령|직접\s*방문하여\s*수령')
UNCERTAIN=re.compile(r'아님|아니|않|제외|금지|불가|취소|대신|또는|혹은|가능|검토|문의|예시|여부|미정|\?')
CLOCK=re.compile(r'(오전|오후)?\s*(\d{1,2})\s*(시|:)\s*(\d{1,2})?\s*분?')
RANGE=re.compile(r'^\s*(?:~|∼|～|–|—|-|부터)\s*')


def clock_value(match,inherit=''):
    period,hour,kind,minute=match.groups();hour=int(hour);minute=int(minute or 0)
    period=period or inherit
    if period:
        if not 1<=hour<=12:return ''
        hour=hour%12+(12 if period=='오후' else 0)
    elif kind=='시' and hour<=12:return ''  # No invented AM/PM for an ambiguous hour.
    if not 0<=hour<=23 or not 0<=minute<=59:return ''
    return f'{hour:02}:{minute:02}'


def times(tail):
    first=CLOCK.search(tail)
    if first is None:return '',''
    start=clock_value(first)
    after=tail[first.end():];separator=RANGE.match(after)
    if separator:
        second=CLOCK.match(after[separator.end():])
        if second is None:return '',''
        end=clock_value(second,first.group(1) or '')
        if not start or not end or start>end:return '',''
        return start,end
    if re.search(r'~|∼|～|부터',after) or after.lstrip().startswith('시') or CLOCK.search(after):return '',''
    return start,''


def apply_visit(packet,record,candidates,warnings,years,header_limits,year_estimates=None,date_provenance=None,word_indices=None):
    from request_classification import Candidate,date_value,time_value
    from request_dates import resolve,estimated,reference_date,estimate_warning,provenance
    suggestions=[];positive=[];estimated_visits=[];date_inputs=[];date_years={}
    reference=reference_date(packet)
    for source in packet.sources:
        document_years=[]
        for candidate in candidates.get('request_date',[]):
            if candidate.source_id==source.id and date_value(candidate.value)[0]:document_years.append((int(candidate.value[:4]),candidate.page,candidate.words))
        if not document_years:
            for page in source.pages:
                for entries in visual_rows(page.words):
                    if bounds(entries)[1]>=header_limits.get((source.id,page.index),float('inf')):continue
                    raw=clean(' '.join(w.text for _,w in entries))
                    values=[m.group() for m in DAYS.finditer(raw) if re.match(r'\d{4}[./년-]',m.group())]
                    if len(values)==1:
                        day,_=date_value(values[0])
                        if day:document_years.append((int(day[:4]),page.index,tuple(i for i,_ in entries)))
        if word_indices is not None:
            document_years=[(year,page,tuple(word_indices[i] for i in words)) for year,page,words in document_years]
        context=document_years or years.get(source.id,[])
        date_years[source.id]=context
        for page in source.pages:
            for entries in visual_rows(page.words):
                raw=' '.join(w.text for _,w in entries);text=clean(raw)
                phrase=PHRASE.search(text)
                if phrase is None:continue
                indices=tuple(i for i,_ in entries);line=entries[0][1].line
                candidate=Candidate('shipment_type','visit',source.id,page.index,line,indices,raw)
                suggestions.append(candidate)
                days=list(DAYS.finditer(text))
                affirmed=bool(re.search(r'입니다|합니다|예정|요청|해주세요|출고\s*유형\s*[:：]',text)) or bool(days)
                if UNCERTAIN.search(text) or not affirmed:continue
                positive.append(candidate)
                def add(key,value,original=''):
                    if value:candidates.setdefault(key,[]).append(Candidate(key,value,source.id,page.index,line,indices,raw,original))
                if len(days)==1:
                    found=days[0];day_text=found.group();tail=text[found.end():]
                    weekday=re.search(r'\(([월화수목금토일])(?:요일)?\)|([월화수목금토일])요일',tail[:30])
                    day,_,used=resolve(day_text,context,date_value,time_value,reference=reference,field='visit_date')
                    # Do not accept a numeric prefix of a damaged OCR date such as
                    # 11/1이(화). The original and the uncertain time remain inspectable.
                    following=tail.lstrip()
                    if re.match(r'[A-Za-z가-힣]',following) and not re.match(r'(?:[월화수목금토일]요일|오전|오후|방문|사이)',following):day=''
                    if day and weekday and '월화수목금토일'[date.fromisoformat(day).weekday()]!=(weekday.group(1) or weekday.group(2)):day=''
                    reread=''
                    if not day:
                        from date_reread import confirmed,TOKEN,STRICT
                        for token in TOKEN.finditer(text):
                            value=confirmed(packet,source,page,entries,token.group())
                            if value:
                                parsed,_,reread_used=resolve(value,context,date_value,time_value,reference=reference,field='visit_date')
                                if parsed and '월화수목금토일'[date.fromisoformat(parsed).weekday()]==STRICT.fullmatch(value).group(4):day=parsed;reread=value;used=reread_used
                    add('visit_date',day,reread)
                    raw_date=day_text+(tail[:weekday.end()] if weekday else '')
                    if not weekday and re.match(r'[A-Za-z가-힣]',following) and not re.match(r'(?:[월화수목금토일]요일|오전|오후|방문|사이)',following):
                        raw_date+=re.match(r'[A-Za-z가-힣]+',following).group()
                    date_inputs.append(Candidate('visit_date',reread or raw_date,source.id,page.index,line,indices,raw,raw_date))
                    estimated_visits.append(bool(day and used and estimated(context)))
                    if reread:warnings.append('visit_date: 날짜 영역을 같은 엔진으로 두 번 읽은 결과가 일치했습니다. 기본 OCR 원문은 보존했습니다.')
                    if not day:warnings.append('visit_date: 방문일의 명시된 연도·요일·날짜를 확인해 주세요. 현재 날짜로 확정하지 않았습니다.')
                    start,end=times(tail);add('visit_start',start);add('visit_end',end)
                    if not start:warnings.append('visit_start: 방문시간 또는 시간 범위를 확인해 주세요.')
                    prefix=re.sub(r'^\s*\d+[.)]\s*','',text[:found.start()]).strip()
                    prefix=re.sub(r'^(?:특이\s*사항|주의\s*사항)\s*[:：]\s*','',prefix)
                    place=re.fullmatch(r'(.{1,100}?)\s*에서\s*',prefix)
                    if place and place.group(1).strip() not in ('거래처','고객','수령인','담당자'):add('visit_place',place.group(1).strip())
                else:warnings.append('visit_date: 방문 날짜가 없거나 여러 개입니다. 원문을 확인해 주세요.')
    if suggestions:candidates['shipment_type']=suggestions
    if not positive:
        if suggestions:warnings.append('shipment_type: 방문출고 표현을 찾았으나 부정·대안·확인 필요 문맥이 있어 자동 확정하지 않았습니다.')
        return
    if len(positive)!=len(suggestions) or record.transport!='unknown':
        warnings.append('shipment_type: 방문출고와 다른 운송 표현이 함께 있습니다. 유형을 직접 확인해 주세요.');return
    record.shipment_type='visit'
    for key in ('visit_date','visit_start','visit_end','visit_place'):
        values={c.value for c in candidates.get(key,[])}
        # Every affirmative occurrence must support the same field. One clear line
        # must not silently override a second ambiguous or incomplete schedule.
        if len(values)==1 and len(candidates.get(key,[]))==len(positive):setattr(record,key,next(iter(values)))
        else:warnings.append(key+': 방문 정보를 확인해 주세요. 여러 값 중 임의로 선택하지 않습니다.')
    if record.visit_date and any(estimated_visits):
        reference_text=reference.isoformat()
        if year_estimates is not None:year_estimates['visit_date']=reference_text
        warnings.append(estimate_warning('visit_date',record.visit_date,reference_text))
    if date_provenance is not None:
        date_provenance['visit_date']=provenance('visit_date',record.visit_date,date_inputs,date_years,reference,date_value,time_value)
    # General schedules remain stored when explicit, but their missing-field prompts do not apply.
    ignored={'loading_date','loading_time','unloading_date','unloading_time','arrival_request','transport'}
    warnings[:]=[w for w in warnings if w.split(':',1)[0] not in ignored]
