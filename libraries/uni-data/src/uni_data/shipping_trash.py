"""Reversible shipment hiding, without deleting source documents or task history."""
from dataclasses import asdict
from datetime import datetime
import json
from uuid import uuid4
from .shipping_store import ShippingError,timestamp

TABLES={'shipment_trash_meta':{'version'},'shipment_trash':{'shipment_id','trashed','moved_at','restored_at'}}

def validate_extension(connection,known_tables=None):
    tables=known_tables if known_tables is not None else {r[0] for r in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    found=tables & TABLES.keys()
    if not found:return False
    if found!=TABLES.keys() or [r[0] for r in connection.execute('SELECT version FROM shipment_trash_meta')]!=[1]:
        raise ShippingError('휴지통 정보를 확인하지 못했습니다. 기존 출고는 변경하지 않았습니다.')
    for name,columns in TABLES.items():
        if {r[1] for r in connection.execute('PRAGMA table_info('+name+')')}!=columns:
            raise ShippingError('휴지통 구조를 확인하지 못했습니다. 정상 백업을 확인해 주세요.')
    if connection.execute('SELECT 1 FROM shipment_trash WHERE trashed NOT IN (0,1) LIMIT 1').fetchone():
        raise ShippingError('휴지통 상태를 확인하지 못했습니다. 기존 자료를 보존했습니다.')
    return True

def visible_clause(connection,alias='s',known_tables=None):
    if not validate_extension(connection,known_tables):return '1=1'
    return 'NOT EXISTS (SELECT 1 FROM shipment_trash bin WHERE bin.shipment_id='+alias+'.id AND bin.trashed=1)'

def is_trashed(connection,identifier):
    if not validate_extension(connection):return False
    row=connection.execute('SELECT trashed FROM shipment_trash WHERE shipment_id=?',(identifier,)).fetchone()
    return bool(row and row[0])

def assert_visible(connection,identifier):
    if is_trashed(connection,identifier):raise ShippingError('휴지통에 있는 출고입니다. 먼저 복원해 주세요. 입력은 저장하지 않았습니다.')

def set_state(store,identifier,version,trashed):
    current=store.get(identifier)
    if current.version!=version:raise ShippingError('다른 작업에서 출고가 변경되었습니다. 새로고침한 뒤 다시 시도해 주세요.')
    if is_trashed(store.connection,identifier)==trashed:return current
    if not validate_extension(store.connection):
        store.backup(store.path.with_name('before-trash-'+datetime.now().strftime('%Y%m%d-%H%M%S')+'-'+uuid4().hex[:8]+'.sqlite3'))
    with store._transaction():
        current=store.get(identifier)
        if current.version!=version:raise ShippingError('다른 작업에서 출고가 변경되었습니다. 기존 자료는 유지합니다.')
        if not validate_extension(store.connection):
            store.connection.execute('CREATE TABLE shipment_trash_meta (version INTEGER NOT NULL)')
            store.connection.execute('INSERT INTO shipment_trash_meta VALUES (1)')
            store.connection.execute('''CREATE TABLE shipment_trash (shipment_id TEXT PRIMARY KEY REFERENCES shipments(id),
                trashed INTEGER NOT NULL CHECK(trashed IN (0,1)),moved_at TEXT NOT NULL,restored_at TEXT NOT NULL)''')
        before=asdict(current);now=timestamp();current.version+=1;current.updated_at=now
        store.connection.execute('UPDATE shipments SET version=?,updated_at=? WHERE id=?',(current.version,now,identifier))
        from .shipment_calculation import write as write_calculation
        write_calculation(store,current)
        if trashed:
            store.connection.execute("INSERT INTO shipment_trash VALUES (?,1,?,'') ON CONFLICT(shipment_id) DO UPDATE SET trashed=1,moved_at=excluded.moved_at,restored_at=''",(identifier,now))
        else:store.connection.execute('UPDATE shipment_trash SET trashed=0,restored_at=? WHERE shipment_id=?',(now,identifier))
        store.connection.execute('INSERT INTO history(shipment_id,at,action,before_json,after_json) VALUES (?,?,?,?,?)',
            (identifier,now,'휴지통으로 이동' if trashed else '휴지통에서 복원',json.dumps(before,ensure_ascii=False),json.dumps(asdict(current),ensure_ascii=False)))
    return current

def entries(connection):
    if not validate_extension(connection):return []
    return [dict(r) for r in connection.execute('''SELECT s.id,s.customer,s.status,s.version,s.unloading_date,s.arrival_request,b.moved_at
        FROM shipment_trash b JOIN shipments s ON s.id=b.shipment_id WHERE b.trashed=1 ORDER BY b.moved_at DESC,s.id''')]
