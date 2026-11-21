"""Prepare an old backup in an owned staging file; never rewrite the archive.

DB7 has no master data. Preserve the current masters, but never reuse shipment
bindings from the current timeline or infer links from equal names/addresses.
"""
from contextlib import closing
from .sqlite import connect
from .shipping_store import ShippingStore, _check_database
from .reference_data import TABLES, validate_schema


RESTORE_NOTE = ('이전 형식(DB7 이하) 백업에는 기준정보가 없습니다. 그런 백업을 복원하면 현재 우리 업체·거래처·납품 장소와 그 이력은 유지하고, '
                '과거 출고는 자동 연결 없이 복원합니다. 서로 다른 시점의 자료이며 현재 전체 자료는 복원 전 보관본으로 남깁니다.')


def prepare_legacy_reference_restore(prepared, current):
    with closing(connect(prepared, readonly=True)) as incoming:
        _check_database(incoming)
        if incoming.execute('PRAGMA user_version').fetchone()[0] >= 8:
            return False
    with closing(connect(current, readonly=True)) as source:
        source.execute('BEGIN')
        _check_database(source)
        if source.execute('PRAGMA user_version').fetchone()[0] < 8:
            return False
        names = (*TABLES.values(), 'reference_events')
        saved = {name: [dict(r) for r in source.execute('SELECT * FROM ' + name)] for name in names}
    with closing(ShippingStore(prepared)) as target:
        with target._transaction():
            for name, rows in saved.items():
                for row in rows:
                    cols = tuple(row)
                    # Legacy company rows already exist after staged migration.
                    conflict = ' ON CONFLICT(id) DO UPDATE SET ' + ','.join(k + '=excluded.' + k for k in cols if k != 'id') if name == 'own_companies' else ''
                    target.connection.execute('INSERT INTO ' + name + '(' + ','.join(cols) + ') VALUES(' + ','.join('?' for _ in cols) + ')' + conflict, tuple(row.values()))
            validate_schema(target.connection, required=True)
            _check_database(target.connection)
    return True
