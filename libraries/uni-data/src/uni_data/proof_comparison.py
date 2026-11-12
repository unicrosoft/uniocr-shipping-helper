"""Conservative proof comparison. No OCR execution, inferred dates or record writes."""
from collections import defaultdict
from decimal import Decimal, InvalidOperation
from statistics import median
import re
import unicodedata
from uniocr import Word, needs_review

MATCH, DIFFERENT, CHECK = '일치', '불일치', '확인 필요'


def uncertain(word):
    return needs_review(Word(word['text'],tuple(map(tuple,word['polygon'])),word['line'],word['order'],word['confidence']))


def normalized(text):
    return re.sub(r'\s+', '', unicodedata.normalize('NFKC', str(text))).casefold()


def number(text):
    if not re.fullmatch(r'\d+(?:,\d{3})*(?:\.\d+)?', str(text).strip()):
        return None
    try:
        return Decimal(str(text).replace(',', ''))
    except InvalidOperation:
        return None


def rows(pages):
    """Retain page/line and reading order. Never attach a value to another row."""
    result = []
    for page in pages:
        groups = defaultdict(list)
        for word in page['words']:
            groups[word['line']].append(word)
        for line, words in groups.items():
            words.sort(key=lambda w: w['order'])
            result.append({'page': page['index'], 'line': line,
                           'text': ' '.join(w['text'] for w in words),
                           'uncertain': any(uncertain(w) for w in words)})
    return result


def _box(word):
    xs,ys=zip(*word['polygon'])
    return min(xs),min(ys),max(xs),max(ys)


def _center_y(word):
    box=_box(word)
    return (box[1]+box[3])/2


def _height(words):
    return median(max(1,_box(w)[3]-_box(w)[1]) for w in words)


def _physical_rows(words):
    """Comparison-only groups. OCR region IDs/words/coordinates remain unchanged."""
    result=[]
    for word in sorted(words,key=lambda w:(_center_y(w),_box(w)[0])):
        center=_center_y(word);height=_height([word])
        candidates=[row for row in result[-2:] if abs(center-median(_center_y(w) for w in row))<=min(height,_height(row))*.5]
        if candidates:min(candidates,key=lambda row:abs(center-median(_center_y(w) for w in row))).append(word)
        else:result.append([word])
    return [sorted(row,key=lambda w:_box(w)[0]) for row in result]


def _header_role(text):
    value=normalized(text)
    if value in ('품목','품목명','상품명','품명'):return '품목명'
    if value=='규격':return '규격'
    if re.fullmatch(r'(수량|발주수|발주량)(\(box\))?',value):return '수량'
    if value=='단위':return '단위'
    if value in ('년/월/일','년월일','연월일','일자'):return '문서 일자'
    return ''


def _header_columns(words):
    regions=defaultdict(list)
    for word in words:regions[word['line']].append(word)
    cells=[]
    for region in regions.values():
        text=' '.join(w['text'] for w in region)
        # Merge spaced characters inside one recognized header region only.
        parts=[region] if _header_role(text) or not any(_header_role(w['text']) for w in region) else [[w] for w in region]
        for part in parts:
            text=' '.join(w['text'] for w in part)
            center=(min(_box(w)[0] for w in part)+max(_box(w)[2] for w in part))/2
            cells.append((center,_header_role(text),part))
    cells.sort(key=lambda cell:cell[0])
    roles=[role for _,role,_ in cells if role]
    if '품목명' not in roles and {'규격','수량'}.issubset(roles):
        # A single low-confidence, one-character header error is reviewable
        # only beside two exact headers. Keep its raw text and CHECK status.
        candidates=[]
        for index,(_,role,part) in enumerate(cells):
            value=normalized(' '.join(w['text'] for w in part))
            if not role and any(uncertain(w) for w in part) and any(
                    len(value)==len(target) and sum(a!=b for a,b in zip(value,target))==1 for target in ('품목명','상품명')):
                candidates.append(index)
        if len(candidates)==1:
            index=candidates[0];center,_,part=cells[index];cells[index]=(center,'품목명',part)
            roles.append('품목명')
    if '품목명' not in roles or '수량' not in roles or len(roles)!=len(set(roles)):return None
    if any(a[0]==b[0] for a,b in zip(cells,cells[1:])):return None
    return cells


def _cells(words,columns):
    result=defaultdict(list)
    for word in words:
        box=_box(word);center=(box[0]+box[2])/2
        index=min(range(len(columns)),key=lambda i:abs(columns[i][0]-center))
        if columns[index][1]:result[columns[index][1]].append(word)
    return result


