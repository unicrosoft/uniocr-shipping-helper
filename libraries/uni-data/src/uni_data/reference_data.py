"""Reference data in a borrowed shipping transaction; no GUI or path discovery.

The repository owns the connection. Master edits never update shipment snapshots.
Legacy company identifiers remain stable; new identifiers are generated locally.
"""
from copy import deepcopy
import json
import re
from uuid import uuid4

from .shipping_store import ShippingError, timestamp, database_read

MASTER_FIELDS = {
    'companies': ('name', 'display_name', 'business_number', 'address', 'contact', 'phone', 'memo'),
    'customers': ('name', 'business_number', 'phone', 'memo', 'related_record'),
    'places': ('customer_id', 'name', 'address', 'contact', 'phone', 'memo'),
}
TABLES = {'companies': 'own_companies', 'customers': 'customers', 'places': 'delivery_places'}
COMMON = ('id', 'revision', 'state', 'active', 'created_at', 'updated_at')
SNAPSHOT_FIELDS = ('company_id', 'company_revision', 'company_name', 'customer_id',
    'customer_revision', 'customer_name', 'place_id', 'place_revision', 'place_name',
    'place_address', 'selected_contact', 'selected_phone', 'contact', 'phone')
SCHEMA = {'reference_meta': {'version'},
    **{TABLES[k]: set(COMMON + f + (('business_key',) if k != 'places' else ())) for k, f in MASTER_FIELDS.items()},
    'shipment_references': {'shipment_id', 'company_id', 'customer_id', 'place_id', 'payload_json'},
    'reference_events': {'id', 'kind', 'entity_id', 'at', 'action', 'before_json', 'after_json'},
    'shipment_reference_events': {'id', 'shipment_id', 'shipment_version', 'at', 'before_json', 'after_json'},
}


def _json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def business_key(value):
    cleaned = re.sub(r'[-\s]', '', value)
    return cleaned if re.fullmatch(r'[0-9]{10}', cleaned) else ''


def company_choices(store, record=None, *, selectable=False):
    """Explicit per-repository labels; never modify the legacy module constant."""
    from .jl_dispatch import COMPANIES
    c = store.connection
    if c.execute('PRAGMA user_version').fetchone()[0] < 8:
        return dict(COMPANIES)
    where = " WHERE active=1 AND state='ready'" if selectable else ''
    values = {'': '미지정', **{r['id']: r['display_name'] or r['name'] or '업체명 미입력 · 임시' for r in c.execute(
        'SELECT id,name,display_name FROM own_companies' + where + " ORDER BY CASE id WHEN 'jiwoo' THEN 0 WHEN 'hyundai' THEN 1 ELSE 2 END,created_at,id")}}
    ref = getattr(record, 'reference', None) if record is not None else None
    if record is not None and ref and ref['company_id'] == record.shipping_company:
        values[record.shipping_company] = ref['company_name']
    return values


def company_label(record):
    from .jl_dispatch import COMPANIES
    ref = getattr(record, 'reference', None)
    if ref and ref.get('company_id') == record.shipping_company:
        return ref['company_name'] or '미지정'
    return COMPANIES.get(record.shipping_company, '미지정')


def empty_snapshot():
    return {k: (0 if k.endswith('_revision') else None if k.endswith('_id') else '') for k in SNAPSHOT_FIELDS}


def decode_snapshot(value):
    if not isinstance(value, dict) or set(value) != set(SNAPSHOT_FIELDS):
        raise ShippingError('출고의 기준정보 연결을 확인하지 못했습니다. 기존 자료는 유지합니다.')
    for key, item in value.items():
        valid = (type(item) is int and item >= 0) if key.endswith('_revision') else (
            item is None or isinstance(item, str) and bool(item)) if key.endswith('_id') else isinstance(item, str) and '\x00' not in item
        if not valid:
            raise ShippingError('기준정보 연결 값이 올바르지 않습니다. 출고를 다시 확인해 주세요.')
    if any(bool(value[k]) != bool(value[k.replace('_id', '_revision')]) for k in ('company_id', 'customer_id', 'place_id')):
        raise ShippingError('선택한 기준정보 버전을 확인해 주세요.')
    return deepcopy(value)


