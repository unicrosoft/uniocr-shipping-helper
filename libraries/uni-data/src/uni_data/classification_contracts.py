"""Shared immutable classification evidence contracts; no OCR or UI."""
from dataclasses import dataclass,asdict,field
from copy import deepcopy
from datetime import date
import re,unicodedata
from .shipping_store import Shipment,Item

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


EXTRA_ALIASES = {'상차일자':'loading_date','하차일자':'unloading_date',
    '수신':'recipient','상호':'customer','품목/제품/규격':'item_name',
    '배송지':'unloading_place','출고처':'unloading_place','주의해야할사항':'special',
    '차량':'vehicle'}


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
    value=normalized(value)
    # Only the fixed-width ISO date + HH:MM has an unambiguous lost boundary.
    # Short day/hour runs, suffixes and invalid dates are left for human review.
    joined=re.fullmatch(r'(\d{4}-\d{2}-\d{2})(\d{2}:\d{2})',value)
    if joined:value=joined[1]+' '+joined[2]
    match = DATE.fullmatch(value)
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
