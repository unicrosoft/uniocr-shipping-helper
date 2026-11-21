"""Dispatch extension v1. All writes share ShippingStore transactions and version checks."""
from dataclasses import asdict
import json
from .shipping_store import database_read
from .jl_dispatch import Draft,Confirmation,decode,amount,copy_issues,confirmation_issues,COMPANIES

TABLES={
    'jl_meta':{'version'},
    'jl_drafts':{'shipment_id','revision','updated_at','payload_json','reference_fare_won'},
    'jl_confirmations':{'shipment_id','revision','recorded_at','payload_json','confirmed_fare_won'},
    'jl_events':{'id','shipment_id','at','action','draft_revision','before_json','after_json'},
}


def validate_extension(connection,*,required=False):
    from .shipping_store import ShippingError
    found={r[0] for r in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")} & set(TABLES)
    if not found and not required:return False
    if found!=set(TABLES) or [r[0] for r in connection.execute('SELECT version FROM jl_meta')]!=[1]:
        raise ShippingError('배차 요청·확정 기록 형식을 확인하지 못했습니다. 기존 파일은 변경하지 않았습니다.')
    for table,columns in TABLES.items():
        if {r[1] for r in connection.execute('PRAGMA table_info('+table+')')}!=columns:
            raise ShippingError('배차 기록 구조를 확인하지 못했습니다. 정상 백업을 확인해 주세요.')
    return True


def create_extension(connection):
    if validate_extension(connection):return
    statements=(
        'CREATE TABLE jl_meta (version INTEGER NOT NULL)', 'INSERT INTO jl_meta VALUES(1)',
        'CREATE TABLE jl_drafts (shipment_id TEXT PRIMARY KEY REFERENCES shipments(id), revision INTEGER NOT NULL, updated_at TEXT NOT NULL, payload_json TEXT NOT NULL, reference_fare_won INTEGER)',
        'CREATE TABLE jl_confirmations (shipment_id TEXT PRIMARY KEY REFERENCES shipments(id), revision INTEGER NOT NULL, recorded_at TEXT NOT NULL, payload_json TEXT NOT NULL, confirmed_fare_won INTEGER NOT NULL)',
        'CREATE TABLE jl_events (id INTEGER PRIMARY KEY, shipment_id TEXT NOT NULL REFERENCES shipments(id), at TEXT NOT NULL, action TEXT NOT NULL, draft_revision INTEGER NOT NULL, before_json TEXT NOT NULL, after_json TEXT NOT NULL)',
        'CREATE INDEX jl_events_shipment ON jl_events(shipment_id,id)',
        "CREATE UNIQUE INDEX jl_copy_once ON jl_events(shipment_id,draft_revision) WHERE action='제이엘 요청문 복사'",
    )
    for sql in statements:connection.execute(sql)


@database_read
def read(store,identifier,*,confirmation=False):
    from .shipping_store import ShippingError
    store.get(identifier)
    table='jl_confirmations' if confirmation else 'jl_drafts'
    row=store.connection.execute('SELECT * FROM '+table+' WHERE shipment_id=?',(identifier,)).fetchone()
    if row is None:return (None,0)
    try:
        payload=decode(Confirmation if confirmation else Draft,json.loads(row['payload_json']))
        if type(row['revision']) is not int or row['revision']<1:raise ValueError()
        expected=amount(payload.confirmed_fare if confirmation else payload.reference_fare)
        if expected!=row['confirmed_fare_won' if confirmation else 'reference_fare_won']:raise ValueError()
        return payload,row['revision']
    except (ValueError,TypeError,KeyError) as exc:
        raise ShippingError('배차 기록을 읽지 못했습니다. 기존 자료는 보존했습니다.') from exc


@database_read
def history(store,identifier):
    store.get(identifier)
    return [dict(r) for r in store.connection.execute('SELECT * FROM jl_events WHERE shipment_id=? ORDER BY id',(identifier,))]


def event(store,identifier,action,before,after,revision=0):
    from .shipping_store import timestamp
    store.connection.execute('INSERT INTO jl_events(shipment_id,at,action,draft_revision,before_json,after_json) VALUES(?,?,?,?,?,?)',
        (identifier,timestamp(),action,revision,json.dumps(before,ensure_ascii=False),json.dumps(after,ensure_ascii=False)))


def editable(store,record):
    from .shipping_store import ShippingError
    from .shipping_trash import assert_visible
    assert_visible(store.connection,record.id)
    current=store.get(record.id)
    if current.version!=record.version:raise ShippingError('다른 작업에서 출고가 변경되었습니다. 입력을 보관하고 최신 출고에서 다시 확인해 주세요.')
    if current.status!='active' or current.shipment_type=='visit':raise ShippingError('진행 중인 일반 출고에서 배차 요청·확정을 저장해 주세요. 기존 기록은 유지합니다.')
    return current


def dispatch_task(record):
    from .shipping_store import ShippingError
    tasks=[t for t in record.tasks if t.title.strip()=='배차 접수' and not t.excluded]
    if len(tasks)!=1:raise ShippingError('배차 접수 업무가 없거나 중복되어 있습니다. 체크리스트에서 사용할 배차 접수 항목을 하나로 확인해 주세요.')
    return tasks[0]


def holds(store,record):
    from .regional_calendar import date_holds
    archive=store.request_evidence(record.id)
    if archive is None:return ()
    evidence=archive['classification']
    intake=store.intake(record.id)
    return date_holds(vars(record),evidence.get('date_provenance',{}),json.loads(intake['assignments_json']) if intake else [])


@database_read
def preflight(store,record,draft,revision):
    from .shipping_store import ShippingError
    current=editable(store,record)
    dispatch_task(current)
    _,saved_revision=read(store,record.id)
    if saved_revision!=revision:raise ShippingError('다른 창에서 요청문이 수정되었습니다. 최신 요청문을 다시 열어 주세요.')
    decode(Draft,asdict(draft))
    held=holds(store,current)
    errors=copy_issues(draft,record.shipping_company,record.dispatch_method,held_dates=held,companies=store.company_choices(record))
    if held and draft.date_basis!=date_basis(store,current):errors.append('변경된 날짜 판단 근거 재확인')
    if errors:raise ShippingError('배차 요청문을 복사할 수 없습니다.\n\n'+'、'.join(errors)+'를 확인해 주세요.')
    return current


def date_basis(store,record):
    return json.dumps([record.loading_date,record.unloading_date,list(holds(store,record))],ensure_ascii=False)


def save_draft(store,record,draft,revision):
    from .shipping_store import ShippingError,timestamp
    draft=decode(Draft,asdict(draft))
    with store._transaction():
        current=editable(store,record)
        if record.dispatch_method!='jl' or record.shipping_company not in store.company_choices(record) or not record.shipping_company:
            raise ShippingError('출고 회사와 제이엘 배차 수단을 선택해 주세요.')
        before,actual=read(store,record.id)
        if actual!=revision:raise ShippingError('다른 창에서 요청문이 수정되었습니다. 최신 내용을 확인해 주세요.')
        if (current.shipping_company,current.dispatch_method)!=(record.shipping_company,record.dispatch_method):
            current.shipping_company=record.shipping_company;current.dispatch_method=record.dispatch_method
            current=store.save(current,'출고 회사·배차 수단 수정')
        if before==draft:return current,actual
        revision=actual+1
        store.connection.execute('INSERT INTO jl_drafts VALUES(?,?,?,?,?) ON CONFLICT(shipment_id) DO UPDATE SET revision=excluded.revision,updated_at=excluded.updated_at,payload_json=excluded.payload_json,reference_fare_won=excluded.reference_fare_won',
            (record.id,revision,timestamp(),json.dumps(asdict(draft),ensure_ascii=False),amount(draft.reference_fare)))
        event(store,record.id,'배차 요청문 초안 저장',asdict(before) if before else {},asdict(draft),revision)
        return current,revision


def copied(store,record,draft,revision):
    """Called only with a verified clipboard receipt, never on a request to write."""
    with store._transaction():
        current=preflight(store,record,draft,revision)
        current,revision=save_draft(store,record,draft,revision)
        task=dispatch_task(current)
        if task.state!='done':
            task.state='done';current=store.save(current,'배차 접수 완료 · 제이엘 요청문 복사(전송·기사 배정 확인 아님)')
        exists=store.connection.execute("SELECT 1 FROM jl_events WHERE shipment_id=? AND draft_revision=? AND action='제이엘 요청문 복사'",(record.id,revision)).fetchone()
        if not exists:event(store,record.id,'제이엘 요청문 복사',{}, {'method':'제이엘 요청문 복사','actual_send_confirmed':False,'driver_assigned':False},revision)
        return current,revision


def save_confirmation(store,record,value,revision):
    from .shipping_store import ShippingError,timestamp
    value=decode(Confirmation,asdict(value));errors=confirmation_issues(value)
    if errors:raise ShippingError('배차 완료 정보를 저장할 수 없습니다.\n\n'+'、'.join(errors)+'를 확인해 주세요.')
    with store._transaction():
        current=editable(store,record)
        if dispatch_task(current).state!='done':raise ShippingError('배차 접수를 먼저 완료해 주세요. 기사 배정과 배송 완료는 별도로 관리합니다.')
        before,actual=read(store,record.id,confirmation=True)
        if actual!=revision:raise ShippingError('다른 창에서 배차 완료 정보가 변경되었습니다. 최신 내용을 확인해 주세요.')
        if before==value:return actual
        revision=actual+1
        store.connection.execute('INSERT INTO jl_confirmations VALUES(?,?,?,?,?) ON CONFLICT(shipment_id) DO UPDATE SET revision=excluded.revision,recorded_at=excluded.recorded_at,payload_json=excluded.payload_json,confirmed_fare_won=excluded.confirmed_fare_won',
            (record.id,revision,timestamp(),json.dumps(asdict(value),ensure_ascii=False),amount(value.confirmed_fare)))
        event(store,record.id,'배차 완료 정보 수정' if before else '배차 완료 · 기사 배정 확인',asdict(before) if before else {},asdict(value))
        from .jl_fares import snapshot
        snapshot(store, current, value, revision, before)
        return revision


def history_text(entries):
    captions={'customer':'상호','loading_place':'상차지','unloading_place':'하차지','pallet_kind':'파레트 종류',
        'pallet_specification':'파레트 규격','pallet_quantity':'파레트 수량','boxes':'박스 수','vehicle':'차량',
        'goods':'물품','destination_phone':'하차지 연락처','loading_date':'상차일','loading_time':'상차시간',
        'unloading_date':'하차일','unloading_time':'하차시간',
        'delivery':'배송 조건','reference_fare':'기존 운임비','payment':'운임 지급 조건','special':'특이사항',
        'include_company':'본문 회사명 표시','date_confirmed':'날짜 확인','body':'요청문 본문',
        'driver':'기사명','phone':'기사 전화번호','confirmed_fare':'확정 운임비','note':'기사 메모','confirmed_at':'배차 확정 시각'}
    lines=[]
    for entry in entries:
        lines.append(entry['at']+' · '+entry['action'])
        if entry['action']=='제이엘 요청문 복사':lines.append('  클립보드 복사 성공 · 실제 전송·기사 배정은 별도 확인');continue
        before=json.loads(entry['before_json']);after=json.loads(entry['after_json'])
        if entry['action']=='제이엘 요청문 검수 보관':
            old_manual=(before.get('manual') or {}).get('body','')
            new_manual=(after.get('manual') or {}).get('body','')
            if old_manual!=new_manual:
                lines.append('  수기 수정본: '+(new_manual or '비어 있음'))
            for key,caption in (('fare_source','생성 초안 운임 출처'),('manual_fare_source','수기 수정본 운임 출처')):
                if before.get(key)!=after.get(key):
                    source=after.get(key) or {}
                    lines.append('  '+caption+': '+(source.get('label') or ('사용자 직접 입력' if source.get('kind')=='manual' else '미기록')))
            if before.get('review_basis')!=after.get('review_basis') or before.get('review_body')!=after.get('review_body'):
                lines.append('  현재 관련 정보와 수기 문구 재확인 기록')
            continue
        if entry['action']=='제이엘 수기 요청문 복사':
            lines.append('  선택한 수기 문구 클립보드 복사 성공 · 실제 전송·기사 배정은 별도 확인')
            continue
        for key,caption in captions.items():
            if before.get(key)!=after.get(key):lines.append('  '+caption+': '+str(before.get(key,'미입력'))+' → '+str(after.get(key,'미입력')))
    return '\n'.join(lines)
