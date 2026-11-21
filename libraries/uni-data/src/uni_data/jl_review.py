"""Versioned request review records in the existing JL event log (DB format 7)."""
from copy import deepcopy
from dataclasses import asdict
from decimal import Decimal
import json
import re
import unicodedata

from . import jl_storage as storage
from .jl_dispatch import Draft, decode, issues, amount, COMPANIES, METHODS
from .shipping_store import ShippingError, database_read

ACTION = '제이엘 요청문 검수 보관'
COPY_ACTION = '제이엘 수기 요청문 복사'
SOURCE_FIELDS = ('customer', 'loading_place', 'unloading_place', 'loading_date',
                 'loading_time', 'unloading_date', 'unloading_time', 'arrival_request',
                 'vehicle', 'transport', 'special', 'shipping_company', 'dispatch_method',
                 'shipment_type')
CAPTIONS = {'company_name':'출고 회사 표시명','destination_contact':'납품 담당자','customer': '거래처', 'loading_place': '상차지', 'unloading_place': '하차지',
            'loading_date': '상차일', 'loading_time': '상차시간', 'unloading_date': '하차일',
            'unloading_time': '하차시간', 'arrival_request': '도착 요청시간',
            'vehicle': '요청 차량', 'transport': '운송 구분', 'special': '특이사항',
            'shipping_company': '출고 회사', 'dispatch_method': '배차 수단',
            'shipment_type': '출고 유형', 'items': '품목·규격·수량·비고',
            'delivery': '배송 조건', 'boxes': '박스 수', 'goods': '물품',
            'reference_fare': '참고 운임', 'payment': '결제 조건',
            'pallet_kind': '파레트 종류', 'pallet_specification': '파레트 규격',
            'pallet_quantity': '파레트 수량', 'destination_phone': '하차지 연락처',
            'include_company': '본문 회사명 표시', 'date_confirmed': '날짜 사용자 확인',
            'date_basis': '날짜 판단 근거'}


def empty():
    return dict(contract=1, manual=None, saved_basis=None, review_basis=None,
                review_body=None, fare_source=None, manual_fare_source=None, manual_profile=None,
                include_spec=True, include_note=False)


def _decode(value, companies=None):
    if not isinstance(value, dict) or set(value) != set(empty()) or value['contract'] not in (1, 2):
        raise ShippingError('요청문 검수 기록 형식을 확인하지 못했습니다. 기존 기록은 유지합니다.')
    if value['manual'] is not None:
        decode(Draft, value['manual'])
    for name in ('saved_basis', 'review_basis', 'fare_source', 'manual_fare_source', 'manual_profile'):
        if value[name] is not None and not isinstance(value[name], dict):
            raise ShippingError('요청문 비교 기준을 확인하지 못했습니다. 원문은 유지합니다.')
    for name in ('saved_basis', 'review_basis'):
        data = value[name]
        if data is not None:
            if set(data) != {'shipment', 'request'} or not isinstance(data['shipment'],dict) or not isinstance(data['request'],dict):
                raise ShippingError('요청문 비교 기준이 손상되었습니다.')
            decode(Draft, {**data['request'], 'body': ''})
            legacy_fields = {*SOURCE_FIELDS, 'items'}
            extended_fields = {*legacy_fields, 'company_name', 'destination_phone', 'destination_contact'}
            # Contract2 may retain a previously confirmed contract1 basis. Saving
            # a generated draft must not rewrite old manual/review evidence.
            allowed = (legacy_fields,) if value['contract']==1 else (legacy_fields, extended_fields)
            if set(data['shipment']) not in allowed or any(not isinstance(v,str) for k,v in data['shipment'].items() if k!='items'):
                raise ShippingError('출고 정보 비교 기준을 확인하지 못했습니다.')
            items = data['shipment']['items']
            if not isinstance(items,list) or any(not isinstance(i,dict) or set(i)!={'name','quantity','unit','specification','note'} or any(not isinstance(v,str) for v in i.values()) for i in items):
                raise ShippingError('품목 비교 기준을 확인하지 못했습니다.')
    for name in ('fare_source','manual_fare_source'):
        source = value[name]
        if source is not None and (source.get('kind') not in ('manual','history') or source.get('kind')=='history' and
            (any(not isinstance(source.get(k),str) for k in ('id','label','fare_at')) or type(source.get('fare')) is not int or source['fare']<0 or type(source.get('revision')) is not int)):
            raise ShippingError('참고 운임의 출처 기록을 확인하지 못했습니다.')
    profile = value['manual_profile']
    if profile is not None and (profile.get('shipping_company') not in (COMPANIES if companies is None else companies) or profile.get('dispatch_method') not in METHODS):
        raise ShippingError('수기 요청문의 회사·배차 수단을 확인하지 못했습니다.')
    if value['review_body'] is not None and not isinstance(value['review_body'], str):
        raise ShippingError('요청문 확인 기록을 읽지 못했습니다.')
    if any(type(value[k]) is not bool for k in ('include_spec', 'include_note')):
        raise ShippingError('품목 표시 설정을 확인하지 못했습니다.')
    return deepcopy(value)


