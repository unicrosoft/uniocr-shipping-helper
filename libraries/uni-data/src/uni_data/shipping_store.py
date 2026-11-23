"""Phase 1 shipping records. Local SQLite, explicit saves, no OCR or network IO."""
from contextlib import closing
from copy import deepcopy
from functools import wraps
from dataclasses import asdict, dataclass, field, fields
from datetime import date, datetime
import json
import os
from pathlib import Path
import sqlite3
from uuid import uuid4
from .visit_shipping import VISIT_COLUMNS,SHIPMENT_TYPES


STATUSES = {'active': '진행 중', 'completed': '완료', 'cancelled': '취소'}
TASK_STATES = {'pending': '미완료', 'done': '완료', 'na': '해당 없음'}
LEGACY_DEFAULT_TASKS = ('출고요청서 공유', '물품 및 수량 확인', '배차 필요 여부 확인', '배차 접수',
                        '차량 및 기사 확인', '상차시간 조율', '특이사항 전달 및 확인', '영수증 처리', '전표 마감')
DEFAULT_TASKS = ('출고요청서 공유', '물품 및 수량 확인', '배차 접수', '영수증 처리', '전표 마감')
APPLICATION_ID = 0x554F4333
SCHEMA_VERSION = 13


class ShippingError(Exception):
    """Safe, user-facing persistence or validation error."""


def timestamp():
    return datetime.now().astimezone().isoformat(timespec='microseconds')


def default_database_path():
    # Deliberately outside the OneDrive development/source and frozen EXE folders.
    location = os.environ.get('LOCALAPPDATA')
    if not location:
        raise ShippingError('Windows 로컬 사용자 폴더를 찾지 못했습니다. 출고 데이터를 열지 않았습니다.')
    return Path(location) / 'UniOCR' / 'shipping' / 'shipments.sqlite3'


@dataclass
class Item:
    name: str = ''
    quantity: str = ''  # Preserve entered expressions and units; never infer amounts.
    unit: str = ''
    specification: str = ''
    note: str = ''


@dataclass
class Task:
    title: str
    id: str = field(default_factory=lambda: uuid4().hex)
    state: str = 'pending'
    completed_at: str = ''
    excluded: bool = False


@dataclass
class Shipment:
    id: str = field(default_factory=lambda: uuid4().hex)
    version: int = 0
    created_at: str = ''
    updated_at: str = ''
    request_date: str = ''
    recipient: str = ''
    customer: str = ''
    loading_place: str = ''
    unloading_place: str = ''
    loading_date: str = ''
    loading_time: str = ''
    unloading_date: str = ''
    unloading_time: str = ''
    arrival_request: str = ''
    transport: str = 'unknown'
    driver: str = ''
    vehicle: str = ''
    dispatch_note: str = ''
    special: str = ''
    urgent: bool = False
    status: str = 'active'
    cancel_reason: str = ''
    cancelled_at: str = ''
    memo: str = ''
    memo_created_at: str = ''
    memo_updated_at: str = ''
    shipment_type: str = 'general'
    visit_date: str = ''
    visit_start: str = ''
    visit_end: str = ''
    visit_place: str = ''
    visit_dispatch_snapshot: str = ''
    shipping_company: str = ''
    dispatch_method: str = 'unknown'
    items: list[Item] = field(default_factory=list)
    tasks: list[Task] = field(default_factory=lambda: [Task(title) for title in DEFAULT_TASKS])
    reference: dict | None = None
    calculation: dict | None = None


SCALARS = tuple(f.name for f in fields(Shipment) if f.name not in ('items', 'tasks', 'reference', 'calculation'))
EDITABLE = tuple(n for n in SCALARS if n not in ('id', 'version', 'created_at', 'updated_at',
                   'cancelled_at', 'memo_created_at', 'memo_updated_at','visit_dispatch_snapshot'))