def read_snapshot(store, identifier):
    if store.connection.execute('PRAGMA user_version').fetchone()[0] < 8:
        return None
    row = store.connection.execute('SELECT payload_json FROM shipment_references WHERE shipment_id=?', (identifier,)).fetchone()
    if row is None:
        raise ShippingError('출고의 기준정보 보관 기록이 없습니다. 정상 백업을 확인해 주세요.')
    try:
        return decode_snapshot(json.loads(row[0]))
    except (ValueError, TypeError) as exc:
        raise ShippingError('출고의 기준정보 보관 기록을 읽지 못했습니다.') from exc


def select_company(store, reference, code):
    ref = deepcopy(reference) if reference else empty_snapshot()
    if not code:
        ref.update(company_id=None, company_revision=0, company_name='')
    else:
        company = ReferenceStore(store).get('companies', code)
        if company['state'] != 'ready' or not company['active']:
            raise ShippingError('사용 중인 정식 업체를 선택해 주세요.')
        ref.update(company_id=code, company_revision=company['revision'], company_name=company['display_name'])
    return ref


def create_schema(c):
    for sql in (
        'CREATE TABLE reference_meta(version INTEGER NOT NULL)',
        'INSERT INTO reference_meta VALUES(1)',
        *('CREATE TABLE ' + TABLES[k] + '(id TEXT PRIMARY KEY,revision INTEGER NOT NULL CHECK(revision>0),'
          "state TEXT NOT NULL CHECK(state IN ('draft','ready')),active INTEGER NOT NULL CHECK(active IN (0,1)),"
          'created_at TEXT NOT NULL,updated_at TEXT NOT NULL,' + ','.join(
            f + (' TEXT NOT NULL REFERENCES customers(id)' if f == 'customer_id' else ' TEXT NOT NULL') for f in fs)
          + (',business_key TEXT NOT NULL' if k != 'places' else '') + ')' for k, fs in MASTER_FIELDS.items()),
        "CREATE UNIQUE INDEX reference_customer_number ON customers(business_key) WHERE state='ready' AND business_key!=''",
        'CREATE INDEX reference_customer_number_all ON customers(business_key)',
        'CREATE INDEX reference_places_customer ON delivery_places(customer_id)',
        'CREATE TABLE shipment_references(shipment_id TEXT PRIMARY KEY REFERENCES shipments(id),company_id TEXT REFERENCES own_companies(id),customer_id TEXT REFERENCES customers(id),place_id TEXT REFERENCES delivery_places(id),payload_json TEXT NOT NULL)',
        'CREATE TABLE reference_events(id INTEGER PRIMARY KEY,kind TEXT NOT NULL,entity_id TEXT NOT NULL,at TEXT NOT NULL,action TEXT NOT NULL,before_json TEXT NOT NULL,after_json TEXT NOT NULL)',
        'CREATE INDEX reference_event_entity ON reference_events(kind,entity_id,id)',
        'CREATE TABLE shipment_reference_events(id INTEGER PRIMARY KEY,shipment_id TEXT NOT NULL REFERENCES shipments(id),shipment_version INTEGER NOT NULL,at TEXT NOT NULL,before_json TEXT NOT NULL,after_json TEXT NOT NULL)',
        'CREATE INDEX shipment_reference_event_record ON shipment_reference_events(shipment_id,id)',
    ):
        c.execute(sql)
    from .jl_dispatch import COMPANIES
    now = timestamp()
    for key, name in COMPANIES.items():
        if not key:
            continue
        values = dict(id=key, revision=1, state='ready', active=1, created_at=now, updated_at=now,
                      **{f: '' for f in MASTER_FIELDS['companies']}, business_key='')
        values.update(name=name, display_name=name)
        c.execute('INSERT INTO own_companies(' + ','.join(values) + ') VALUES(' + ','.join('?' for _ in values) + ')', tuple(values.values()))
    for row in c.execute('SELECT id,shipping_company FROM shipments').fetchall():
        value = empty_snapshot()
        if row['shipping_company']:
            if row['shipping_company'] not in COMPANIES:
                raise ShippingError('기존 출고 회사의 연결을 확인하지 못했습니다.')
            value.update(company_id=row['shipping_company'], company_revision=1, company_name=COMPANIES[row['shipping_company']])
        c.execute('INSERT INTO shipment_references VALUES(?,?,?,?,?)', (row['id'], value['company_id'], None, None, _json(value)))