@database_read
def read(store, identifier):
    store.get(identifier)
    row = store.connection.execute(
        'SELECT id,after_json FROM jl_events WHERE shipment_id=? AND action=? ORDER BY id DESC LIMIT 1',
        (identifier, ACTION)).fetchone()
    if row is None:
        return empty(), 0
    try:
        return _decode(json.loads(row['after_json']), store.company_choices()), row['id']
    except (ValueError, TypeError, KeyError) as exc:
        raise ShippingError('요청문 검수 기록이 손상되었습니다. 기존 본문을 보존했습니다.') from exc


def basis(record, draft):
    from .reference_data import company_label
    ref=record.reference or {}
    return {'shipment': {**{k: getattr(record, k) for k in SOURCE_FIELDS},
                         'items': [asdict(i) for i in record.items], 'company_name': company_label(record),
                         'destination_phone': ref.get('phone',''), 'destination_contact': ref.get('contact','')},
            'request': {k: v for k, v in asdict(draft).items() if k != 'body'}}


def changes(before, now):
    if before is None:
        return ['이전 확인 기준 없음']
    before = deepcopy(before)
    legacy = before.get('shipment', {})
    if 'company_name' not in legacy:
        legacy.update(company_name=COMPANIES.get(legacy.get('shipping_company'),'미지정'),destination_phone='',destination_contact='')
    result = []
    for group in ('shipment', 'request'):
        for key in dict.fromkeys([*before.get(group, {}), *now.get(group, {})]):
            old, new = before.get(group, {}).get(key), now.get(group, {}).get(key)
            if old != new:
                title = CAPTIONS.get(key, '요청 조건')
                def display(value):
                    if key == 'items' and isinstance(value, list):
                        return ' / '.join(' · '.join(str(item.get(k, '')) for k in ('name', 'specification', 'quantity', 'unit', 'note') if item.get(k)) for item in value)
                    if key == 'date_basis': return '날짜 확인 근거 변경' if value else '미확인'
                    if type(value) is bool: return '확인' if value else '미확인'
                    return str(value or '미정')
                result.append(f'{title}: {display(old)} → {display(new)}')
    return list(dict.fromkeys(result))


def format_items(record, *, specification=True, notes=False):
    return '\n'.join(' · '.join(part for part in (
        item.name, item.specification if specification else '',
        (item.quantity + ' ' + item.unit).strip(), item.note if notes else '') if part)
        for item in record.items)


def _compact(value):
    return re.sub(r'\s+', '', unicodedata.normalize('NFC', value))


def body_report(draft):
    """Definite labelled conflicts are errors; unparsed free prose requires human review."""
    errors, warnings = [], []
    body = draft.body
    if not body.strip():
        return ['요청문 본문이 비어 있습니다.'], []
    literals = ('customer', 'loading_place', 'unloading_place', 'vehicle', 'goods',
                'destination_phone', 'loading_date', 'loading_time', 'unloading_date',
                'unloading_time', 'payment', 'special', 'delivery')
    for key in literals:
        value = getattr(draft, key)
        if value.strip() and _compact(value) not in _compact(body):
            warnings.append(CAPTIONS.get(key, key) + ': 수기 문구에서 직접 대조 필요')
    for key, labels in (('loading_place', '상차지'), ('unloading_place', '하차지'),
                        ('vehicle', '차량|차종'), ('loading_time', '상차시간')):
        expected = getattr(draft, key)
        found = re.search(r'(?m)^\s*(?:' + labels + r')\s*[:：]\s*(.+)$', body)
        if expected and found and _compact(expected) not in _compact(found[1]):
            errors.append(CAPTIONS.get(key, key) + ': 본문의 명시된 값이 입력과 다릅니다.')
    for key, unit, caption, labels in (
            ('boxes', r'(?:box|박스|상자)', '박스 수', r'박스\s*수|합계|총\s*수량'),
            ('pallet_quantity', r'(?:p|파레트|파렛트)', '파레트 수량', r'파레트\s*수량|파렛트\s*수량')):
        value = getattr(draft, key).strip()
        if not value:
            continue
        if not re.fullmatch(r'\d+(?:\.\d+)?', value):
            warnings.append(caption + ': 올바른 수량 입력 필요')
            continue
        labelled = re.search(r'(?im)^\s*(?:' + labels + r')\s*[:：]?\s*(\d+(?:\.\d+)?)\s*' + unit, body)
        if labelled and Decimal(labelled[1]) != Decimal(value):
            errors.append(caption + f': 본문 {labelled[1]} / 입력 {value}')
        elif not re.search(r'(?i)(?<![\d.])' + re.escape(value) + r'\s*' + unit + r'(?![A-Za-z\d])', body):
            warnings.append(caption + ': 수기 문구에서 직접 대조 필요')
    fare = amount(draft.reference_fare)
    if fare is not None and not any(token in _compact(body) for token in (f'{fare:,}원', f'{fare}원')):
        warnings.append('참고 운임: 선택 문구에서 직접 대조 필요')
    return list(dict.fromkeys(errors)), list(dict.fromkeys(warnings))