def validate(record, *, allow_unknown_customer=False,require_company=False, companies=None):
    from .jl_dispatch import COMPANIES,METHODS
    if record.shipping_company not in (COMPANIES if companies is None else companies) or record.dispatch_method not in METHODS:
        raise ShippingError('출고 회사와 배차 수단을 다시 선택해 주세요.')
    if require_company and not record.shipping_company:
        raise ShippingError('새 출고의 출고 회사를 선택해 주세요. OCR로 회사를 추측하지 않습니다.')
    if not record.customer.strip() and not allow_unknown_customer:
        raise ShippingError('거래처명을 입력해 주세요. 다른 항목은 미정으로 두어도 됩니다.')
    if record.status not in STATUSES or record.transport not in ('unknown', 'own', 'hired'):
        raise ShippingError('출고 상태와 자차·용차 구분을 다시 선택해 주세요.')
    if record.status == 'cancelled' and not record.cancel_reason.strip():
        raise ShippingError('취소 사유를 입력해 주세요. 이전 진행 내역은 보존됩니다.')
    if record.shipment_type not in SHIPMENT_TYPES:
        raise ShippingError('일반 출고 또는 방문출고를 선택해 주세요.')
    from .visit_shipping import snapshot
    snapshot(record.visit_dispatch_snapshot)
    for name in ('request_date', 'loading_date', 'unloading_date','visit_date'):
        value = getattr(record, name)
        if value:
            try:
                if date.fromisoformat(value).isoformat() != value:
                    raise ValueError()
            except (ValueError, TypeError):
                raise ShippingError('날짜를 다시 선택해 주세요.') from None
    for prefix in ('loading', 'unloading'):
        value = getattr(record, prefix + '_time')
        if value:
            try:
                parsed = datetime.strptime(value, '%H:%M')
                if parsed.strftime('%H:%M') != value or not getattr(record, prefix + '_date'):
                    raise ValueError()
            except (ValueError, TypeError):
                raise ShippingError('상차·하차 시간은 날짜와 함께 지정해 주세요.') from None
    for name in ('visit_start','visit_end'):
        value=getattr(record,name)
        if value:
            try:
                if datetime.strptime(value,'%H:%M').strftime('%H:%M')!=value:raise ValueError()
            except (ValueError,TypeError):raise ShippingError('방문 시각을 다시 확인해 주세요.') from None
    if record.visit_start and record.visit_end and record.visit_start>record.visit_end:
        raise ShippingError('방문 종료시간이 시작시간보다 빠릅니다. 날짜와 시간 범위를 확인해 주세요.')
    if len({task.id for task in record.tasks}) != len(record.tasks):
        raise ShippingError('체크리스트 항목이 중복되었습니다. 창을 다시 열어 주세요.')
    for task in record.tasks:
        if not task.title.strip() or task.state not in TASK_STATES:
            raise ShippingError('체크리스트 이름과 상태를 확인해 주세요.')
    for item in record.items:
        if any(not isinstance(getattr(item,name),str) for name in ('name','quantity','unit','specification','note')):
            raise ShippingError('품목·규격·수량·단위·비고를 글자로 입력해 주세요.')
        if not item.name.strip():
            raise ShippingError('품목명을 입력하거나 비어 있는 품목 행을 제거해 주세요.')


# Keep the legacy hook available for application callers and failure-injection tests.
from .sqlite import connect as _connect, transaction as _transaction_scope, backup as _backup


def _check_database(connection):
    version=connection.execute('PRAGMA user_version').fetchone()[0]
    if (connection.execute('PRAGMA application_id').fetchone()[0] != APPLICATION_ID or
            version not in range(1,SCHEMA_VERSION+1)):
        raise ShippingError('이 출고 데이터의 형식을 지원하지 않습니다. 파일은 변경하지 않았습니다.')
    if connection.execute('PRAGMA quick_check').fetchone()[0] != 'ok':
        raise ShippingError('출고 데이터가 손상되었습니다. 파일을 보존하고 정상 백업을 선택해 주세요.')
    if connection.execute('PRAGMA foreign_key_check').fetchone():
        raise ShippingError('출고 데이터 연결을 확인하지 못했습니다. 파일은 변경하지 않았습니다.')
    # Reject incomplete/foreign schemas before exposing any editing operations.
    from .jl_dispatch import PROFILE_COLUMNS
    required = {'shipments': (set(SCALARS)-(set(PROFILE_COLUMNS) if version<4 else set())-(set(VISIT_COLUMNS) if version<3 else set())) | {'search_text'},
                'items': {'shipment_id', 'position', 'name', 'quantity', 'unit'} | ({'specification','note'} if version>=2 else set()),
                'tasks': {'id', 'shipment_id', 'position', 'title', 'state', 'completed_at', 'excluded'},
                'history': {'id', 'shipment_id', 'at', 'action', 'before_json', 'after_json'}}
    for table, columns in required.items():
        if {r['name'] for r in connection.execute('PRAGMA table_info(' + table + ')')} != columns:
            raise ShippingError('출고 데이터 구조를 확인하지 못했습니다. 파일은 변경하지 않았습니다.')
    from .request_storage import validate_extension
    validate_extension(connection)
    from .request_dictionary import validate_extension as validate_dictionary
    validate_dictionary(connection)
    from .dispatch_plan import validate_extension as validate_dispatch
    validate_dispatch(connection)
    from .request_intake import validate_extension as validate_intake
    validate_intake(connection)
    from .shipping_trash import validate_extension as validate_trash
    validate_trash(connection)
    from .jl_storage import validate_extension as validate_jl
    validate_jl(connection,required=version>=4)
    from .proof_storage import validate_extension as validate_proofs
    validate_proofs(connection,required=version>=5)
    from .delivery_storage import validate_extension as validate_delivery
    validate_delivery(connection,required=version>=6)
    from .proof_review import validate_extension as validate_review
    validate_review(connection,required=version>=7)
    from .reference_data import validate_schema
    validate_schema(connection, required=version>=8)
    from .catalog_data import validate_schema as validate_catalog
    validate_catalog(connection, required=version>=9)
    from .shipment_calculation import validate_schema as validate_calculation
    validate_calculation(connection, required=version>=10)
    from .pallets.schema import validate_schema as validate_pallets
    validate_pallets(connection,required=version>=11)
    from .sales.schema import validate_schema as validate_sales
    validate_sales(connection,required=version>=12)
    from .kpp_movement.schema import validate_schema as validate_movements
    validate_movements(connection,required=version>=13)


