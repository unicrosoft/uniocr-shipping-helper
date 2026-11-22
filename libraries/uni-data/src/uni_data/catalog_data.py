"""Product/loading/current-price repository. Borrows the shipping transaction.

No path discovery, Qt, OCR, network or shipment writes. Original numeric text is
kept separately from exact decimal values. Customer identities survive DB8 restores.
"""
from decimal import Decimal, InvalidOperation
import json
import re
from uuid import uuid4

from .shipping_store import ShippingError, database_read, timestamp

PRODUCT_FIELDS = ('name', 'spec', 'box_units', 'unit', 'loading', 'pallet_kind',
                  'pallet_size', 'loading_note', 'label_type', 'slots', 'per_line', 'formtec', 'memo')
LOADING_FIELDS = ('loading', 'pallet_kind', 'pallet_size', 'loading_note')
BASE_FIELDS = tuple(f for f in PRODUCT_FIELDS if f not in LOADING_FIELDS)
PRICE_FIELDS = ('customer_id', 'product_id', 'amount', 'tax', 'note')
CUSTOMER_BASIS = ('id', 'revision', 'name', 'business_number')
PRODUCT_BASIS = ('id', 'revision', 'name', 'spec', 'box_units', 'unit')
TABLE_ORDER = ('catalog_meta', 'catalog_products', 'catalog_loading', 'catalog_customer_identities',
               'catalog_prices', 'catalog_events', 'catalog_imports', 'catalog_import_rows')
COMMON = ('id', 'revision', 'state', 'active', 'created_at', 'updated_at')
SCHEMA = {
    'catalog_meta': {'version'},
    'catalog_products': set(COMMON + BASE_FIELDS),
    'catalog_loading': set(('product_id', 'revision', 'confirmed_at') + LOADING_FIELDS),
    'catalog_customer_identities': {'id', 'created_at'},
    'catalog_prices': set(COMMON + PRICE_FIELDS + ('amount_decimal', 'basis_json')),
    'catalog_events': {'id', 'kind', 'entity_id', 'at', 'before_json', 'after_json'},
    'catalog_imports': {'id', 'at', 'filename', 'sha256', 'source'},
    'catalog_import_rows': {'id', 'import_id', 'sheet', 'row_number', 'kind', 'entity_id', 'review_json'},
}


def encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def number(text, *, integer=False, positive=False):
    """Only explicit decimal/grouped input; no expressions or float arithmetic."""
    if not isinstance(text, str) or len(text) > 100:
        raise ShippingError('수량·금액을 숫자로 확인해 주세요.')
    if not text.strip():
        return ''
    value = text.strip()
    if not re.fullmatch(r'(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)(?:\.[0-9]+)?', value):
        raise ShippingError('수량·금액은 숫자로 입력해 주세요. 수식이나 단위는 별도 칸에 적어 주세요.')
    try:
        dec = Decimal(value.replace(',', ''))
    except InvalidOperation as exc:
        raise ShippingError('숫자를 확인해 주세요.') from exc
    if integer and dec != dec.to_integral_value() or positive and dec <= 0:
        raise ShippingError('포장·적재 수량은 확인된 양의 정수로 입력하거나 미정으로 비워 주세요.')
    return format(dec, 'f')


def check_values(kind, values, state):
    fields = PRODUCT_FIELDS if kind == 'products' else PRICE_FIELDS
    if (not isinstance(values, dict) or set(values) != set(fields)
            or any(not isinstance(v, str) or '\x00' in v for v in values.values())
            or state not in ('draft', 'ready')):
        raise ShippingError('제품·단가 입력 항목을 다시 확인해 주세요.')
    if not any(v.strip() for k, v in values.items() if k not in ('customer_id', 'product_id', 'tax')):
        raise ShippingError('저장할 내용을 입력해 주세요. 빈 자료는 등록하지 않았습니다.')
    if kind == 'products':
        for key in ('box_units', 'loading', 'slots', 'per_line'):
            number(values[key], integer=True, positive=True)
        if state == 'ready' and not values['name'].strip():
            raise ShippingError('정식 제품은 제품명이 필요합니다.')
    else:
        number(values['amount'])
        if values['tax'] not in ('unknown', 'excluded', 'included'):
            raise ShippingError('세금 포함 여부를 확인해 주세요.')
        if not values['customer_id'] or not values['product_id']:
            raise ShippingError('단가의 거래처와 제품을 직접 선택해 주세요.')
        if state == 'ready' and not values['amount'].strip():
            raise ShippingError('정식 단가는 금액을 입력해 주세요. 0원과 미입력은 구분합니다.')