def _write(store, record, value, expected):
    before, actual = read(store, record.id)
    if expected != actual:
        raise ShippingError('다른 창에서 수기 수정본 또는 운임 출처를 저장했습니다. 입력을 유지하고 다시 열어 주세요.')
    value = _decode(value, store.company_choices())
    if value == before:
        return actual
    storage.event(store, record.id, ACTION, before, value)
    return store.connection.execute('SELECT last_insert_rowid()').fetchone()[0]


def save(store, record, draft, expected, *, manual=False, confirm=False, source=None,
         include_spec=True, include_note=False):
    draft = decode(Draft, asdict(draft))
    with store._transaction():
        current = storage.editable(store, record)
        if not record.shipping_company or record.shipping_company not in store.company_choices(record) or record.dispatch_method != 'jl':
            raise ShippingError('출고 회사와 제이엘 배차 수단을 선택해 주세요.')
        value, actual = read(store, record.id)
        if actual != expected:
            raise ShippingError('요청문 검수 기록이 다른 창에서 변경되었습니다. 입력은 유지했습니다.')
        value['contract'] = 2
        if manual:
            value['manual'] = asdict(draft)
            value['saved_basis'] = basis(current, draft)
            value['manual_profile'] = {'shipping_company': record.shipping_company, 'dispatch_method': record.dispatch_method}
        if confirm:
            if value['manual'] != asdict(draft):
                raise ShippingError('수기 수정본을 먼저 저장한 뒤 재확인해 주세요.')
            errors, _ = body_report(draft)
            errors += issues(draft, record.shipping_company, record.dispatch_method,
                             held_dates=storage.holds(store, current), companies=store.company_choices(record))
            if errors:
                raise ShippingError('\n'.join(errors))
            value['review_basis'] = basis(current, draft)
            value['review_body'] = draft.body
        value['manual_fare_source' if manual or confirm else 'fare_source'] = deepcopy(source)
        value['include_spec'], value['include_note'] = include_spec, include_note
        return _write(store, current, value, expected)


def preflight(store, record, draft, draft_revision, review_revision, *, verified=None):
    current = storage.editable(store, record)
    storage.dispatch_task(current)
    if storage.read(store, record.id)[1] != draft_revision or read(store, record.id)[1] != review_revision:
        raise ShippingError('다른 창에서 요청문이 변경되었습니다. 현재 입력을 보관하고 다시 확인해 주세요.')
    decode(Draft, asdict(draft))
    held = storage.holds(store, current)
    errors = issues(draft, record.shipping_company, record.dispatch_method, held_dates=held, companies=store.company_choices(record))
    definite, warnings = body_report(draft)
    errors += definite
    if held and draft.date_basis != storage.date_basis(store, current):
        errors.append('변경된 날짜 판단 근거 재확인')
    value, _ = read(store, record.id)
    if value['review_body'] != draft.body:
        warnings.append('수기 문구 변경 · 현재 본문의 필수 내용 직접 재확인 필요')
    delta = changes(value['review_basis'], basis(current, draft))
    if delta:
        warnings.append('출고 정보 변경 · 재확인 필요\n' + '\n'.join(delta))
    token = {'basis': basis(current, draft), 'body': draft.body}
    if errors:
        raise ShippingError('복사할 수 없습니다.\n' + '\n'.join(errors))
    if warnings and verified != token:
        return warnings, token
    return [], token


def copied(store, record, draft, draft_revision, review_revision, *, verified, source=None,
           include_spec=None, include_note=None):
    with store._transaction():
        warnings, token = preflight(store, record, draft, draft_revision, review_revision, verified=verified)
        if warnings:
            raise ShippingError('현재 수기 문구의 필수 정보를 다시 대조해 주세요.')
        current = storage.editable(store, record)
        preferences, _ = read(store, current.id)
        review_revision = save(store, current, draft, review_revision, manual=True, source=source,
                               include_spec=preferences['include_spec'] if include_spec is None else include_spec,
                               include_note=preferences['include_note'] if include_note is None else include_note)
        task = storage.dispatch_task(current)
        current.shipping_company, current.dispatch_method = record.shipping_company, record.dispatch_method
        if task.state != 'done':
            task.state = 'done'
            current = store.save(current, '배차 접수 완료 · 제이엘 수기 요청문 복사(전송·기사 배정 확인 아님)')
        elif current != store.get(current.id):
            current = store.save(current, '출고 회사·배차 수단 수정')
        identity = {'body': draft.body, 'request': asdict(draft), 'source': source,
                    'actual_send_confirmed': False, 'driver_assigned': False}
        previous = store.connection.execute('SELECT after_json FROM jl_events WHERE shipment_id=? AND action=? ORDER BY id DESC LIMIT 1',
                                            (record.id, COPY_ACTION)).fetchone()
        if previous is None or json.loads(previous[0]) != identity:
            storage.event(store, record.id, COPY_ACTION, {}, identity, review_revision)
        return current, review_revision
