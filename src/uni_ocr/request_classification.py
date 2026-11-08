"""Conservative label-based drafts. Preserve raw OCR and never invent dates or quantities."""
from dataclasses import dataclass, asdict, field
from copy import deepcopy
from datetime import date
import re
import unicodedata
from shipping_store import Shipment, Item


LABELS = {
    'request_date':('요청일','요청일자'), 'recipient':('수신인','수신자'),
    'customer':('거래처명','거래처 명','거래처','업체명'), 'loading_place':('상차지','상차장소'),
    'unloading_place':('하차지','하차장소'), 'loading_date':('상차예정일','상차 예정일','상차일','상차일시'),
    'loading_time':('상차시간','상차 시간','상차시각'), 'unloading_date':('하차예정일','하차 예정일','하차요청일','하차일','하차일시','납품일'),
    'unloading_time':('하차시간','하차시각'), 'arrival_request':('도착요청시간','하차요청시간','도착 요청시간'),
    'transport':('운송구분','차량구분','자차/용차','운송방식'), 'driver':('지정기사명','지정기사','기사명'),
    'vehicle':('차량번호',), 'special':('특이사항','특이 사항','주의사항'),
    'item_name':('품목','품명'), 'item_quantity':('수량',), 'item_unit':('단위',),
}
ALIASES = {name:key for key,names in LABELS.items() for name in names}
# Keep the original reserved captions stable so older approved dictionaries still load.
EXTRA_ALIASES = {'상차일자':'loading_date','하차일자':'unloading_date',
    '수신':'recipient','상호':'customer','품목/제품/규격':'item_name',
    '배송지':'unloading_place','출고처':'unloading_place','주의해야할사항':'special'}
DATE = re.compile(r'^(\d{4})\s*[년./-]\s*(\d{1,2})\s*[월./-]\s*(\d{1,2})\s*일?(?:\s*\([월화수목금토일](?:요일)?\))?(?:\s+(.+))?$')
TIME = re.compile(r'^(오전|오후)?\s*(\d{1,2})\s*[:시]\s*(\d{1,2})?\s*분?$')


def normalized(value):
    return ' '.join(unicodedata.normalize('NFC',value).replace('\u3000',' ').split())


def time_value(value):
    match = TIME.fullmatch(normalized(value))
    if not match: return ''
    period,hour,minute = match.groups()
    hour,minute = int(hour),int(minute or 0)
    if period:
        if not 1<=hour<=12:return ''
        hour = hour%12+(12 if period=='오후' else 0)
    if not 0<=hour<=23 or not 0<=minute<=59:return ''
    return f'{hour:02d}:{minute:02d}'


def date_value(value):
    match = DATE.fullmatch(normalized(value))
    if not match:return '', ''
    year,month,day,clock = match.groups()
    try: day = date(int(year),int(month),int(day)).isoformat()
    except ValueError:return '', ''
    if clock and not time_value(clock):return '', ''
    return day,time_value(clock) if clock else ''


@dataclass(frozen=True)
class Candidate:
    field: str
    value: str
    source_id: str
    page: int
    line: int
    words: tuple
    raw_line: str
    original_value: str = ''
    dictionary_ids: tuple = ()


@dataclass
class Classification:
    record: Shipment
    candidates: dict
    warnings: list
    dictionary: tuple = field(default_factory=tuple)
    row_scope: dict | None = None
    year_context: dict = field(default_factory=dict,repr=False)
    year_estimates: dict = field(default_factory=dict)
    date_provenance: dict = field(default_factory=dict)

    def evidence(self):
        result={'candidates':{key:[asdict(c) for c in values] for key,values in self.candidates.items()},
                'warnings':self.warnings,'proposed':asdict(self.record),
                'dictionary':[asdict(entry) for entry in self.dictionary]}
        if self.row_scope is not None:result['row_scope']=self.row_scope
        if self.year_estimates:result['year_estimates']=dict(self.year_estimates)
        if self.date_provenance:result['date_provenance']=deepcopy(self.date_provenance)
        return result


