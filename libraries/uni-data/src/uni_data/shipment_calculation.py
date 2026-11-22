"""Detached shipment calculation snapshots; no GUI, default paths or network.

Item's five-field contract remains unchanged. All amounts are exact decimal
strings. Source catalog rows are checked only when explicitly selected/refreshed.
"""
from copy import deepcopy
from dataclasses import asdict
from decimal import Decimal, localcontext
import json
from uuid import uuid4

from .catalog_data import number
from .shipping_store import ShippingError, timestamp

PRODUCT = ('id', 'revision', 'name', 'spec', 'box_units', 'unit', 'loading', 'pallet_kind', 'pallet_size')
CUSTOMER = ('id', 'revision', 'name', 'business_number')
PRICE = ('id', 'revision', 'customer_id', 'product_id', 'amount', 'amount_decimal', 'tax')
ITEM = ('name', 'quantity', 'unit', 'specification', 'note')
SIGNATURE = ('name', 'quantity', 'unit', 'specification')
TAX = {'unknown': '세금 미확인', 'included': '세금 포함', 'excluded': '세금 별도'}


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'))


def item_value(item):
    return asdict(item) if not isinstance(item, dict) else deepcopy(item)


def signature(item):
    return {k: item[k] for k in SIGNATURE}


def decimal(text):
    value = number(text)
    if not value:
        raise ShippingError('단가·금액이 미정입니다. 숫자를 직접 확인해 주세요. 0원으로 채우지 않습니다.')
    return Decimal(value)


def box_count(item):
    if item['unit'].strip() != '박스':
        raise ShippingError('박스 단위를 확인해 주세요. 다른 단위는 자동 변환하지 않습니다.')
    raw = number(item['quantity'], integer=True)
    if not raw:
        raise ShippingError('계산할 박스 수가 미정입니다. 원래 수량 표현은 유지합니다.')
    return int(Decimal(raw))


def exact_sum(values):
    values = [Decimal(v) for v in values]
    with localcontext() as c:
        c.prec = max([28] + [len(v.as_tuple().digits) + abs(v.as_tuple().exponent) + v.adjusted() + 8 for v in values]) + len(str(len(values)))
        return format(sum(values, Decimal(0)), 'f')