def validate_schema(c, *, required=False):
    present = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")} & SCHEMA.keys()
    if not present and not required:
        return
    if present and not required and c.execute('PRAGMA user_version').fetchone()[0] < 8:
        raise ShippingError('출고 형식과 기준정보 구조가 맞지 않습니다. 파일은 변경하지 않았습니다.')
    if present != SCHEMA.keys() or [r[0] for r in c.execute('SELECT version FROM reference_meta')] != [1]:
        raise ShippingError('기준정보 저장 형식을 확인하지 못했습니다. 초기화하지 않았습니다.')
    for name, columns in SCHEMA.items():
        if {r[1] for r in c.execute('PRAGMA table_info(' + name + ')')} != columns:
            raise ShippingError('기준정보 구조가 올바르지 않습니다. 정상 백업을 확인해 주세요.')
    for kind, table_name in TABLES.items():
        for row in c.execute('SELECT * FROM ' + table_name):
            r = dict(row)
            if (not isinstance(r['id'], str) or not r['id'] or type(r['revision']) is not int or r['revision'] < 1
                    or r['state'] not in ('draft', 'ready') or type(r['active']) is not int or r['active'] not in (0, 1)
                    or any(not isinstance(r[f], str) or '\x00' in r[f] for f in MASTER_FIELDS[kind])):
                raise ShippingError('기준정보 저장값을 확인하지 못했습니다.')
            if kind != 'places' and r['business_key'] != business_key(r['business_number']):
                raise ShippingError('기준정보의 사업자번호 연결을 확인하지 못했습니다.')
            required_fields = {'companies': ('name', 'display_name', 'business_number'), 'customers': ('name', 'business_number'),
                               'places': ('address', 'contact', 'phone')}[kind]
            if kind == 'companies' and r['id'] in ('jiwoo', 'hyundai'): required_fields = ('name', 'display_name')
            if r['state'] == 'ready' and (any(not r[f].strip() for f in required_fields)
                    or 'business_number' in required_fields and not r['business_key']):
                raise ShippingError('정식 기준정보의 필수값을 확인하지 못했습니다.')
    if c.execute('PRAGMA foreign_key_check').fetchone():
        raise ShippingError('기준정보의 연결 무결성을 확인하지 못했습니다.')
    if c.execute('SELECT 1 FROM shipments s LEFT JOIN shipment_references r ON r.shipment_id=s.id WHERE r.shipment_id IS NULL LIMIT 1').fetchone():
        raise ShippingError('출고별 기준정보 연결이 누락되었습니다.')
    for row in c.execute('SELECT r.*,s.shipping_company,p.customer_id AS place_customer FROM shipment_references r JOIN shipments s ON s.id=r.shipment_id LEFT JOIN delivery_places p ON p.id=r.place_id'):
        try:
            v = decode_snapshot(json.loads(row['payload_json']))
        except (TypeError, ValueError) as exc:
            raise ShippingError('출고 기준정보 보관 내용을 확인하지 못했습니다.') from exc
        if (any(row[k] != v[k] for k in ('company_id', 'customer_id', 'place_id'))
                or (row['shipping_company'] or None) != v['company_id']
                or v['place_id'] and row['place_customer'] != v['customer_id']):
            raise ShippingError('출고 회사·거래처·납품 장소의 관계가 맞지 않습니다.')