def classify(packet, dictionary=(), *, _years=None,_word_indices=None):
    from request_dates import with_reference
    packet=with_reference(packet)
    from request_kind import classification_packet,packet_kind
    mode=packet_kind(packet)
    if mode!='request':
        return Classification(Shipment(),{},['document: 발주서는 직접 입력해 등록합니다.' if mode=='manual' else
            'document: 거래명세서는 요청서와 함께 원본 증빙으로만 보관합니다.'],year_context={s.id:[] for s in packet.sources})
    packet=classification_packet(packet)
    from request_dictionary import validated_rules
    dictionary = validated_rules(dictionary)
    aliases = {**EXTRA_ALIASES,**ALIASES}
    label_rules = {entry.expression:entry for entry in dictionary if entry.kind=='label'}
    customer_rules = {entry.expression:entry for entry in dictionary if entry.kind=='customer'}
    aliases.update({expression:entry.target for expression,entry in label_rules.items()})
    from request_layout import extract_rows
    from request_tables import extract_tables,extract_instructions
    used_rules = set()
    candidates = {}
    warnings = []
    year_estimates = {}
    item_rows = []
    header_limits={}
    urgent = False
    for source in packet.sources:
        for page in source.pages:
            if not page.words:warnings.append(f'page: {source.name} {page.index+1}쪽에서 글자를 읽지 못했습니다. 원본을 확인해 주세요.')
            pending_item = None
            urgent = urgent or any('★' in word.text for word in page.words)
            builtin_aliases=(set(ALIASES)|set(EXTRA_ALIASES))-set(label_rules)
            instructions,excluded=extract_instructions(page,aliases,label_rules)
            table_rows,table_indices=extract_tables(page,aliases,excluded,builtin_aliases)
            from request_layout import bounds
            marked=excluded|table_indices
            if marked:header_limits[source.id,page.index]=min(bounds([(i,page.words[i])])[1] for i in marked)
            ordinary=list(extract_rows(page,aliases,builtin_aliases,excluded|table_indices))
            groups=ordinary+[(len(ordinary)+i,values) for i,values in enumerate(table_rows)]+[(len(ordinary)+len(table_rows),instructions)]
            for line,values in groups:
                row_items = {}
                for found in values:
                    field,value,label=found.field,found.value,found.alias
                    if not value:continue
                    original_value = value
                    rules = []
                    if label in label_rules:rules.append(label_rules[label].id)
                    if field=='customer' and value in customer_rules:
                        rule = customer_rules[value]
                        value = rule.target
                        rules.append(rule.id)
                    used_rules.update(rules)
                    raw_line=' '.join(page.words[i].text for i in dict.fromkeys(found.words))
                    candidate = Candidate(field,value,source.id,page.index,found.line,found.words,raw_line,
                                          original_value if rules else '',tuple(rules))
                    candidates.setdefault(field,[]).append(candidate)
                    if field.startswith('item_'):row_items[field]=value
                if row_items.get('item_name') and row_items.get('item_quantity'):
                    item_rows.append(Item(row_items['item_name'],row_items['item_quantity'],row_items.get('item_unit','')))
                    pending_item=None
                elif row_items.get('item_name') and len(values)==1:
                    pending_item=(line,row_items['item_name'])
                elif row_items.get('item_quantity') and pending_item and line==pending_item[0]+1:
                    item_rows.append(Item(pending_item[1],row_items['item_quantity'],row_items.get('item_unit','')))
                    pending_item=None
                elif values or row_items:pending_item=None
    record=Shipment(urgent=urgent,items=item_rows)
    from request_dates import source_years,resolve,estimated,reference_date,estimate_warning,provenance
    reference=reference_date(packet)
    years=source_years(packet,candidates,header_limits,date_value,aliases,(set(ALIASES)|set(EXTRA_ALIASES))-set(label_rules)) if _years is None else _years
    for field in LABELS:
        if field.startswith('item_'):continue
        choices=candidates.get(field,[])
        unique=list(dict.fromkeys(normalized(c.value) for c in choices))
        if not unique:
            warnings.append(f'{field}: 항목을 찾지 못했습니다. 확인이 필요합니다.')
            continue
        if len(unique)>1 and field not in ('request_date','loading_date','unloading_date'):
            warnings.append(f'{field}: 서로 다른 값이 있어 자동 선택하지 않았습니다.')
            continue
        value=unique[0]
        if field in ('request_date','loading_date','unloading_date'):
            resolved=[resolve(c.value,years[c.source_id],date_value,time_value,reference=reference,field=field) for c in choices]
            dates={(d,t) for d,t,_ in resolved if d}
            if any(not d for d,_,_ in resolved) or len(dates)!=1:
                warnings.append(f'{field}: 날짜를 확인해 주세요. 문서 연도 우선·연도 누락 시 접수 연도를 제안하며, 날짜·요일 충돌이나 여러 일정은 확정하지 않습니다.')
                continue
            day,clock=next(iter(dates))
            if any(used for _,_,used in resolved):
                if any(estimated(years[c.source_id]) for c in choices):
                    year_estimates[field]=reference_date(packet).isoformat()
                    warnings.append(estimate_warning(field,day,year_estimates[field]))
                else:
                    pages=sorted({p+1 for c in choices for _,p,_ in years[c.source_id]})
                    warnings.append(f'{field}: 같은 문서 {", ".join(map(str,pages))}쪽의 명시된 연도 {day[:4]}를 사용했습니다. 추출 원문은 유지합니다.')
            setattr(record,field,day)
            clock_field=field.replace('_date','_time')
            if clock and clock_field in ('loading_time','unloading_time') and clock_field not in candidates:
                setattr(record,clock_field,clock)
        elif field in ('loading_time','unloading_time'):
            clock=time_value(value)
            if not clock or not getattr(record,field.replace('_time','_date')):
                warnings.append(f'{field}: 날짜와 정확한 시각을 확인해 주세요.')
                continue
            setattr(record,field,clock)
        elif field=='transport':
            if value in ('자차','용차'):record.transport={'자차':'own','용차':'hired'}[value]
            else:warnings.append('transport: 자차/용차를 직접 확인해 주세요.')
        else:setattr(record,field,value)
    from request_schedule import apply_arrival_clock
    apply_arrival_clock(record,candidates,warnings)
    from request_destination import archived_suggestions,SUGGESTIONS
    if not candidates.get('unloading_place'):
        suggestions=archived_suggestions(packet,dictionary)
        if suggestions:
            candidates[SUGGESTIONS]=suggestions
            for candidate in suggestions:used_rules.update(candidate.dictionary_ids)
            warnings.append('unloading_place: 원문 또는 승인한 사전에서 하차지 후보를 찾았습니다. 납품처인지 확인 후 직접 적용해 주세요. 자동 확정하지 않았습니다.')
    if not item_rows:warnings.append('items: 품목과 수량의 연결이 확실하지 않아 자동 등록하지 않았습니다. 품목 탭에서 확인해 주세요.')
    from visit_classification import apply_visit
    date_provenance={}
    apply_visit(packet,record,candidates,warnings,years,header_limits,year_estimates,date_provenance,_word_indices)
    for key in ('request_date','loading_date','unloading_date'):
        date_provenance[key]=provenance(key,getattr(record,key),candidates.get(key,[]),years,reference,date_value,time_value)
    for key,entry in date_provenance.items():
        if entry['reason']=='year_boundary':warnings.append(key+': 연도 확인 필요 — 12월 접수의 연도 없는 1월 일정입니다. 올해나 다음 해로 자동 확정하지 않았습니다.')
    from visit_shipping import is_visit
    if urgent and not (record.visit_date if is_visit(record) else record.unloading_date):warnings.append('urgent: ★ 긴급 표시를 감지했습니다. 익일 납품 요청인지 확인해 주세요. 날짜는 자동 지정하지 않습니다.')
    return Classification(record,candidates,warnings,tuple(e for e in dictionary if e.id in used_rules),year_context=years,year_estimates=year_estimates,date_provenance=date_provenance)