def calculate(item, binding, unit_price, manual_amount=''):
    qty = box_count(item); unit = decimal(unit_price)
    with localcontext() as c:
        c.prec = max(28, len(str(qty)) + len(unit.as_tuple().digits) + abs(unit.as_tuple().exponent) + 8)
        computed = format(Decimal(qty) * unit, 'f')
    product = (binding or {}).get('product') or {}
    capacity = product.get('loading', '')
    cap = int(Decimal(number(capacity, integer=True, positive=True))) if capacity else None
    return dict(boxes=qty, unit_price=unit_price, calculated=computed,
                final=format(decimal(manual_amount), 'f') if manual_amount.strip() else computed,
                pallets=qty // cap if cap else None, loose=qty % cap if cap else None)


def new_line(item, key=None):
    value = item_value(item)
    return dict(key=key or uuid4().hex, item=value, original=deepcopy(value), binding=None, applied=None, pending=None)


def state(line, customer_id):
    if not line['applied']:
        return '기준 미연결' if not line['binding'] else '계산 확인 필요'
    if line['applied']['customer_id'] != customer_id:
        return '거래처 변경 · 재확인'
    if line['pending'] is not None:
        return '계산 후보 검토 중'
    if signature(line['item']) != line['applied']['signature'] or line['binding'] != line['applied']['basis']:
        return '입력 변경 · 계산 확인'
    return '행 검수 완료'


def selected(owner, product_id, customer_id):
    p = owner.catalog.get('products', product_id)
    if p['state'] != 'ready' or not p['active']:
        raise ShippingError('사용 중인 정식 제품을 직접 선택해 주세요.')
    customer = owner.references.get('customers', customer_id) if customer_id else None
    if customer and (customer['state'] != 'ready' or not customer['active']):
        raise ShippingError('현재 거래처 연결을 다시 확인해 주세요.')
    match=owner.catalog.connection.execute('SELECT id FROM catalog_prices WHERE customer_id=? AND product_id=?',(customer_id,product_id)).fetchone()
    price=owner.catalog.get('prices',match[0]) if match else None
    prices = [price] if price and price['state']=='ready' and price['active'] and not owner.catalog.issues(price) else []
    return dict(product={k:p[k] for k in PRODUCT}, customer={k:customer[k] for k in CUSTOMER} if customer else None,
                price={k:prices[0][k] for k in PRICE} if prices else None)


def choose(line, binding):
    line['binding'] = deepcopy(binding)
    p = binding['product']
    line['item'].update(name=p['name'], specification=p['spec'])
    if not line['item']['unit']:
        line['item']['unit'] = p['unit']
    # Preserve previously applied/manual values, but invalidate their basis.
    line['pending'] = None


def draft(line):
    if line['pending'] is not None:
        return deepcopy(line['pending'])
    applied = line['applied'] or {}; price = (line['binding'] or {}).get('price') or {}
    unit = applied.get('unit_price', price.get('amount', ''))
    if applied.get('origin') != 'manual' and applied.get('basis') != line['binding']:
        unit = price.get('amount', unit)
    return dict(unit_price=unit, manual_amount=applied.get('manual_amount', ''), note=applied.get('note', ''),
                manual_confirm=applied.get('origin') == 'manual')


def confirm(line, customer_id, values, *, customer=None):
    binding = deepcopy(line['binding']) or dict(product=None, customer=None, price=None)
    price = binding.get('price') or {}
    linked_customer = (binding.get('customer') or {}).get('id')
    if (not price or linked_customer != customer_id) and not values['manual_confirm']:
        raise ShippingError('현재 거래처의 단가를 선택하거나 수기 단가를 직접 확인해 주세요.')
    if linked_customer != customer_id:
        binding.update(customer=deepcopy(customer), price=None)
        price = {}
    result = calculate(line['item'], binding, values['unit_price'], values['manual_amount'])
    line['binding'] = binding
    line['applied'] = result | dict(manual_amount=values['manual_amount'], note=values['note'],
        tax=price.get('tax', 'unknown'), origin='manual' if values['manual_confirm'] or number(values['unit_price']) != price.get('amount_decimal') else 'catalog',
        signature=signature(line['item']), basis=deepcopy(binding), customer_id=customer_id, confirmed_at=timestamp())
    line['pending'] = None


def summary(payload, customer_id):
    result = dict(boxes=0, pallets=0, loose=0, pending=0, loading_pending=0, groups={})
    values = {}
    for line in (payload or {}).get('lines', []):
        if state(line, customer_id) != '행 검수 완료':
            result['pending'] += 1
            continue
        a = line['applied']; result['boxes'] += a['boxes']
        if a['pallets'] is None:
            result['loading_pending'] += 1
        else:
            result['pallets'] += a['pallets']; result['loose'] += a['loose']
        values.setdefault(a['tax'], []).append(a['final'])
    result['groups'] = {k:exact_sum(v) for k,v in values.items()}
    return result


def plan_basis(payload):
    return sorted([[l['key'], l['item']['quantity'], l['item']['unit'],
                    ((l['binding'] or {}).get('product') or {}).get('id'),
                    *[((l['binding'] or {}).get('product') or {}).get(k) for k in
                      ('name','spec','box_units','unit','loading','pallet_kind','pallet_size')]]
                   for l in payload['lines']])


def set_plan(payload, pallets, loose, note):
    if any(type(v) is not int or v < 0 for v in (pallets, loose)) or not isinstance(note, str):
        raise ShippingError('준비수량을 0 이상의 정수로 입력해 주세요.')
    payload['plan'] = dict(pallets=pallets, loose=loose, note=note, basis=plan_basis(payload))


def plan_current(payload, customer_id):
    return bool(payload and payload['plan'] and payload['plan']['basis'] == plan_basis(payload)
                and not summary(payload, customer_id)['pending'])


def _strings(obj, fields):
    return isinstance(obj, dict) and set(obj) == set(fields) and all(isinstance(obj[k], str) and '\0' not in obj[k] for k in fields)


def _binding(value):
    if value is None:
        return
    if not isinstance(value, dict) or set(value) != {'product','customer','price'}:
        raise ValueError()
    for name, fields in (('product', PRODUCT), ('customer', CUSTOMER), ('price', PRICE)):
        row = value[name]
        if row is None:
            continue
        if not isinstance(row, dict) or set(row) != set(fields) or not row['id'] or type(row['revision']) is not int or row['revision'] < 1:
            raise ValueError()
        if not all(isinstance(row[k], str) and '\0' not in row[k] for k in fields if k != 'revision'):
            raise ValueError()
        if name == 'product':
            for key in ('loading', 'box_units'): number(row[key], integer=True, positive=True)
        if name == 'price':
            if number(row['amount']) != row['amount_decimal'] or row['tax'] not in TAX: raise ValueError()
    if value['price'] and (not value['product'] or not value['customer'] or
            value['price']['product_id'] != value['product']['id'] or value['price']['customer_id'] != value['customer']['id']):
        raise ValueError()


def validate(payload, items=None):
    if payload is None:
        return
    try:
        if (not isinstance(payload, dict) or set(payload) != {'version','lines','plan'} or type(payload['version']) is not int
                or payload['version'] != 1 or not isinstance(payload['lines'], list) or len(encode(payload).encode()) > 4*1024*1024):
            raise ValueError()
        keys = set()
        for line in payload['lines']:
            if not isinstance(line, dict) or set(line) != {'key','item','original','binding','applied','pending'}:
                raise ValueError()
            key = line['key']
            if not isinstance(key, str) or not key or len(key)>128 or key in keys: raise ValueError()
            keys.add(key)
            if not _strings(line['item'], ITEM) or not _strings(line['original'], ITEM): raise ValueError()
            _binding(line['binding'])
            pending = line['pending']
            if pending is not None and (not isinstance(pending, dict) or set(pending) != {'unit_price','manual_amount','note','manual_confirm'} or
                    type(pending['manual_confirm']) is not bool or not all(isinstance(pending[k], str) and '\0' not in pending[k] for k in ('unit_price','manual_amount','note'))):
                raise ValueError()
            a = line['applied']
            if a is not None:
                if set(a) != {'boxes','unit_price','calculated','final','pallets','loose','manual_amount','note','tax','origin','signature','basis','customer_id','confirmed_at'}: raise ValueError()
                _binding(a['basis'])
                if not _strings(a['signature'], SIGNATURE) or a['tax'] not in TAX or a['origin'] not in ('manual','catalog'): raise ValueError()
                if a['customer_id'] is not None and not isinstance(a['customer_id'], str): raise ValueError()
                if a['tax'] != (((a['basis'] or {}).get('price') or {}).get('tax','unknown')) or a['customer_id'] != (((a['basis'] or {}).get('customer') or {}).get('id')): raise ValueError()
                if not all(isinstance(a[k],str) for k in ('manual_amount','note','unit_price','calculated','final','confirmed_at')): raise ValueError()
                expected = calculate(a['signature'], a['basis'], a['unit_price'], a['manual_amount'])
                if any(type(a[k]) != type(v) or a[k] != v for k,v in expected.items()): raise ValueError()
        if items is not None and [l['item'] for l in payload['lines']] != [item_value(i) for i in items]:
            raise ShippingError('품목과 계산 연결이 다릅니다. 품목·수량 화면에서 연결을 확인해 주세요. 입력은 유지합니다.')
        plan = payload['plan']
        if plan is not None and (not isinstance(plan, dict) or set(plan) != {'pallets','loose','note','basis'} or
                any(type(plan[k]) is not int or plan[k]<0 for k in ('pallets','loose')) or not isinstance(plan['note'], str) or not isinstance(plan['basis'],list)):
            raise ValueError()
    except (ValueError, KeyError, TypeError, OverflowError, RecursionError) as exc:
        raise ShippingError('출고 계산 자료의 형식·근거를 확인하지 못했습니다. 원래 자료는 변경하지 않았습니다.') from exc


def create_schema(c):
    c.execute('CREATE TABLE shipment_calculation_meta(version INTEGER NOT NULL)')
    c.execute('INSERT INTO shipment_calculation_meta VALUES(1)')
    c.execute('CREATE TABLE shipment_calculations(shipment_id TEXT PRIMARY KEY REFERENCES shipments(id),shipment_version INTEGER NOT NULL,payload_json TEXT NOT NULL)')


def validate_schema(c, *, required=False):
    names = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")} & {'shipment_calculation_meta','shipment_calculations'}
    if not names and not required: return
    if not required or names != {'shipment_calculation_meta','shipment_calculations'}:
        raise ShippingError('출고 계산 저장 형식을 확인하지 못했습니다.')
    if [r[0] for r in c.execute('SELECT version FROM shipment_calculation_meta')] != [1]:
        raise ShippingError('출고 계산 자료의 버전을 지원하지 않습니다.')
    for name, fields in (('shipment_calculation_meta',{'version'}),('shipment_calculations',{'shipment_id','shipment_version','payload_json'})):
        if {r[1] for r in c.execute('PRAGMA table_info('+name+')')} != fields: raise ShippingError('출고 계산 구조가 올바르지 않습니다.')
    if {(r[3],r[2],r[4]) for r in c.execute('PRAGMA foreign_key_list(shipment_calculations)')} != {('shipment_id','shipments','id')}:
        raise ShippingError('출고 계산의 소유 연결을 확인하지 못했습니다.')
    for row in c.execute('SELECT x.*,s.version FROM shipment_calculations x JOIN shipments s ON s.id=x.shipment_id'):
        if row['shipment_version'] != row['version']: raise ShippingError('출고 계산 저장 시점이 다릅니다.')
        items = [dict(r) for r in c.execute('SELECT name,quantity,unit,specification,note FROM items WHERE shipment_id=? ORDER BY position',(row['shipment_id'],))]
        value=decode(row['payload_json'])
        if value is None:raise ShippingError('출고 계산 저장값을 확인하지 못했습니다.')
        validate(value, items)


def decode(raw):
    try:
        if len(raw.encode()) > 4*1024*1024: raise ValueError()
        value = json.loads(raw)
    except (ValueError, TypeError, RecursionError) as exc:
        raise ShippingError('출고 계산 자료를 읽지 못했습니다. 정상 백업을 확인해 주세요.') from exc
    validate(value)
    return value


def read(owner, identifier):
    row = owner.connection.execute('SELECT payload_json FROM shipment_calculations WHERE shipment_id=?',(identifier,)).fetchone()
    return decode(row[0]) if row else None


def prepare(owner, record, before):
    if before is not None and before.calculation is not None and record.calculation is None:
        raise ShippingError('기존 출고 계산 자료가 빠졌습니다. 품목·수량 화면에서 연결을 확인해 주세요. 이전 저장값은 유지합니다.')
    validate(record.calculation, record.items)
    previous = {l['key']:l for l in (before.calculation or {}).get('lines', [])} if before else {}
    for line in (record.calculation or {}).get('lines', []):
        old = previous.get(line['key'], {}).get('binding') or {}
        binding = line['binding'] or {}
        for name, fields in (('product',PRODUCT),('customer',CUSTOMER),('price',PRICE)):
            row = binding.get(name)
            if row is None or row == old.get(name): continue
            current = owner.references.get('customers',row['id']) if name=='customer' else owner.catalog.get('products' if name=='product' else 'prices',row['id'])
            if not current['active'] or current['state'] != 'ready' or any(current[k] != row[k] for k in fields):
                raise ShippingError('선택한 제품·단가가 변경되었습니다. 입력을 유지한 채 최신 기준을 다시 선택해 주세요.')
            if name=='price' and owner.catalog.issues(current):
                raise ShippingError('현재 단가의 연결 확인이 필요합니다. 직접 확인한 단가를 선택해 주세요.')


def write(owner, record):
    if record.calculation is None:
        owner.connection.execute('DELETE FROM shipment_calculations WHERE shipment_id=?',(record.id,))
    else:
        owner.connection.execute('INSERT INTO shipment_calculations VALUES(?,?,?) ON CONFLICT(shipment_id) DO UPDATE SET shipment_version=excluded.shipment_version,payload_json=excluded.payload_json',
                                 (record.id,record.version,encode(record.calculation)))