class ReferenceStore:
    """Master operations borrow the owner's transaction, including nested savepoints."""
    def __init__(self, owner):
        self.owner = owner

    @property
    def connection(self):
        if self.owner.connection is None:
            raise ShippingError('기준정보 자료가 닫혀 있습니다. 다시 열어 주세요.')
        return self.owner.connection

    @database_read
    def get(self, kind, identifier):
        if kind not in TABLES:
            raise ShippingError('기준정보 종류를 다시 선택해 주세요.')
        row = self.connection.execute('SELECT * FROM ' + TABLES[kind] + ' WHERE id=?', (identifier,)).fetchone()
        if row is None:
            raise ShippingError('선택한 기준정보를 찾지 못했습니다. 입력은 유지합니다.')
        return dict(row)

    @database_read
    def list(self, kind, *, query='', customer_id=None):
        if kind not in TABLES or not isinstance(query, str):
            raise ShippingError('기준정보 종류를 다시 선택해 주세요.')
        clauses = []; args = []
        if customer_id is not None:
            if kind != 'places':
                raise ShippingError('납품 장소에서 거래처를 선택해 주세요.')
            clauses.append('customer_id=?'); args.append(customer_id)
        if query.strip():
            escaped = query.strip().replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')
            search_fields = tuple(f for f in MASTER_FIELDS[kind] if f != 'customer_id') + (('business_key',) if kind != 'places' else ())
            clauses.append('(' + ' OR '.join(f + " LIKE ? ESCAPE '\\'" for f in search_fields) + ')')
            args.extend(['%' + escaped + '%'] * len(search_fields))
        return [dict(r) for r in self.connection.execute('SELECT * FROM ' + TABLES[kind]
            + (' WHERE ' + ' AND '.join(clauses) if clauses else '') + ' ORDER BY created_at,id', args)]

    @database_read
    def customer_number_matches(self, number, *, exclude=None):
        if not isinstance(number,str) or exclude is not None and not isinstance(exclude,str):
            raise ShippingError('사업자번호를 다시 확인해 주세요.')
        key=business_key(number)
        if not key:return []
        return [dict(r) for r in self.connection.execute(
            'SELECT * FROM customers WHERE business_key=? AND id!=? ORDER BY created_at,id',(key,exclude or ''))]

    @database_read
    def history(self, kind, identifier):
        self.get(kind, identifier)
        result=[]
        for row in self.connection.execute('SELECT * FROM reference_events WHERE kind=? AND entity_id=? ORDER BY id', (kind, identifier)):
            try:
                for key in ('before_json','after_json'):
                    value=json.loads(row[key])
                    if value is not None and (not isinstance(value,dict) or any(not isinstance(value.get(f),str) for f in MASTER_FIELDS[kind])):
                        raise ValueError()
            except (ValueError,TypeError) as exc:
                raise ShippingError('기준정보 변경 이력을 읽지 못했습니다. 기존 자료는 유지합니다. 정상 백업을 확인해 주세요.') from exc
            result.append(dict(row))
        return result

    def save(self, kind, values, *, identifier=None, revision=0, state=None, active=None):
        self.connection  # Check the borrowed repository before starting any write.
        if kind not in MASTER_FIELDS or state not in (None, 'draft', 'ready') or (active is not None and type(active) is not bool) or type(revision) is not int:
            raise ShippingError('기준정보 저장 항목을 다시 확인해 주세요.')
        if not isinstance(values, dict) or set(values) != set(MASTER_FIELDS[kind]) or any(not isinstance(v, str) or '\x00' in v for v in values.values()):
            raise ShippingError('기준정보 입력 항목을 확인해 주세요.')
        if not any(v.strip() for k, v in values.items() if k != 'customer_id'):
            raise ShippingError('저장할 내용을 입력해 주세요. 빈 자료는 등록하지 않았습니다.')
        with self.owner._transaction():
            before = self.get(kind, identifier) if identifier else None
            state = state if state is not None else before['state'] if before else 'draft'
            active = active if active is not None else bool(before['active']) if before else True
            if (before and before['revision'] != revision) or (before is None and revision != 0):
                raise ShippingError('다른 창에서 이 기준정보가 변경되었습니다. 입력은 유지합니다. 최신 내용을 확인해 주세요.')
            if kind == 'places':
                customer = self.get('customers', values['customer_id'])
                if before and before['customer_id'] != values['customer_id']:
                    raise ShippingError('납품 장소를 다른 거래처로 옮기지 않았습니다.')
                newly_selectable = before is None or before['state'] != 'ready' or (not before['active'] and active)
                if state == 'ready' and newly_selectable and (customer['state'] != 'ready' or not customer['active']):
                    raise ShippingError('먼저 거래처의 필수정보와 사용 상태를 확인해 주세요.')
            required = {'companies': ('name', 'display_name', 'business_number'), 'customers': ('name', 'business_number'),
                        'places': ('address', 'contact', 'phone')}[kind]
            if kind == 'companies' and identifier in ('jiwoo', 'hyundai'):
                required = ('name', 'display_name')  # Preserve existing selectable companies.
            if state == 'ready' and any(not values[f].strip() for f in required):
                raise ShippingError('필수정보가 부족합니다. 임시 저장하거나 내용을 채워 주세요.')
            key = business_key(values.get('business_number', ''))
            if state == 'ready' and 'business_number' in required and not key:
                raise ShippingError('사업자번호를 숫자 10자리로 확인하거나 임시 저장해 주세요.')
            if kind == 'customers' and state == 'ready' and key:
                conflict = self.owner.connection.execute("SELECT name FROM customers WHERE business_key=? AND state='ready' AND id!=?", (key, identifier or '')).fetchone()
                if conflict:
                    raise ShippingError('같은 사업자번호의 거래처가 있습니다. 기존 거래처를 확인하고 납품 장소를 추가해 주세요.')
            now = timestamp()
            record = dict(id=identifier or uuid4().hex, revision=revision + 1, state=state, active=int(active),
                          created_at=before['created_at'] if before else now, updated_at=now, **values)
            if kind != 'places': record['business_key'] = key
            if before and all(before[k] == record[k] for k in (*values, 'state', 'active')):
                return before
            columns = tuple(record)
            if before:
                self.owner.connection.execute('UPDATE ' + TABLES[kind] + ' SET ' + ','.join(k + '=?' for k in columns if k != 'id') + ' WHERE id=?',
                    [record[k] for k in columns if k != 'id'] + [identifier])
            else:
                self.owner.connection.execute('INSERT INTO ' + TABLES[kind] + '(' + ','.join(columns) + ') VALUES(' + ','.join('?' for _ in columns) + ')', tuple(record.values()))
            self.owner.connection.execute('INSERT INTO reference_events(kind,entity_id,at,action,before_json,after_json) VALUES(?,?,?,?,?,?)',
                (kind, record['id'], now, '수정' if before else '등록', _json(before), _json(record)))
            return record

    @database_read
    def select(self, record, *, customer_id=None, place_id=None):
        """Detached proposal only. Apply/save is owned by the current editor."""
        ref = deepcopy(record.reference) if record.reference else empty_snapshot()
        if place_id and not customer_id:
            raise ShippingError('납품 장소의 거래처를 먼저 선택해 주세요.')
        customer = self.get('customers', customer_id) if customer_id else None
        place = self.get('places', place_id) if place_id else None
        for value in (customer, place):
            if value and (not value['active'] or value['state'] != 'ready'):
                raise ShippingError('정식 저장·사용 중인 기준정보를 선택해 주세요.')
        if place and place['customer_id'] != customer_id:
            raise ShippingError('현재 거래처의 납품 장소만 선택할 수 있습니다.')
        ref.update(customer_id=customer_id, customer_revision=customer['revision'] if customer else 0,
                   customer_name=customer['name'] if customer else '', place_id=place_id,
                   place_revision=place['revision'] if place else 0, place_name=place['name'] if place else '',
                   place_address=place['address'] if place else '', selected_contact=place['contact'] if place else '',
                   selected_phone=place['phone'] if place else '')
        if place: ref.update(contact=place['contact'], phone=place['phone'])
        return ref


