"""Explicit delivery/collection confirmation, independent of dispatch and task state."""
import json
from .shipping_store import ShippingError,database_read,timestamp

TABLES={'delivery_meta':{'version'},
        'delivery_state':{'shipment_id','completed_at','revision'},
        'delivery_events':{'id','shipment_id','at','completed_at','action'}}


def validate_extension(c,*,required=False):
    found={r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")} & set(TABLES)
    if not found and not required:return False
    if found!=set(TABLES) or [r[0] for r in c.execute('SELECT version FROM delivery_meta')]!=[1]:
        raise ShippingError('배송·수령 완료 기록 형식을 확인하지 못했습니다. 기존 자료는 변경하지 않았습니다.')
    for table,columns in TABLES.items():
        if {r[1] for r in c.execute('PRAGMA table_info('+table+')')}!=columns:
            raise ShippingError('배송 완료 기록 구조를 확인하지 못했습니다. 정상 백업을 확인해 주세요.')
    return True


def create_extension(c):
    if validate_extension(c):return
    for sql in ('CREATE TABLE delivery_meta(version INTEGER NOT NULL)','INSERT INTO delivery_meta VALUES(1)',
        'CREATE TABLE delivery_state(shipment_id TEXT PRIMARY KEY REFERENCES shipments(id),completed_at TEXT NOT NULL,revision INTEGER NOT NULL CHECK(revision>0))',
        'CREATE INDEX delivery_completed ON delivery_state(completed_at)',
        'CREATE TABLE delivery_events(id INTEGER PRIMARY KEY,shipment_id TEXT NOT NULL REFERENCES shipments(id),at TEXT NOT NULL,completed_at TEXT NOT NULL,action TEXT NOT NULL)',
        'CREATE INDEX delivery_event_shipment ON delivery_events(shipment_id,id)'):
        c.execute(sql)


@database_read
def read(store,identifier):
    store.get(identifier)
    row=store.connection.execute('SELECT completed_at,revision FROM delivery_state WHERE shipment_id=?',(identifier,)).fetchone()
    if row is None:return {'completed_at':'','revision':0}
    from datetime import datetime
    try:
        if type(row['revision']) is not int or row['revision']<1:raise ValueError()
        if row['completed_at']:datetime.fromisoformat(row['completed_at'])
    except (ValueError,TypeError):raise ShippingError('배송 완료 시각을 확인하지 못했습니다. 기존 자료는 유지합니다.') from None
    return dict(row)


@database_read
def set_completed(store,record,completed,revision):
    from .shipping_trash import assert_visible
    if type(completed) is not bool or type(revision) is not int:
        raise ShippingError('배송·수령 완료 작업을 다시 확인해 주세요.')
    with store._transaction():
        assert_visible(store.connection,record.id)
        current=store.get(record.id);before=read(store,record.id)
        if current.version!=record.version or before['revision']!=revision:
            raise ShippingError('다른 창에서 출고가 변경되었습니다. 최신 내용을 확인한 뒤 다시 처리해 주세요.')
        if bool(before['completed_at'])==completed:return before
        now=timestamp();at=now if completed else ''
        caption='수령' if current.shipment_type=='visit' else '배송'
        action=caption+(' 완료 확인' if completed else ' 완료 해제')
        store.connection.execute('INSERT INTO delivery_state VALUES(?,?,?) ON CONFLICT(shipment_id) DO UPDATE SET completed_at=excluded.completed_at,revision=excluded.revision',
            (record.id,at,revision+1))
        store.connection.execute('INSERT INTO delivery_events(shipment_id,at,completed_at,action) VALUES(?,?,?,?)',(record.id,now,at,action))
        # Existing history UI and backups include these events without changing the shipment.
        store.connection.execute('INSERT INTO history(shipment_id,at,action,before_json,after_json) VALUES(?,?,?,?,?)',
            (record.id,now,action,json.dumps({'delivery_completed_at':before['completed_at']}),json.dumps({'delivery_completed_at':at})))
        return {'completed_at':at,'revision':revision+1}
