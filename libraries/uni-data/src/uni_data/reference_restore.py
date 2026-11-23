"""Prepare an old backup in an owned staging file; never rewrite the archive.

DB7 has no master data. Preserve the current masters, but never reuse shipment
bindings from the current timeline or infer links from equal names/addresses.
"""
from contextlib import closing
from pathlib import Path
from .sqlite import connect
from .shipping_store import ShippingStore, ShippingError, _check_database
from .reference_data import TABLES, validate_schema


RESTORE_NOTE = ('이전 형식(DB7 이하) 백업에는 기준정보가 없습니다. 그런 백업을 복원하면 현재 우리 업체·거래처·납품 장소와 그 이력은 유지하고, '
                '과거 출고는 자동 연결 없이 복원합니다. DB8 이하 백업에는 제품·단가가 없어 현재 제품·단가·이력은 보존합니다. '
                '복원 후 거래처가 없거나 정보가 다르면 단가는 연결 확인 필요로 남고 자동 적용하지 않습니다. '
                'DB9 이하 백업에는 출고 당시 계산 자료가 없어 계산 미연결 상태로 복원하며 현재 출고의 계산을 옮겨 붙이지 않습니다. '
                '서로 다른 시점의 자료이며 현재 전체 자료는 복원 전 보관본으로 남깁니다.')


def _prepare_previous_profiles(prepared, current):
    if Path(prepared).resolve()==Path(current).resolve():
        raise ShippingError('복원 준비 파일은 현재 자료와 분리해야 합니다. 현재 자료는 변경하지 않았습니다.')
    with closing(connect(prepared, readonly=True)) as incoming:
        _check_database(incoming)
        incoming_version = incoming.execute('PRAGMA user_version').fetchone()[0]
        if incoming_version >= 10:
            return False
        if incoming_version == 9:
            # The archive's catalog is authoritative. Only create the absent
            # calculation contract in this staging file; never carry current
            # shipment snapshots into an older timeline.
            with closing(ShippingStore(prepared, upgrade=True)):
                pass
            return True
    with closing(connect(current, readonly=True)) as source:
        source.execute('BEGIN')
        _check_database(source)
        source_version = source.execute('PRAGMA user_version').fetchone()[0]
        if source_version < 8:
            return False
        names = (*TABLES.values(), 'reference_events') if incoming_version < 8 else ()
        if source_version >= 9:
            from .catalog_data import TABLE_ORDER
            names += tuple(n for n in TABLE_ORDER if n != 'catalog_meta')
        if not names:
            return False
        # Keep one read snapshot, copying one row at a time. In particular do not
        # load all retained XLSX originals into RAM before preparing the restore.
        with closing(ShippingStore(prepared, upgrade=True)) as target:
            with target._transaction():
                for name in names:
                    for source_row in source.execute('SELECT * FROM ' + name):
                        row=dict(source_row);cols=tuple(row)
                        # Legacy company rows already exist after staged migration.
                        conflict = ' ON CONFLICT(id) DO UPDATE SET ' + ','.join(k + '=excluded.' + k for k in cols if k != 'id') if name == 'own_companies' else ''
                        target.connection.execute('INSERT INTO ' + name + '(' + ','.join(cols) + ') VALUES(' + ','.join('?' for _ in cols) + ')' + conflict, tuple(row.values()))
                validate_schema(target.connection, required=True)
                _check_database(target.connection)
    return True