def _table_section(page,header,columns,physical):
    height=_height(header);previous=median(_center_y(w) for w in header)
    usable=[];anchors=[]
    for words in physical:
        center=median(_center_y(w) for w in words)
        if center-previous>6*height:break
        previous=center
        cells=_cells(words,columns)
        if any(normalized(w['text']) in ('합계','소계','총계') for w in words):break
        usable.extend(words)
        # A missing-quantity item still supplies a boundary, preventing its
        # wrapped text from being silently borrowed by the following item.
        if cells.get('품목명') and any(cells.get(k) for k in ('수량','규격','문서 일자')):
            anchors.append((center,words,cells))
    result=[]
    for index,(center,anchor,anchor_cells) in enumerate(anchors):
        if not anchor_cells.get('수량'):continue
        top=(anchors[index-1][0]+center)/2 if index else max(_box(w)[3] for w in header)
        bottom=(center+anchors[index+1][0])/2 if index+1<len(anchors) else center+2*height
        words=sorted((w for w in usable if top<=_center_y(w)<bottom),key=lambda w:(_center_y(w),_box(w)[0]))
        cells=_cells(words,columns)
        values={role:' '.join(w['text'] for w in parts).strip() for role,parts in cells.items()}
        name=values.pop('품목명','')
        if not name or not values.get('수량'):continue
        quantity=re.fullmatch(r'([\d,]+(?:\.\d+)?)\s*(박스|box|개|장|판|매)?',values['수량'],re.I)
        if quantity:
            values['수량']=quantity[1]
            unit=quantity[2] or next(('박스' for _,role,part in columns if role=='수량' and '(box)' in normalized(' '.join(w['text'] for w in part))),'')
            if unit and '단위' not in values:values['단위']='박스' if unit.casefold()=='box' else unit
        source={'page':page['index'],'line':anchor[0]['line'],'lines':list(dict.fromkeys(w['line'] for w in words)),
                'text':' '.join(w['text'] for w in words),
                'header_candidate':any(role and _header_role(' '.join(w['text'] for w in part))!=role for _,role,part in columns),
                'uncertain':any(uncertain(w) for w in words) or any(uncertain(w) for _,role,part in columns if role for w in part)}
        result.append((name,values,source,False))
    return result


def table_items(pages):
    """Detect physical header rows and columns; never use a template's fixed coordinates."""
    result=[]
    for page in pages:
        physical=_physical_rows(page['words'])
        headers=[(index,_header_columns(words)) for index,words in enumerate(physical)]
        headers=[(index,columns) for index,columns in headers if columns is not None]
        for position,(index,columns) in enumerate(headers):
            end=headers[position+1][0] if position+1<len(headers) else len(physical)
            result.extend(_table_section(page,physical[index],columns,physical[index+1:end]))
    return result