def _upgrade_item_columns(connection):
    """Caller owns an atomic transaction and a verified pre-upgrade backup."""
    if connection.execute('PRAGMA user_version').fetchone()[0]!=1:return
    connection.execute("ALTER TABLE items ADD COLUMN specification TEXT NOT NULL DEFAULT ''")
    connection.execute("ALTER TABLE items ADD COLUMN note TEXT NOT NULL DEFAULT ''")
    connection.execute('PRAGMA user_version=2')
    _check_database(connection)


def _upgrade_visit_columns(connection):
    if connection.execute('PRAGMA user_version').fetchone()[0]!=2:return
    for name in VISIT_COLUMNS:
        default='general' if name=='shipment_type' else ''
        connection.execute("ALTER TABLE shipments ADD COLUMN "+name+" TEXT NOT NULL DEFAULT '"+default+"'")
    connection.execute('CREATE INDEX visit_day ON shipments(visit_date)')
    connection.execute('PRAGMA user_version=3')
    _check_database(connection)


def _upgrade_dispatch_columns(connection):
    if connection.execute('PRAGMA user_version').fetchone()[0]!=3:return
    connection.execute("ALTER TABLE shipments ADD COLUMN shipping_company TEXT NOT NULL DEFAULT ''")
    connection.execute("ALTER TABLE shipments ADD COLUMN dispatch_method TEXT NOT NULL DEFAULT 'unknown'")
    from .jl_storage import create_extension
    create_extension(connection)
    connection.execute('PRAGMA user_version=4')
    _check_database(connection)


def _upgrade_proof_tables(connection):
    if connection.execute('PRAGMA user_version').fetchone()[0]!=4:return
    from .proof_storage import create_extension
    create_extension(connection)
    connection.execute('PRAGMA user_version=5')
    _check_database(connection)


def database_read(method):
    @wraps(method)
    def read(self, *args, **kwargs):
        try:
            if self.connection is None:
                raise ShippingError('출고 데이터가 닫혀 있습니다. 프로그램을 다시 열어 주세요.')
            return method(self, *args, **kwargs)
        except sqlite3.Error as exc:
            raise ShippingError('출고 데이터를 읽지 못했습니다. 기존 파일은 변경하지 않았습니다. 저장 위치와 접근 권한을 확인해 주세요.') from exc
    return read


def _upgrade_delivery_tables(connection):
    if connection.execute('PRAGMA user_version').fetchone()[0]!=5:return
    from .delivery_storage import create_extension
    create_extension(connection)
    connection.execute('PRAGMA user_version=6')
    _check_database(connection)


def _upgrade_review_tables(connection):
    if connection.execute('PRAGMA user_version').fetchone()[0]!=6:return
    from .proof_review import create_extension
    create_extension(connection)
    connection.execute('PRAGMA user_version=7')
    _check_database(connection)