def prepare(owner, record, before):
    """Validate source revisions before writing a detached snapshot with the shipment."""
    repo = ReferenceStore(owner)
    ref = decode_snapshot(record.reference) if record.reference else empty_snapshot()
    previous = before.reference if before else None
    code = record.shipping_company
    if code:
        company = repo.get('companies', code)
        if not previous or previous['company_id'] != code:
            if not company['active'] or company['state'] != 'ready':
                raise ShippingError('사용 중인 정식 업체를 선택해 주세요.')
            if ref['company_id'] == code and (ref['company_revision'] != company['revision'] or ref['company_name'] != company['display_name']):
                raise ShippingError('선택한 업체가 변경되었습니다. 최신 업체 정보를 다시 선택해 주세요. 입력은 유지합니다.')
            ref.update(company_id=code, company_revision=company['revision'], company_name=company['display_name'])
        elif ref['company_id'] != code:
            raise ShippingError('선택한 회사와 출고의 회사 연결을 다시 확인해 주세요.')
        elif any(ref[k] != previous[k] for k in ('company_revision', 'company_name')):
            if (not company['active'] or company['state'] != 'ready' or ref['company_revision'] != company['revision']
                    or ref['company_name'] != company['display_name']):
                raise ShippingError('다시 적용할 업체 정보를 확인해 주세요. 기존 출고는 유지합니다.')
    else:
        ref.update(company_id=None, company_revision=0, company_name='')
    for kind, prefix in (('customers', 'customer'), ('places', 'place')):
        identifier = ref[prefix + '_id']
        if not identifier: continue
        entity = repo.get(kind, identifier)
        evidence = {'customer_name': 'name'} if kind == 'customers' else {
            'place_name': 'name', 'place_address': 'address', 'selected_contact': 'contact', 'selected_phone': 'phone'}
        changed = not previous or any(ref[k] != previous[k] for k in (prefix + '_id', prefix + '_revision', *evidence))
        if changed and (not entity['active'] or entity['state'] != 'ready' or entity['revision'] != ref[prefix + '_revision']):
            raise ShippingError('선택한 기준정보가 변경되었습니다. 입력을 유지한 채 최신 자료를 다시 선택해 주세요.')
        if changed:
            if any(ref[key] != entity[field] for key, field in evidence.items()):
                raise ShippingError('선택 당시의 기준정보 근거가 다릅니다. 현재 자료를 다시 선택해 주세요.')
        if kind == 'places' and entity['customer_id'] != ref['customer_id']:
            raise ShippingError('거래처와 납품 장소가 서로 다릅니다.')
    record.reference = ref


def write_snapshot(owner, record, before):
    ref = record.reference
    owner.connection.execute('INSERT INTO shipment_references VALUES(?,?,?,?,?) ON CONFLICT(shipment_id) DO UPDATE SET company_id=excluded.company_id,customer_id=excluded.customer_id,place_id=excluded.place_id,payload_json=excluded.payload_json',
        (record.id, ref['company_id'], ref['customer_id'], ref['place_id'], _json(ref)))
    old = before.reference if before else None
    if old != ref:
        owner.connection.execute('INSERT INTO shipment_reference_events(shipment_id,shipment_version,at,before_json,after_json) VALUES(?,?,?,?,?)',
            (record.id, record.version, timestamp(), _json(old), _json(ref)))
