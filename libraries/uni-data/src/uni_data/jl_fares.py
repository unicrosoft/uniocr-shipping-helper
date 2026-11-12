"""Read-only historical confirmed fares; no estimated amounts or automatic application."""
from collections import defaultdict
from dataclasses import asdict
from datetime import datetime
import json
import re
import unicodedata

from .jl_dispatch import Confirmation, Draft, amount, decode
from .shipping_store import ShippingError, database_read
from .shipping_trash import visible_clause

SNAPSHOT_ACTION = '제이엘 확정 운임 조건 보관'
FIELDS = ('customer', 'loading_place', 'unloading_place', 'loading_date', 'loading_time',
          'unloading_date', 'unloading_time', 'arrival_request', 'vehicle', 'special',
          'dispatch_note', 'shipping_company', 'dispatch_method', 'transport')


def normalize(value):
    return re.sub(r'\s+', ' ', unicodedata.normalize('NFC', value or '')).strip()


def _time(value):
    try:
        result = datetime.fromisoformat(value)
        return result.timestamp() if result.tzinfo is not None else None
    except (ValueError, TypeError):
        return None


def snapshot(store, record, confirmation, revision, before=None):
    """Called inside the existing confirmation transaction; does not alter the schema."""
    from . import jl_storage
    request, _ = jl_storage.read(store, record.id)
    shipment = {**{k: getattr(record, k) for k in FIELDS}, 'items': [asdict(i) for i in record.items]}
    request_value = asdict(request) if request else None
    if before is not None and (amount(before.confirmed_fare), before.vehicle, before.payment) == (amount(confirmation.confirmed_fare), confirmation.vehicle, confirmation.payment):
        previous = store.connection.execute('SELECT after_json FROM jl_events WHERE shipment_id=? AND action=? ORDER BY id DESC LIMIT 1', (record.id, SNAPSHOT_ACTION)).fetchone()
        preserved = json.loads(previous[0]) if previous else {}
        shipment, request_value = preserved.get('shipment'), preserved.get('request')
    jl_storage.event(store, record.id, SNAPSHOT_ACTION, {}, {
        'contract': 1, 'confirmation_revision': revision,
        'confirmation': asdict(confirmation),
        'shipment': shipment, 'request': request_value})


def _condition(shipment, request):
    if not shipment:
        return None
    result = {k: shipment.get(k, '') for k in FIELDS}
    # Request overrides are explicit stored values, and are labelled as request conditions.
    if request:
        for key in ('customer', 'loading_place', 'unloading_place', 'vehicle', 'loading_date',
                    'loading_time', 'unloading_date', 'unloading_time'):
            if request.get(key):
                result[key] = request[key]
        result['payment'] = request.get('payment', '')
        result['request_special'] = request.get('special', '')
    result['items'] = shipment.get('items', [])
    return result


@database_read
def candidates(store, current, draft):
    """Bulk reads avoid one query per historic shipment. Each shipment occurs once."""
    rows = store.connection.execute(
        'SELECT c.*,s.customer AS current_customer,s.status FROM jl_confirmations c '
        'JOIN shipments s ON s.id=c.shipment_id WHERE c.shipment_id!=? AND '
        + visible_clause(store.connection, 's'), (current.id,)).fetchall()
    if not rows:
        return []
    eligible = {r['shipment_id'] for r in rows}
    events, histories = defaultdict(list), defaultdict(list)
    for row in store.connection.execute('SELECT * FROM jl_events ORDER BY id'):
        if row['shipment_id'] in eligible:
            events[row['shipment_id']].append(dict(row))
    for row in store.connection.execute('SELECT shipment_id,at,after_json FROM history ORDER BY id'):
        if row['shipment_id'] in eligible:
            histories[row['shipment_id']].append(dict(row))
    result = []
    for row in rows:
        identifier = row['shipment_id']
        try:
            confirmation = decode(Confirmation, json.loads(row['payload_json']))
            fare = amount(confirmation.confirmed_fare)
            if fare is None or fare != row['confirmed_fare_won']:
                continue
            entries = events[identifier]
            price_events = []
            for event in entries:
                if event['action'] not in ('배차 완료 · 기사 배정 확인', '배차 완료 정보 수정'):
                    continue
                before, after = json.loads(event['before_json']), json.loads(event['after_json'])
                if amount(after.get('confirmed_fare')) == fare and amount(before.get('confirmed_fare')) != fare:
                    price_events.append(event)
            price_event = price_events[-1] if price_events else None
            price_at = price_event['at'] if price_event else ''
            price_stamp = _time(price_at)
            saved = []
            for event in entries:
                if event['action'] == SNAPSHOT_ACTION:
                    data = json.loads(event['after_json'])
                    if data.get('contract') == 1 and data.get('confirmation_revision') == row['revision']:
                        saved.append(data)
            shipment, request, basis_label = None, None, '당시 조건 미확인'
            if saved:
                shipment, request = saved[-1]['shipment'], saved[-1]['request']
                basis_label = '확정 정보 저장 당시 보관한 조건'
            elif price_stamp is not None:
                versions = [(stamp, h) for h in histories[identifier] if (stamp := _time(h['at'])) is not None and stamp <= price_stamp]
                if versions:
                    last = max(stamp for stamp, _ in versions)
                    choices = [json.loads(h['after_json']) for stamp, h in versions if stamp == last]
                    if all(choice == choices[0] for choice in choices):
                        shipment = choices[0]
                        basis_label = '운임 기록 시점의 출고 이력'
                for event in entries:
                    stamp = _time(event['at'])
                    if event['action'] == '배차 요청문 초안 저장' and stamp is not None and stamp <= price_stamp:
                        raw = json.loads(event['after_json'])
                        request = asdict(decode(Draft, raw))
            condition = _condition(shipment, request)
            if condition:
                condition['request_payment'] = condition.get('payment', '')
                condition['payment'] = confirmation.payment
                condition['confirmed_payment'] = confirmation.payment
                condition['confirmed_vehicle'] = confirmation.vehicle
            wanted = {'customer': draft.customer, 'unloading_place': draft.unloading_place, 'vehicle': draft.vehicle}
            matched = [key for key, value in wanted.items() if condition and normalize(value) and normalize(condition.get(key)) == normalize(value)]
            kind = 'exact' if len(matched) == 3 else 'similar' if len(matched) >= 2 else 'unknown' if condition is None else 'other'
            if kind == 'other':
                continue
            result.append(dict(id=identifier, label=(condition or {}).get('customer') or row['current_customer'], fare=fare,
                revision=row['revision'], fare_at=price_at, last_saved_at=row['recorded_at'],
                confirmed_at=confirmation.confirmed_at, condition=condition, kind=kind,
                matches=matched, basis=basis_label, status=row['status'],
                source='사용자 저장 확정 운임', confirmed_vehicle=confirmation.vehicle))
        except (ValueError, TypeError, KeyError, ShippingError):
            # A damaged amount is never guessed from another field or a current shipment.
            continue
    exact = [r for r in result if r['kind'] == 'exact']
    selected = exact or result
    return sorted(selected, key=lambda r: (-(_time(r['fare_at']) or float('-inf')), r['id']))