def _prepare_previous_sales(prepared,current):
    # Read the archive version BEFORE staged migration changes it.
    with closing(connect(prepared,readonly=True)) as incoming:
        _check_database(incoming)
        version=incoming.execute('PRAGMA user_version').fetchone()[0]
    changed=_prepare_previous_profiles(prepared,current)
    if version>=11:
        from .pallets.schema import validate_data
        with closing(connect(prepared,readonly=True)) as incoming:validate_data(incoming)
        return changed
    from .pallets.schema import TABLE_ORDER,validate_data
    with closing(connect(current,readonly=True)) as source:
        source.execute('BEGIN');_check_database(source)
        present=source.execute('PRAGMA user_version').fetchone()[0]>=11
        if present:validate_data(source)
        with closing(ShippingStore(prepared, upgrade=True)) as target:
            with target._transaction():
                if present:
                    for name in TABLE_ORDER:
                        if name=='pallet_meta':continue
                        for r in source.execute('SELECT * FROM '+name):
                            cols=tuple(r.keys())
                            target.connection.execute('INSERT INTO '+name+'('+','.join(cols)+') VALUES('+','.join('?' for _ in cols)+')',tuple(r))
                validate_data(target.connection);_check_database(target.connection)
    return True


RESTORE_NOTE+=' DB10 이하 백업에는 AJ·KPP가 없어 현재 기록·원본·정정 이력을 보존합니다. 복원된 출고·기준정보와 다른 연결은 재확인이 필요하며 자동으로 합치지 않습니다.'


def _prepare_previous_movements(prepared,current):
    with closing(connect(prepared,readonly=True)) as incoming:
        _check_database(incoming)
        version=incoming.execute('PRAGMA user_version').fetchone()[0]
    changed=_prepare_previous_sales(prepared,current)
    from .sales.schema import TABLE_ORDER,validate_data
    if version>=12:
        with closing(connect(prepared,readonly=True)) as incoming:validate_data(incoming)
        return changed
    with closing(connect(current,readonly=True)) as source:
        source.execute('BEGIN');_check_database(source)
        present=source.execute('PRAGMA user_version').fetchone()[0]>=12
        if present:validate_data(source)
        with closing(ShippingStore(prepared, upgrade=True)) as target:
            with target._transaction():
                if present:
                    for name in TABLE_ORDER:
                        if name=='sales_meta':continue
                        for r in source.execute('SELECT * FROM '+name):
                            cols=tuple(r.keys())
                            target.connection.execute('INSERT INTO '+name+'('+','.join(cols)+')VALUES('+','.join('?'for _ in cols)+')',tuple(r))
                validate_data(target.connection);_check_database(target.connection)
    return True


RESTORE_NOTE+=' DB11 이하 백업에는 판매 기록이 없어 현재 판매·정정/취소/재확정 이력을 보존합니다. 연결이 달라지면 확인 필요로 표시하며 당시 금액을 자동 재계산하거나 다른 출고에 합치지 않습니다.'


RESTORE_NOTE+=' DB12 이하 백업에는 새 KPP 출납이 없어 현재 출납과 모든 정정·취소 이력을 보존합니다. 이는 백업 당시 전체 값으로 되돌리는 것과 다르며 연결이 달라지면 재확인이 필요합니다.'


def prepare_legacy_reference_restore(prepared,current):
    with closing(connect(prepared,readonly=True)) as incoming:
        _check_database(incoming)
        version=incoming.execute('PRAGMA user_version').fetchone()[0]
    changed=_prepare_previous_movements(prepared,current)
    from .kpp_movement.schema import TABLE_ORDER,validate_data
    if version>=13:
        with closing(connect(prepared,readonly=True)) as incoming:validate_data(incoming)
        return changed
    with closing(connect(current,readonly=True)) as source:
        source.execute('BEGIN');_check_database(source)
        present=source.execute('PRAGMA user_version').fetchone()[0]>=13
        if present:validate_data(source)
        with closing(ShippingStore(prepared,upgrade=True)) as target:
            with target._transaction():
                if present:
                    for name in TABLE_ORDER:
                        if name=='kpp_movement_meta':continue
                        for r in source.execute('SELECT * FROM '+name):
                            cols=tuple(r.keys())
                            target.connection.execute('INSERT INTO '+name+'('+','.join(cols)+')VALUES('+','.join('?'for _ in cols)+')',tuple(r))
                validate_data(target.connection);_check_database(target.connection)
    return True