def compare(record, pages, *, kind):
    """Only labelled, unambiguous fields can match or differ automatically.

    A compact item row may use labelled fields separated by | or ;. Generic
    unlabelled table layouts remain reviewable raw OCR instead of guessing a
    name/quantity link. Different date meanings always require human review.
    """
    lines = rows(pages)
    fields = []
    def add(label, actual, expected, source, *, numeric=False, always_check=False, reason=''):
        state = CHECK
        if actual and expected and not source['uncertain'] and not always_check:
            if numeric:
                a, b = number(actual), number(expected)
                if a is not None and b is not None:
                    state = MATCH if a == b else DIFFERENT
            else:
                state = MATCH if normalized(actual) == normalized(expected) else DIFFERENT
        fields.append({'field': label, 'actual': actual, 'expected': expected, 'state': state,
                       'reason': reason or ('불확실한 표 머리글 · 원본 확인' if source.get('header_candidate') else '인식 신뢰도 확인' if source['uncertain'] else
                                           '출고 자료 또는 인식 항목 확인' if state == CHECK else '명시 항목 대조'),
                       'page': source['page'], 'line': source['line'], 'lines':source.get('lines',[source['line']]),'source': source['text']})
    company = []
    for line in lines:
        text = line['text'].strip()
        m = re.match(r'^(거래처(?:명)?|수령처|납품처|공급받는자|수신처)\s*[:：]\s*(.+)$', text)
        if m:
            label, actual = m.groups()
            expected = record.customer if label.startswith('거래처') else record.unloading_place
            company.append((label, actual, expected, line))
    for label, actual, expected, line in company:
        duplicate = sum(x[0] == label for x in company) > 1
        add(label, actual, expected, line, always_check=duplicate,
            reason='같은 역할의 표현이 여러 개여서 확인 필요' if duplicate else '')
    item_sources = []
    pallet_page=None;pallet_context=False
    for line in lines:
        text = line['text']
        if line['page']!=pallet_page:
            pallet_page=line['page'];pallet_context=False
        if kind=='pallet_slip':
            if re.fullmatch(r'파[레렛]트(?:출고)?전표',normalized(text)):
                pallet_context=True
            # A product section ends the short-label context until another explicit heading.
            if re.search(r'품목|품명|상품명|상품코드|물품',text):pallet_context=False
        for m in re.finditer(r'(출고일|납품일|배송일|인수일|작성일|일자)\s*[:：]\s*([^|;]+)', text):
            label, actual = m.groups()
            expected = record.loading_date if label == '출고일' else record.unloading_date if label in ('납품일','배송일') else ''
            add(label, actual.strip(), expected, line, always_check=True,
                reason='문서 일자와 예정일의 의미·연도는 사용자 확인')
        segments = {}
        for segment in re.split(r'[|;]', text):
            m = re.fullmatch(r'\s*(품목(?:명)?|상품명|규격|수량|단위|파레트 종류|파레트 규격|파레트 수량)\s*[:：]\s*(.*?)\s*', segment)
            if m:
                key, value = m.groups()
                segments[key] = value
        name = next((segments[k] for k in ('품목명','품목','상품명') if k in segments), '')
        if name:
            item_sources.append((name, segments, line, True))
        if kind == 'pallet_slip':
            if not name and any(key.startswith('파레트 ') for key in segments):pallet_context=True
            if pallet_context and not name:
                for short,full in (('규격','파레트 규격'),('수량','파레트 수량')):
                    if short in segments and full not in segments:segments[full]=segments[short]
            for key in ('파레트 종류','파레트 규격','파레트 수량'):
                if key in segments:
                    add(key, segments[key], '', line, always_check=True,
                        reason='기존 자료에 실제 출고 파레트 종류·규격·수량의 별도 확정값 없음')
    item_sources.extend(table_items(pages))
    covered = set()
    for name, values, line, labelled in item_sources:
        candidates = [item for item in record.items if normalized(item.name) == normalized(name)]
        repeated = sum(normalized(x[0]) == normalized(name) for x in item_sources) > 1
        # A sole item can be explicitly compared even when its recognized name differs.
        item = candidates[0] if len(candidates) == 1 else record.items[0] if labelled and len(record.items) == len(item_sources) == 1 else None
        ambiguous = repeated or len(candidates) > 1 or item is None
        if item is not None and not ambiguous:covered.add(normalized(item.name))
        add('품목명', name, item.name if item else '', line, always_check=ambiguous,
            reason='품목 연결 확인 필요' if ambiguous else '')
        for key, attr in (('규격','specification'),('수량','quantity'),('단위','unit')):
            if key in values:
                add(key, values[key], getattr(item, attr) if item else '', line,
                    numeric=key == '수량', always_check=ambiguous,
                    reason='품목 연결 확인 필요' if ambiguous else '')
        if values.get('문서 일자'):
            add('문서 일자',values['문서 일자'],'',line,always_check=True,reason='표에 적힌 일자 · 예정일의 의미와 연도는 사용자 확인')
    present = {x['field'] for x in fields}
    missing = []
    if not company: missing.append('거래처명 또는 수령처')
    if not item_sources and kind != 'pallet_slip': missing.append('품목·수량 연결')
    elif kind != 'pallet_slip' and any(normalized(item.name) not in covered for item in record.items):
        missing.append('일부 출고 품목 연결 확인')
    if kind != 'pallet_slip' and item_sources and any(not values.get('수량') for _,values,_,_ in item_sources):
        missing.append('품목별 수량 확인')
    if kind == 'pallet_slip':
        missing.extend(x for x in ('파레트 종류','파레트 규격','파레트 수량') if x not in present)
    if not fields:
        missing.append('비교 가능한 명시 항목')
    state = DIFFERENT if any(x['state'] == DIFFERENT for x in fields) else CHECK if missing or any(x['state'] == CHECK for x in fields) else MATCH
    return {'state': state, 'fields': fields, 'missing': missing,
            'notice': 'OCR은 참고자료입니다. 출고와 원문은 변경하지 않으며 완료 처리는 직접 합니다.'}