def create_schema(c):
    statements = [
        'CREATE TABLE catalog_meta(version INTEGER NOT NULL)',
        'INSERT INTO catalog_meta VALUES(1)',
        'CREATE TABLE catalog_products(id TEXT PRIMARY KEY,revision INTEGER NOT NULL CHECK(revision>0),'
        "state TEXT NOT NULL CHECK(state IN ('draft','ready')),active INTEGER NOT NULL CHECK(active IN (0,1)),"
        'created_at TEXT NOT NULL,updated_at TEXT NOT NULL,' + ','.join(f+' TEXT NOT NULL' for f in BASE_FIELDS)+')',
        'CREATE TABLE catalog_loading(product_id TEXT PRIMARY KEY REFERENCES catalog_products(id),revision INTEGER NOT NULL CHECK(revision>0),confirmed_at TEXT NOT NULL,'
        + ','.join(f+' TEXT NOT NULL' for f in LOADING_FIELDS)+')',
        'CREATE TABLE catalog_customer_identities(id TEXT PRIMARY KEY,created_at TEXT NOT NULL)',
        'CREATE TABLE catalog_prices(id TEXT PRIMARY KEY,revision INTEGER NOT NULL CHECK(revision>0),'
        "state TEXT NOT NULL CHECK(state IN ('draft','ready')),active INTEGER NOT NULL CHECK(active IN (0,1)),"
        'created_at TEXT NOT NULL,updated_at TEXT NOT NULL,customer_id TEXT NOT NULL REFERENCES catalog_customer_identities(id),'
        'product_id TEXT NOT NULL REFERENCES catalog_products(id),amount TEXT NOT NULL,amount_decimal TEXT NOT NULL,'
        "tax TEXT NOT NULL CHECK(tax IN ('unknown','excluded','included')),note TEXT NOT NULL,basis_json TEXT NOT NULL,UNIQUE(customer_id,product_id))",
        'CREATE TABLE catalog_events(id INTEGER PRIMARY KEY,kind TEXT NOT NULL,entity_id TEXT NOT NULL,at TEXT NOT NULL,before_json TEXT NOT NULL,after_json TEXT NOT NULL)',
        'CREATE INDEX catalog_event_entity ON catalog_events(kind,entity_id,id)',
        'CREATE TABLE catalog_imports(id TEXT PRIMARY KEY,at TEXT NOT NULL,filename TEXT NOT NULL,sha256 TEXT NOT NULL,source BLOB NOT NULL)',
        'CREATE TABLE catalog_import_rows(id INTEGER PRIMARY KEY,import_id TEXT NOT NULL REFERENCES catalog_imports(id),sheet TEXT NOT NULL,row_number INTEGER NOT NULL,kind TEXT NOT NULL,entity_id TEXT NOT NULL,review_json TEXT NOT NULL)',
        'CREATE INDEX catalog_import_source ON catalog_imports(sha256)',
        'CREATE INDEX catalog_price_customer ON catalog_prices(customer_id)',
    ]
    for statement in statements:
        c.execute(statement)


def validate_schema(c, *, required=False):
    present = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")} & SCHEMA.keys()
    if not present and not required:
        return
    if not required or present != SCHEMA.keys() or [r[0] for r in c.execute('SELECT version FROM catalog_meta')] != [1]:
        raise ShippingError('제품·단가 저장 형식을 확인하지 못했습니다. 초기화하지 않았습니다.')
    for name, fields in SCHEMA.items():
        if {r[1] for r in c.execute('PRAGMA table_info('+name+')')} != fields:
            raise ShippingError('제품·단가 구조가 올바르지 않습니다. 정상 백업을 확인해 주세요.')
    if c.execute('PRAGMA foreign_key_check').fetchone():
        raise ShippingError('제품·단가 연결을 확인하지 못했습니다.')
    expected_links = {'catalog_loading': {('product_id','catalog_products','id')},
        'catalog_prices': {('customer_id','catalog_customer_identities','id'), ('product_id','catalog_products','id')},
        'catalog_import_rows': {('import_id','catalog_imports','id')}}
    for table, expected in expected_links.items():
        actual = {(r[3], r[2], r[4]) for r in c.execute('PRAGMA foreign_key_list('+table+')')}
        if actual != expected:
            raise ShippingError('제품·단가의 연결 보호 구조를 확인하지 못했습니다.')
    if c.execute('SELECT 1 FROM catalog_products p LEFT JOIN catalog_loading l ON l.product_id=p.id WHERE l.product_id IS NULL OR l.revision!=p.revision LIMIT 1').fetchone():
        raise ShippingError('제품의 적재 기준 연결을 확인하지 못했습니다.')
    for kind, sql in (('products', 'SELECT p.*,'+','.join('l.'+f for f in LOADING_FIELDS)+' FROM catalog_products p JOIN catalog_loading l ON l.product_id=p.id'),
                      ('prices', 'SELECT * FROM catalog_prices')):
        for row in c.execute(sql):
            r = dict(row)
            if not r['id'] or type(r['revision']) is not int or r['revision'] < 1 or r['active'] not in (0, 1):
                raise ShippingError('제품·단가 저장값이 올바르지 않습니다.')
            check_values(kind, {f:r[f] for f in (PRODUCT_FIELDS if kind=='products' else PRICE_FIELDS)}, r['state'])
            if kind == 'prices':
                try:
                    basis = json.loads(r['basis_json'])
                    assert set(basis) == {'customer', 'product'}
                    assert basis['customer']['id'] == r['customer_id'] and basis['product']['id'] == r['product_id']
                    assert r['amount_decimal'] == number(r['amount'])
                except (ValueError, TypeError, KeyError, AssertionError) as exc:
                    raise ShippingError('단가 선택 당시 근거를 확인하지 못했습니다.') from exc