class ShippingStore:
    def __init__(self, path=None, *, upgrade=False):
        self.path = Path(path) if path is not None else default_database_path()
        self.connection = None
        self.migration_backup=None
        try:
            new = not self.path.exists()
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.connection = _connect(self.path)
            if new:
                self._create_schema()
            _check_database(self.connection)
            if self.connection.execute('PRAGMA user_version').fetchone()[0]<SCHEMA_VERSION:
                if not upgrade:
                    from .api import MigrationRequired
                    raise MigrationRequired(self.connection.execute('PRAGMA user_version').fetchone()[0])
                prefix='before-movement-v13-' if self.connection.execute('PRAGMA user_version').fetchone()[0]==12 else 'before-sales-v12-' if self.connection.execute('PRAGMA user_version').fetchone()[0]==11 else 'before-pallets-v11-' if self.connection.execute('PRAGMA user_version').fetchone()[0]==10 else 'before-calculation-v10-' if self.connection.execute('PRAGMA user_version').fetchone()[0]==9 else 'before-catalog-v9-' if self.connection.execute('PRAGMA user_version').fetchone()[0]==8 else 'before-reference-v8-' if self.connection.execute('PRAGMA user_version').fetchone()[0]==7 else 'before-review-v7-' if self.connection.execute('PRAGMA user_version').fetchone()[0]==6 else 'before-delivery-v6-' if self.connection.execute('PRAGMA user_version').fetchone()[0]==5 else 'before-proofs-v5-'
                recovery=self.path.with_name(prefix+datetime.now().strftime('%Y%m%d-%H%M%S')+'-'+uuid4().hex[:8]+'.sqlite3')
                self.backup(recovery)
                with self._transaction():
                    _check_database(self.connection)
                    _upgrade_item_columns(self.connection)
                    _upgrade_visit_columns(self.connection)
                    _upgrade_dispatch_columns(self.connection)
                    _upgrade_proof_tables(self.connection)
                    _upgrade_delivery_tables(self.connection)
                    _upgrade_review_tables(self.connection)
                    if self.connection.execute('PRAGMA user_version').fetchone()[0] == 7:
                        from .reference_data import create_schema
                        create_schema(self.connection)
                        self.connection.execute('PRAGMA user_version=8')
                    if self.connection.execute('PRAGMA user_version').fetchone()[0] == 8:
                        from .catalog_data import create_schema as create_catalog
                        create_catalog(self.connection)
                        self.connection.execute('PRAGMA user_version=9')
                    if self.connection.execute('PRAGMA user_version').fetchone()[0] == 9:
                        from .shipment_calculation import create_schema as create_calculation
                        create_calculation(self.connection)
                        self.connection.execute('PRAGMA user_version=10')
                    from .pallets import upgrade
                    upgrade(self.connection)
                    from .sales.schema import upgrade as upgrade_sales
                    upgrade_sales(self.connection)
                    from .kpp_movement.schema import upgrade as upgrade_movements
                    upgrade_movements(self.connection)
                    _check_database(self.connection)
                self.migration_backup=recovery
        except (OSError, sqlite3.Error, ShippingError) as exc:
            self.close()
            if isinstance(exc, ShippingError):
                raise
            raise ShippingError('출고 데이터를 열지 못했습니다. 저장 위치의 권한과 여유 공간을 확인해 주세요. 기존 파일은 초기화하지 않았습니다.') from exc

    def _create_schema(self):
        columns = ','.join(name + (' INTEGER NOT NULL' if name in ('version', 'urgent') else ' TEXT NOT NULL')
                           + (' PRIMARY KEY' if name == 'id' else '') for name in SCALARS)
        with self.connection:
            self.connection.executescript(f'''
                CREATE TABLE shipments ({columns}, search_text TEXT NOT NULL);
                CREATE TABLE items (shipment_id TEXT NOT NULL REFERENCES shipments(id), position INTEGER NOT NULL,
                    name TEXT NOT NULL, quantity TEXT NOT NULL, unit TEXT NOT NULL,
                    specification TEXT NOT NULL, note TEXT NOT NULL, PRIMARY KEY(shipment_id,position));
                CREATE TABLE tasks (id TEXT PRIMARY KEY, shipment_id TEXT NOT NULL REFERENCES shipments(id),
                    position INTEGER NOT NULL, title TEXT NOT NULL, state TEXT NOT NULL CHECK(state IN ('pending','done','na')),
                    completed_at TEXT NOT NULL, excluded INTEGER NOT NULL CHECK(excluded IN (0,1)));
                CREATE INDEX task_shipment ON tasks(shipment_id);
                CREATE TABLE history (id INTEGER PRIMARY KEY, shipment_id TEXT NOT NULL REFERENCES shipments(id),
                    at TEXT NOT NULL, action TEXT NOT NULL, before_json TEXT NOT NULL, after_json TEXT NOT NULL);
                CREATE INDEX history_shipment ON history(shipment_id,id);
                CREATE INDEX request_day ON shipments(request_date);
                CREATE INDEX loading_day ON shipments(loading_date);
                CREATE INDEX unloading_day ON shipments(unloading_date);
                CREATE INDEX visit_day ON shipments(visit_date);
                PRAGMA application_id={APPLICATION_ID};
                PRAGMA user_version={SCHEMA_VERSION};
            ''')
            from .jl_storage import create_extension
            create_extension(self.connection)
            from .proof_storage import create_extension as create_proofs
            create_proofs(self.connection)
            from .delivery_storage import create_extension as create_delivery
            create_delivery(self.connection)
            from .proof_review import create_extension as create_review
            create_review(self.connection)
            from .reference_data import create_schema
            create_schema(self.connection)
            from .catalog_data import create_schema as create_catalog
            create_catalog(self.connection)
            from .shipment_calculation import create_schema as create_calculation
            create_calculation(self.connection)
            from .pallets.schema import create_schema as create_pallets
            create_pallets(self.connection)
            from .sales.schema import create_schema as create_sales
            create_sales(self.connection)
            from .kpp_movement.schema import create_schema as create_movements
            create_movements(self.connection)

    @property
    def movements(self):
        from .kpp_movement import MovementStore
        return MovementStore(self)

    @property
    def sales(self):
        from .sales import SalesStore
        return SalesStore(self)

    @property
    def pallets(self):
        from .pallets import PalletStore
        return PalletStore(self)

    @property
    def catalog(self):
        from .catalog_data import CatalogStore
        return CatalogStore(self)

    @property
    def references(self):
        from .reference_data import ReferenceStore
        return ReferenceStore(self)

    def company_choices(self, record=None, *, selectable=False):
        from .reference_data import company_choices
        return company_choices(self, record, selectable=selectable)

    def _transaction(self):
        return _transaction_scope(self.connection, error_type=ShippingError)

    def close(self):
        if self.connection is not None:
            self.connection.close()
            self.connection = None

    @database_read
    def get(self, identifier):
        row = self.connection.execute('SELECT * FROM shipments WHERE id=?', (identifier,)).fetchone()
        if row is None:
            raise ShippingError('출고 건을 찾지 못했습니다. 목록을 새로 열어 주세요.')
        values = {name: row[name] for name in SCALARS}
        from .jl_dispatch import COMPANIES,METHODS
        from .reference_data import company_choices
        if values['shipping_company'] not in company_choices(self) or values['dispatch_method'] not in METHODS:
            raise ShippingError('저장된 출고 회사·배차 수단을 확인하지 못했습니다. 기존 데이터는 유지했습니다.')
        values['urgent'] = bool(values['urgent'])
        record = Shipment(**values)
        record.items = [Item(r['name'], r['quantity'], r['unit'],r['specification'],r['note']) for r in self.connection.execute(
            'SELECT * FROM items WHERE shipment_id=? ORDER BY position', (identifier,))]
        record.tasks = [Task(r['title'], r['id'], r['state'], r['completed_at'], bool(r['excluded']))
                        for r in self.connection.execute('SELECT * FROM tasks WHERE shipment_id=? ORDER BY position', (identifier,))]
        from .reference_data import read_snapshot
        record.reference = read_snapshot(self, identifier)
        from .shipment_calculation import read as read_calculation
        record.calculation = read_calculation(self, identifier)
        return record

    def save(self, record, action='출고 수정', *, _request_evidence=None, _auto_intake=False, _review_assignments=None):
        # Work on an owned copy. Failed validation/transactions never mutate the editor's version.
        record = Shipment(**{name: getattr(record, name) for name in SCALARS}, reference=deepcopy(record.reference),
                          calculation=deepcopy(record.calculation),
                          items=[Item(**asdict(item)) for item in record.items],
                          tasks=[Task(**asdict(task)) for task in record.tasks])
        unknown_allowed=(_request_evidence is not None or
                         (not record.customer.strip() and record.version>0 and self.has_request(record.id)))
        validate(record,allow_unknown_customer=bool(unknown_allowed),require_company=record.version==0,companies=self.company_choices())
        with self._transaction():
            from .shipping_trash import assert_visible
            assert_visible(self.connection,record.id)
            exists = self.connection.execute('SELECT version FROM shipments WHERE id=?', (record.id,)).fetchone()
            before = self.get(record.id) if exists else None
            if _request_evidence is not None and (before is not None or record.version!=0):
                raise ShippingError('요청서는 새 출고로만 등록합니다. 기존 출고는 변경하지 않았습니다.')
            if (before is not None and before.version != record.version) or (before is None and record.version != 0):
                raise ShippingError('다른 작업에서 이 출고 건이 변경되었습니다. 창을 다시 열어 최신 내용을 확인해 주세요. 입력 내용은 아직 저장하지 않았습니다.')
            from .reference_data import prepare as prepare_reference
            prepare_reference(self, record, before)
            from .shipment_calculation import prepare as prepare_calculation
            prepare_calculation(self, record, before)
            from .visit_shipping import prepare
            restored=prepare(record,before)
            from .proof_review import invalidate
            from .proof_storage import guard_completion,bind_tasks
            guard_completion(self,record,before)
            if before is not None and asdict(before) == asdict(record) and _review_assignments is None:
                return before
            now = timestamp()
            record.created_at = before.created_at if before else now
            record.updated_at = now
            record.version += 1
            if record.status == 'cancelled' and (before is None or before.status != 'cancelled'):
                record.cancelled_at = now
            else:
                record.cancelled_at = before.cancelled_at if before else ''
            record.memo_created_at = (before.memo_created_at if before else '') or (now if record.memo else '')
            record.memo_updated_at = now if record.memo != (before.memo if before else '') else (before.memo_updated_at if before else '')
            old_tasks = {task.id: task for task in before.tasks} if before else {}
            for task in record.tasks:
                old = old_tasks.get(task.id)
                task.completed_at = (restored[task.id] if task.id in restored else (old.completed_at if old and old.state == 'done' else now)
                                     if task.state == 'done' else '')
            texts = [str(getattr(record, name)) for name in EDITABLE]
            from .jl_dispatch import COMPANIES,METHODS
            from .reference_data import company_label
            texts.extend((company_label(record),METHODS[record.dispatch_method]))
            texts += [STATUSES[record.status],SHIPMENT_TYPES[record.shipment_type], {'unknown':'미정','own':'자차','hired':'용차'}[record.transport]]
            texts += [value for item in record.items for value in (item.name, item.quantity, item.unit,item.specification,item.note)]
            texts += [task.title for task in record.tasks]
            values = [getattr(record, name) for name in SCALARS] + ['\n'.join(texts).casefold()]
            if before:
                self.connection.execute('UPDATE shipments SET ' + ','.join(n + '=?' for n in SCALARS[1:])
                                        + ',search_text=? WHERE id=?', values[1:] + [record.id])
            else:
                self.connection.execute('INSERT INTO shipments ('+','.join(SCALARS)+',search_text) VALUES (' + ','.join('?' for _ in values) + ')', values)
            self.connection.execute('DELETE FROM items WHERE shipment_id=?', (record.id,))
            self.connection.executemany('INSERT INTO items VALUES (?,?,?,?,?,?,?)',
                [(record.id, i, item.name, item.quantity, item.unit,item.specification,item.note) for i, item in enumerate(record.items)])
            self.connection.execute('DELETE FROM tasks WHERE shipment_id=?', (record.id,))
            self.connection.executemany('INSERT INTO tasks VALUES (?,?,?,?,?,?,?)',
                [(task.id, record.id, i, task.title, task.state, task.completed_at, task.excluded)
                 for i, task in enumerate(record.tasks)])
            from .reference_data import write_snapshot
            write_snapshot(self, record, before)
            from .shipment_calculation import write as write_calculation
            write_calculation(self, record)
            bind_tasks(self,record)
            self.connection.execute('INSERT INTO history(shipment_id,at,action,before_json,after_json) VALUES (?,?,?,?,?)',
                (record.id, now, action if before else '출고 등록',
                 json.dumps(asdict(before), ensure_ascii=False) if before else '',
                 json.dumps(asdict(record), ensure_ascii=False)))
            if _request_evidence is not None:
                from .request_storage import append_evidence
                append_evidence(self.connection,record,_request_evidence)
            if _auto_intake:
                from .request_intake import append
                append(self.connection,record)
            if _review_assignments is not None:
                from .request_intake import mark_reviewed
                mark_reviewed(self.connection,record,_review_assignments)
            invalidate(self,record)
        return record

    def register_request(self, record, evidence, *, automatic=False):
        from .request_storage import validate_packet, validate_extension
        validate(record,allow_unknown_customer=True,require_company=True,companies=self.company_choices())
        validate_packet(evidence.packet)
        if record.version!=0:raise ShippingError('검수한 요청서는 새 출고로 등록해 주세요.')
        from .request_intake import validate_extension as validate_intake
        if not validate_extension(self.connection) or (automatic and not validate_intake(self.connection)):
            recovery=self.path.with_name('before-request-archive-'+datetime.now().strftime('%Y%m%d-%H%M%S')+'-'+uuid4().hex[:8]+'.sqlite3')
            self.backup(recovery)
        return self.save(record,_request_evidence=evidence,_auto_intake=automatic)

    @database_read
    def register_requests(self, registrations, *, automatic=True):
        """A row batch is all-or-nothing, including original evidence and intake metadata."""
        from .request_storage import validate_packet,validate_extension
        from .request_intake import validate_extension as validate_intake
        pairs=tuple(registrations)
        if not pairs:raise ShippingError('등록할 출고 행이 없습니다.')
        identifiers=set();source_ids=set()
        for record,evidence in pairs:
            validate(record,allow_unknown_customer=True,require_company=True,companies=self.company_choices());validate_packet(evidence.packet)
            if record.version!=0 or record.id in identifiers:raise ShippingError('새 출고 행의 등록 정보를 확인해 주세요. 기존 출고는 변경하지 않았습니다.')
            identifiers.add(record.id)
            for source in evidence.packet.sources:
                if source.id in source_ids:raise ShippingError('행별 원본 연결을 확인하지 못했습니다. 출고는 저장하지 않았습니다.')
                source_ids.add(source.id)
        if not validate_extension(self.connection) or (automatic and not validate_intake(self.connection)):
            recovery=self.path.with_name('before-request-archive-'+datetime.now().strftime('%Y%m%d-%H%M%S')+'-'+uuid4().hex[:8]+'.sqlite3')
            self.backup(recovery)
        with self._transaction():
            return tuple(self.save(record,_request_evidence=evidence,_auto_intake=automatic) for record,evidence in pairs)

    @database_read
    def intake(self,identifier):
        from .request_intake import read
        return read(self.connection,identifier)

    @database_read
    def pending_intake_count(self):
        from .request_intake import validate_extension
        if not validate_extension(self.connection):return 0
        from .shipping_trash import visible_clause
        return self.connection.execute("SELECT count(*) FROM request_intakes intake JOIN shipments s ON s.id=intake.shipment_id WHERE intake.state='unreviewed' AND "+visible_clause(self.connection)).fetchone()[0]

    def review_request(self,record,assignments=()):
        if self.intake(record.id) is None or not self.has_request(record.id):
            raise ShippingError('검토할 자동 접수 요청서를 찾지 못했습니다.')
        return self.save(record,'요청서 검토 완료',_review_assignments=tuple(assignments))

    @database_read
    def request_evidence(self, identifier):
        from .request_storage import load_evidence
        return load_evidence(self.connection,identifier)

    @database_read
    def has_request(self, identifier):
        from .request_storage import has_evidence
        return has_evidence(self.connection,identifier)

    @database_read
    def dictionary_entries(self):
        from .request_dictionary import entries
        return entries(self.connection)

    @database_read
    def dispatch_plan(self,identifier):
        from .dispatch_plan import load
        return load(self.connection,identifier)

    @database_read
    def save_dispatch_plan(self,identifier,day,clock,*,revision=0,shipment_version):
        from .dispatch_plan import save
        return save(self,identifier,day,clock,revision=revision,shipment_version=shipment_version)

    @database_read
    def dispatch_history(self,identifier):
        from .dispatch_plan import history
        return history(self.connection,identifier)

    @database_read
    def trash_entries(self):
        from .shipping_trash import entries
        return entries(self.connection)

    @database_read
    def set_trashed(self,identifier,version,trashed):
        if type(trashed) is not bool:raise ShippingError('휴지통 작업을 확인해 주세요.')
        from .shipping_trash import set_state
        return set_state(self,identifier,version,trashed)

    @database_read
    def approve_dictionary(self,kind,expression,target,*,identifier=None,revision=0):
        from .request_dictionary import approve
        return approve(self,kind,expression,target,identifier=identifier,revision=revision)

    @database_read
    def delete_dictionary(self,identifier,revision):
        from .request_dictionary import remove
        remove(self,identifier,revision)

    @database_read
    def list(self, *, on_date=None, query='', status=None, undated=False,dispatch_policy=None,identifiers=None):
        clauses, values = [], []
        from .request_intake import projection
        known_tables={row[0] for row in self.connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        from .shipping_trash import visible_clause
        clauses.append(visible_clause(self.connection,known_tables=known_tables))
        if identifiers is not None:
            identifiers=tuple(identifiers)
            if not identifiers:return []
            if len(identifiers)>200:raise ShippingError('조회 범위를 줄여 다시 시도해 주세요.')
            clauses.append('s.id IN ('+','.join('?' for _ in identifiers)+')');values.extend(identifiers)
        intake_join,intake_projection=projection(self.connection,known_tables=known_tables)
        archive_join='';archive_projection='';regional_projection='';plan_join=plan_projection=''
        if 'request_bundles' in known_tables:
            archive_join=' LEFT JOIN request_bundles bundle ON bundle.shipment_id=s.id'
            archive_projection=",COALESCE(json_extract(bundle.classification_json,'$.row_scope.row'),0) AS request_row,COALESCE(json_extract(bundle.classification_json,'$.row_scope.row_count'),0) AS request_row_count"
        if dispatch_policy is not None:
            dates="COALESCE(json_extract(bundle.classification_json,'$.date_provenance'),'{}')" if archive_join else "'{}'"
            assignments="COALESCE(intake.assignments_json,'[]')" if intake_join else "'[]'"
            regional_projection=','+dates+' AS regional_dates_json,'+assignments+' AS regional_assignments_json'
        calendar=None
        if undated:
            clauses.append("s.request_date='' AND s.loading_date='' AND s.unloading_date='' AND (s.shipment_type!='visit' OR s.visit_date='')")
        elif on_date:
            from .dispatch_calendar import query_for_day
            calendar=query_for_day(self.connection,on_date,known_tables=known_tables,policy=dispatch_policy)
            clauses.append(calendar.clause)
            values.extend(calendar.values)
        if dispatch_policy is not None and calendar is None:
            from .dispatch_calendar import plan_projection as get_plan_projection
            plan_join,plan_projection=get_plan_projection(self.connection,known_tables)
        if status:
            if status not in STATUSES:
                raise ShippingError('출고 상태 필터를 다시 선택해 주세요.')
            clauses.append('s.status=?')
            values.append(status)
        if query.strip():
            clauses.append("(s.search_text LIKE ? ESCAPE '\\' OR EXISTS(SELECT 1 FROM jl_confirmations jc WHERE jc.shipment_id=s.id AND lower(COALESCE(json_extract(jc.payload_json,'$.driver'),'')||char(10)||COALESCE(json_extract(jc.payload_json,'$.vehicle'),'')||char(10)||COALESCE(json_extract(jc.payload_json,'$.phone'),'')||char(10)||COALESCE(json_extract(jc.payload_json,'$.note'),'')) LIKE ? ESCAPE '\\'))")
            escaped = query.strip().casefold().replace('\\', '\\\\').replace('%', '\\%').replace('_', '\\_')
            values.append('%' + escaped + '%')
            values.append('%' + escaped + '%')
        where = ' WHERE ' + ' AND '.join(clauses) if clauses else ''
        sql = '''SELECT s.*,s.rowid AS registration_order,
                   (SELECT json_group_array(json_object('state',t.state,'excluded',t.excluded)) FROM tasks t
                    WHERE t.shipment_id=s.id AND trim(t.title)='배차 접수') AS dispatch_states_json,
                   (SELECT group_concat(name,' · ') FROM
                   (SELECT name FROM items WHERE shipment_id=s.id ORDER BY position)) AS item_names,
                   (SELECT count(*) FROM tasks t WHERE t.shipment_id=s.id AND
                   t.state='pending' AND t.excluded=0) AS pending_count,
                   (SELECT json_group_array(title) FROM (SELECT title FROM tasks t WHERE t.shipment_id=s.id
                    AND t.state='pending' AND t.excluded=0 ORDER BY position)) AS pending_titles_json''' + intake_projection + archive_projection + regional_projection + (calendar.projection if calendar else plan_projection) + ''' FROM shipments s''' + intake_join + archive_join + (calendar.join if calendar else plan_join) + where + '''
                 ORDER BY CASE WHEN s.status='active' AND s.urgent=1 THEN 0 WHEN s.status='active' THEN 1
                      WHEN s.status='completed' THEN 2 ELSE 3 END, (pending_count>0) DESC,
                      s.loading_date,s.loading_time,s.created_at,s.id'''
        if 'shipment_references' in known_tables:
            sql=sql.replace('SELECT s.*,s.rowid', "SELECT s.*,(SELECT json_extract(payload_json,'$.company_name') FROM shipment_references WHERE shipment_id=s.id) AS company_name,s.rowid",1)
        rows=[dict(row) for row in self.connection.execute(sql, values)]
        for row in rows:
            row['pending_titles']=json.loads(row.pop('pending_titles_json'))
            row['dispatch_states']=json.loads(row.pop('dispatch_states_json'))
            if dispatch_policy is not None:
                from .regional_calendar import date_holds
                row['dispatch_date_holds']=date_holds(row,json.loads(row.pop('regional_dates_json')),json.loads(row.pop('regional_assignments_json')))
        if calendar:
            from .dispatch_calendar import annotate_day
            return annotate_day(rows,on_date,dispatch_policy)
        if dispatch_policy is not None:
            from .dispatch_calendar import PLAN_COLUMNS,decode_plan
            from .regional_calendar import annotate
            for row in rows:
                plan=decode_plan({n:row['cal_'+n] for n in PLAN_COLUMNS}) if row.get('cal_shipment_id') is not None else None
                for name in PLAN_COLUMNS:row.pop('cal_'+name,None)
                annotate(row,plan,dispatch_policy)
        return rows

    @database_read
    def history(self, identifier):
        return [dict(row) for row in self.connection.execute(
            'SELECT * FROM history WHERE shipment_id=? ORDER BY id DESC', (identifier,))]

    def backup(self, destination):
        target = Path(destination)
        if target.exists():
            raise ShippingError('이미 있는 파일은 덮어쓰지 않습니다. 새 백업 이름을 선택해 주세요.')
        try:
            def checked(c):
                _check_database(c)
                from .pallets.schema import validate_data
                validate_data(c)
                from .sales.schema import validate_data as validate_sales
                validate_sales(c)
                from .kpp_movement.schema import validate_data as validate_movements
                validate_movements(c)
            return _backup(self.connection, target, validate=checked)
        except (OSError, sqlite3.Error) as exc:
            raise ShippingError('백업하지 못했습니다. 기존 데이터는 유지됩니다. 새 파일명·권한·여유 공간을 확인해 주세요.') from exc

    def restore(self, source):
        source = Path(source)
        temporary = self.path.with_name('restore-' + uuid4().hex + '.partial')
        recovery = self.path.with_name('before-restore-' + datetime.now().strftime('%Y%m%d-%H%M%S') + '-' + uuid4().hex[:8] + '.sqlite3')
        try:
            if source.resolve() == self.path.resolve():
                raise ShippingError('현재 사용 중인 데이터입니다. 별도 백업 파일을 선택해 주세요.')
            incoming = _connect(source, readonly=True)
            try:
                _check_database(incoming)
                output = _connect(temporary)
                try:
                    incoming.backup(output)
                    _check_database(output)
                    output.execute('BEGIN IMMEDIATE')
                    try:
                        _upgrade_item_columns(output)
                        _upgrade_visit_columns(output)
                        _upgrade_dispatch_columns(output)
                        _upgrade_proof_tables(output)
                        _upgrade_delivery_tables(output)
                        _upgrade_review_tables(output)
                        output.commit()
                    except Exception:
                        output.rollback()
                        raise
                finally:
                    output.close()
            finally:
                incoming.close()
            from .reference_restore import prepare_legacy_reference_restore
            prepare_legacy_reference_restore(temporary, self.path)
            self.backup(recovery)
            self.close()
            try:
                os.replace(temporary, self.path)
            finally:
                self.connection = _connect(self.path)
        except (OSError, sqlite3.Error) as exc:
            raise ShippingError('백업을 복원하지 못했습니다. 현재 데이터는 보존했습니다. 백업 형식과 접근 권한을 확인해 주세요.') from exc
        finally:
            if temporary.exists():
                temporary.unlink()
        return recovery