class CatalogStore:
    def __init__(self, owner):
        self.owner = owner

    @property
    def connection(self):
        if self.owner.connection is None:
            raise ShippingError('자료가 닫혀 있습니다. 입력은 유지합니다. 다시 열어 주세요.')
        return self.owner.connection

    @database_read
    def get(self, kind, identifier):
        if kind == 'products':
            sql = 'SELECT p.*,'+','.join('l.'+f for f in LOADING_FIELDS)+' FROM catalog_products p JOIN catalog_loading l ON l.product_id=p.id WHERE p.id=?'
        elif kind == 'prices':
            sql = 'SELECT * FROM catalog_prices WHERE id=?'
        else:
            raise ShippingError('제품 또는 단가를 선택해 주세요.')
        r = self.connection.execute(sql, (identifier,)).fetchone()
        if r is None:
            raise ShippingError('선택한 제품·단가를 찾지 못했습니다. 입력은 유지합니다.')
        return dict(r)

    @database_read
    def list(self, kind):
        if kind not in ('products', 'prices'):
            raise ShippingError('제품 또는 단가를 선택해 주세요.')
        sql = ('SELECT p.*,'+','.join('l.'+f for f in LOADING_FIELDS)+' FROM catalog_products p JOIN catalog_loading l ON l.product_id=p.id ORDER BY p.created_at,p.id'
               if kind=='products' else 'SELECT * FROM catalog_prices ORDER BY created_at,id')
        return [dict(r) for r in self.connection.execute(sql)]

    @database_read
    def history(self, kind, identifier):
        self.get(kind, identifier)
        rows=[dict(r) for r in self.connection.execute('SELECT * FROM catalog_events WHERE kind=? AND entity_id=? ORDER BY id', (kind, identifier))]
        try:
            for r in rows:
                before=json.loads(r['before_json']);after=json.loads(r['after_json'])
                if before is not None and not isinstance(before,dict) or not isinstance(after,dict):raise ValueError()
                for value in (before,after):
                    if value is not None:
                        check_values(kind,{f:value[f] for f in (PRODUCT_FIELDS if kind=='products' else PRICE_FIELDS)},value['state'])
                        if value['id']!=identifier:raise ValueError()
        except (ValueError,TypeError,KeyError) as exc:
            raise ShippingError('변경 이력을 읽지 못했습니다. 기존 자료는 유지합니다. 정상 백업을 확인해 주세요.') from exc
        return rows

    def set_active(self, kind, identifier, revision, active):
        """Usage-only edit preserves source acknowledgement, even for orphan prices."""
        self.connection
        if kind not in ('products','prices') or type(active) is not bool or type(revision) is not int:
            raise ShippingError('사용 상태를 다시 확인해 주세요.')
        with self.owner._transaction():
            before=self.get(kind,identifier)
            if before['revision'] != revision:
                raise ShippingError('다른 창에서 변경되었습니다. 최신 내용을 확인해 주세요.')
            if active and kind=='prices' and self.issues(before):
                raise ShippingError('거래처·제품 연결을 수정창에서 다시 확인한 뒤 사용해 주세요.')
            now=timestamp();after=before|dict(revision=revision+1,active=int(active),updated_at=now)
            self.connection.execute('UPDATE catalog_'+kind+' SET revision=?,active=?,updated_at=? WHERE id=?',(revision+1,int(active),now,identifier))
            if kind=='products':
                self.connection.execute('UPDATE catalog_loading SET revision=? WHERE product_id=?',(revision+1,identifier))
            self.connection.execute('INSERT INTO catalog_events(kind,entity_id,at,before_json,after_json) VALUES(?,?,?,?,?)',(kind,identifier,now,encode(before),encode(after)))
        return self.get(kind,identifier)

    @database_read
    def issues(self, price):
        basis = json.loads(price['basis_json']); result = []
        for kind, key, title in (('customers','customer','거래처'), ('products','product','제품')):
            try:
                current = self.owner.references.get(kind, price['customer_id']) if kind=='customers' else self.get(kind, price['product_id'])
            except ShippingError:
                result.append(title+' 연결 확인 필요'); continue
            if current['state'] != 'ready' or not current['active']:
                result.append(title+' 정식·사용 상태 확인 필요')
            def comparable(field,value):
                if field=='business_number':
                    from .reference_data import business_key
                    return business_key(value)
                if field=='box_units':return Decimal(number(value,integer=True,positive=True)) if value.strip() else None
                return value
            fields=CUSTOMER_BASIS if key=='customer' else PRODUCT_BASIS
            if any(comparable(f,current.get(f,'')) != comparable(f,basis[key].get(f,'')) for f in fields if f!='revision'):
                result.append(title+' 정보 변경 · 재확인 필요')
        return result

    def save(self, kind, values, *, identifier=None, revision=0, state='draft', active=True, expected=None):
        self.connection
        if kind not in ('products','prices') or type(active) is not bool or type(revision) is not int:
            raise ShippingError('저장 항목을 확인해 주세요.')
        check_values(kind, values, state)
        with self.owner._transaction():
            before = self.get(kind, identifier) if identifier else None
            if revision != (before['revision'] if before else 0):
                raise ShippingError('다른 창에서 변경되었습니다. 입력은 유지합니다. 최신 내용을 확인해 주세요.')
            now = timestamp(); key = identifier or uuid4().hex
            record = dict(id=key, revision=revision+1, state=state, active=int(active),
                          created_at=before['created_at'] if before else now, updated_at=now, **values)
            if kind == 'prices':
                customer = self.owner.references.get('customers', values['customer_id'])
                product = self.get('products', values['product_id'])
                # Revalidate exact selections in the write transaction, not just in UI.
                if any(r['state'] != 'ready' or not r['active'] for r in (customer, product)):
                    raise ShippingError('정식 저장·사용 중인 거래처와 제품을 직접 선택해 주세요.')
                if expected != (customer['revision'], product['revision']):
                    raise ShippingError('선택한 거래처·제품이 변경되었습니다. 최신 내용을 다시 선택해 주세요.')
                duplicate = self.connection.execute('SELECT id FROM catalog_prices WHERE customer_id=? AND product_id=? AND id!=?', (customer['id'], product['id'], key)).fetchone()
                if duplicate:
                    raise ShippingError('이 거래처·제품의 현재 단가가 있습니다. 해당 단가를 직접 선택해 수정해 주세요. 자동 병합하지 않았습니다.')
                self.connection.execute('INSERT INTO catalog_customer_identities VALUES(?,?) ON CONFLICT(id) DO NOTHING', (customer['id'],now))
                basis=dict(customer={f:customer[f] for f in CUSTOMER_BASIS}, product={f:product[f] for f in PRODUCT_BASIS})
                record.update(amount_decimal=number(values['amount']), basis_json=encode(basis))
                self._put('catalog_prices', record, before is not None)
            else:
                self._put('catalog_products', {k:v for k,v in record.items() if k not in LOADING_FIELDS}, before is not None)
                confirmed_at=now if values['loading'].strip() else ''
                if before and all(before[f]==values[f] for f in LOADING_FIELDS):
                    confirmed_at=self.connection.execute('SELECT confirmed_at FROM catalog_loading WHERE product_id=?',(key,)).fetchone()[0]
                loading = dict(product_id=key, revision=revision+1, confirmed_at=confirmed_at, **{f:values[f] for f in LOADING_FIELDS})
                if before:
                    self.connection.execute('DELETE FROM catalog_loading WHERE product_id=?', (key,))
                self._put('catalog_loading', loading, False)
            self.connection.execute('INSERT INTO catalog_events(kind,entity_id,at,before_json,after_json) VALUES(?,?,?,?,?)', (kind,key,now,encode(before),encode(record)))
        return self.get(kind, key)

    def _put(self, table, row, update):
        if update:
            self.connection.execute('UPDATE '+table+' SET '+','.join(k+'=?' for k in row if k!='id')+' WHERE id=?', tuple(v for k,v in row.items() if k!='id')+(row['id'],))
        else:
            self.connection.execute('INSERT INTO '+table+'('+','.join(row)+') VALUES('+','.join('?' for _ in row)+')', tuple(row.values()))
