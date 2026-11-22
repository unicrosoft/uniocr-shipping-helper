"""Versioned proof OCR and human review, separate from originals and task states."""
import hashlib
import json
from uuid import uuid4
from .shipping_store import ShippingError, timestamp, database_read
from . import proof_storage
from .proof_files import ProofFile
from .proof_comparison import compare

TABLES = {
    'proof_review_meta': {'version'},
    'proof_ocr_runs': {'id','proof_id','file_revision','expected_key','created_at','state','raw_json'},
    'proof_review_heads': {'proof_id','run_id','state','outcome','compared_key','verified_at','verified_key'},
    'proof_review_events': {'id','shipment_id','proof_id','run_id','at','action','note','expected_key'},
}


def validate_extension(c, *, required=False):
    tables = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")} & TABLES.keys()
    if not tables and not required:
        return False
    if tables != TABLES.keys() or [r[0] for r in c.execute('SELECT version FROM proof_review_meta')] != [1]:
        raise ShippingError('증빙 검수 보관 형식을 확인하지 못했습니다. 원본과 기존 자료는 유지합니다.')
    for table, columns in TABLES.items():
        if {r[1] for r in c.execute('PRAGMA table_info('+table+')')} != columns:
            raise ShippingError('증빙 검수 보관 구조를 확인하지 못했습니다. 정상 백업을 확인해 주세요.')
    return True


def create_extension(c):
    if validate_extension(c):
        return
    for sql in (
        'CREATE TABLE proof_review_meta(version INTEGER NOT NULL)',
        'INSERT INTO proof_review_meta VALUES(1)',
        "CREATE TABLE proof_ocr_runs(id TEXT PRIMARY KEY,proof_id TEXT NOT NULL REFERENCES proof_files(id),file_revision INTEGER NOT NULL,expected_key TEXT NOT NULL,created_at TEXT NOT NULL,state TEXT NOT NULL CHECK(state IN ('processing','ready','failed','cancelled')),raw_json TEXT NOT NULL)",
        "CREATE TABLE proof_review_heads(proof_id TEXT PRIMARY KEY REFERENCES proof_files(id),run_id TEXT NOT NULL,state TEXT NOT NULL CHECK(state IN ('pending','processing','ready','failed','cancelled','stale','confirmed')),outcome TEXT NOT NULL,compared_key TEXT NOT NULL,verified_at TEXT NOT NULL,verified_key TEXT NOT NULL)",
        'CREATE TABLE proof_review_events(id INTEGER PRIMARY KEY,shipment_id TEXT NOT NULL REFERENCES shipments(id),proof_id TEXT NOT NULL REFERENCES proof_files(id),run_id TEXT NOT NULL,at TEXT NOT NULL,action TEXT NOT NULL,note TEXT NOT NULL,expected_key TEXT NOT NULL)',
        'CREATE INDEX proof_runs_file ON proof_ocr_runs(proof_id,created_at)',
        'CREATE INDEX proof_reviews_shipment ON proof_review_events(shipment_id,id)',
        "INSERT INTO proof_review_heads SELECT id,'','pending','','','','' FROM proof_files",
    ):
        c.execute(sql)


def expected_key(record, pallet):
    # Checklist, memo, urgency and unrelated dispatch edits do not invalidate a review.
    fields = ('customer','unloading_place','loading_date','unloading_date','shipment_type','visit_date','visit_place')
    value = {k: getattr(record, k) for k in fields}
    value['items'] = [{k:getattr(item,k) for k in ('name','quantity','unit','specification')} for item in record.items]
    value['pallet'] = pallet
    return hashlib.sha256(json.dumps(value,ensure_ascii=False,sort_keys=True).encode()).hexdigest()


def key(store, record, kind='receipt'):
    pallet=proof_storage.context(store,record)['pallet'] if kind=='pallet_slip' else ''
    return expected_key(record,pallet)


def invalidate(store, record):
    """Caller owns the existing save transaction. Keep prior review events/runs."""
    rows=store.connection.execute("SELECT h.proof_id,h.compared_key,f.kind FROM proof_review_heads h JOIN proof_files f ON f.id=h.proof_id WHERE f.shipment_id=? AND h.state IN ('confirmed','ready')",(record.id,)).fetchall()
    if not rows:return
    keys={kind:key(store,record,kind) for kind in {r['kind'] for r in rows}}
    store.connection.executemany("UPDATE proof_review_heads SET state='stale',verified_at='',verified_key='' WHERE proof_id=?",((r['proof_id'],) for r in rows if r['compared_key']!=keys[r['kind']]))


def file_changed(store, identifier):
    store.connection.execute("UPDATE proof_review_heads SET state='stale',verified_at='',verified_key='' WHERE proof_id=?",(identifier,))


def attached(store, identifiers):
    store.connection.executemany("INSERT INTO proof_review_heads VALUES(?,'','pending','','','','')",((i,) for i in identifiers))


def file_row(store, shipment_id, identifier, *, active=True, metadata_only=False):
    from .shipping_trash import assert_visible
    assert_visible(store.connection, shipment_id)
    columns='id,shipment_id,kind,name,media_type,sha256,created_at,deleted_at,revision' if metadata_only else '*'
    row = store.connection.execute('SELECT '+columns+' FROM proof_files WHERE shipment_id=? AND id=?',(shipment_id,identifier)).fetchone()
    if row is None or (active and row['deleted_at']):
        raise ShippingError('활성 증빙을 찾지 못했습니다. 목록을 다시 확인해 주세요. 원본은 유지합니다.')
    return row


@database_read
def original(store, shipment_id, identifier):
    row = file_row(store,shipment_id,identifier)
    data = row['original']
    if not isinstance(data,bytes) or hashlib.sha256(data).hexdigest() != row['sha256']:
        raise ShippingError('증빙 원본을 확인하지 못했습니다. 기존 파일은 보존합니다.')
    return ProofFile(row['name'],row['media_type'],data,row['sha256'])


def start(store, record, identifier, *, restart=False):
    with store._transaction():
        current = proof_storage.editable(store,record)
        row = file_row(store,record.id,identifier)
        run = uuid4().hex
        old = store.connection.execute('SELECT run_id,state FROM proof_review_heads WHERE proof_id=?',(identifier,)).fetchone()
        if old and old['state'] == 'processing':
            if not restart:
                raise ShippingError('이미 인식 중인 증빙입니다. 현재 작업을 마치거나 중지해 주세요.')
            store.connection.execute("UPDATE proof_ocr_runs SET state='cancelled' WHERE id=? AND state='processing'",(old['run_id'],))
        value = key(store,current,row['kind'])
        store.connection.execute("INSERT INTO proof_ocr_runs VALUES(?,?,?,?,?,'processing','')",(run,identifier,row['revision'],value,timestamp()))
        store.connection.execute("INSERT INTO proof_review_heads VALUES(?,?,'processing','',?,'','') ON CONFLICT(proof_id) DO UPDATE SET run_id=excluded.run_id,state='processing',outcome='',compared_key=excluded.compared_key,verified_at='',verified_key=''",(identifier,run,value))
        return run


def validate_raw(raw):
    from .evidence import read_words
    if not isinstance(raw,dict) or set(raw) != {'pages','engine','offline'} or raw['offline'] is not True or not isinstance(raw['engine'],str):
        raise ShippingError('증빙 인식 결과를 확인하지 못했습니다. 원본은 유지합니다.')
    pages = raw['pages']
    if not isinstance(pages,list) or not pages:
        raise ShippingError('읽은 증빙 페이지가 없습니다. 원본을 직접 확인하거나 다시 인식해 주세요.')
    for i,page in enumerate(pages):
        if (not isinstance(page,dict) or set(page) != {'index','width','height','words'} or type(page['index']) is not int or page['index'] != i
                or any(type(page[k]) is not int or page[k] < 1 for k in ('width','height'))):
            raise ShippingError('증빙 페이지 정보를 확인하지 못했습니다. 원본은 유지합니다.')
        try:
            read_words(page['words'])
        except (TypeError,ValueError,KeyError,OverflowError) as exc:
            raise ShippingError('증빙 인식 단어 정보를 확인하지 못했습니다. 원본은 유지합니다.') from exc
    return raw


def finish(store, shipment_id, identifier, run, *, raw=None, state='ready'):
    if state not in ('ready','failed','cancelled'):
        raise ShippingError('증빙 인식 상태를 확인하지 못했습니다.')
    if state == 'ready':
        validate_raw(raw)
    with store._transaction():
        row = file_row(store,shipment_id,identifier,active=False)
        job = store.connection.execute('SELECT * FROM proof_ocr_runs WHERE id=? AND proof_id=?',(run,identifier)).fetchone()
        if job is None or job['state'] != 'processing':
            raise ShippingError('이미 종료되거나 바뀐 증빙 작업입니다. 최신 목록을 확인해 주세요.')
        store.connection.execute('UPDATE proof_ocr_runs SET state=?,raw_json=? WHERE id=?',(state,json.dumps(raw,ensure_ascii=False) if raw is not None else '',run))
        # A replaced/deleted proof or newer run cannot be silently confirmed by late delivery.
        status = state if row['revision'] == job['file_revision'] and not row['deleted_at'] else 'stale'
        current = store.get(shipment_id)
        outcome = compare(current,raw['pages'],kind=row['kind'])['state'] if state == 'ready' else ''
        store.connection.execute("UPDATE proof_review_heads SET state=?,outcome=?,compared_key=?,verified_at='',verified_key='' WHERE proof_id=? AND run_id=?",(status,outcome,key(store,current,row['kind']),identifier,run))


@database_read
def read(store, shipment_id, identifier, *, run_id=None):
    # Review and provenance comparison need metadata, not original file bytes.
    # original() keeps its byte/hash validation and remains unchanged.
    row = file_row(store,shipment_id,identifier,active=False,metadata_only=True)
    head = store.connection.execute('SELECT * FROM proof_review_heads WHERE proof_id=?',(identifier,)).fetchone()
    if head is None:
        raise ShippingError('증빙 검수 연결을 확인하지 못했습니다. 원본은 유지합니다.')
    result = dict(head)
    result['historical']=run_id is not None and run_id!=head['run_id']
    result['latest_run_id']=head['run_id']
    if run_id is not None:result['run_id']=run_id
    raw = None
    if result['run_id']:
        run = store.connection.execute('SELECT * FROM proof_ocr_runs WHERE id=? AND proof_id=?',(result['run_id'],identifier)).fetchone()
        if run is None:
            raise ShippingError('증빙 OCR 이력을 확인하지 못했습니다. 원본은 유지합니다.')
        if run['raw_json']:
            try: raw = validate_raw(json.loads(run['raw_json']))
            except (ValueError,TypeError) as exc: raise ShippingError('증빙 OCR 보관 자료를 확인하지 못했습니다. 원본은 유지합니다.') from exc
        if result['historical']:result.update(state=run['state'],verified_at='',verified_key='')
    record = store.get(shipment_id)
    result.update(raw=raw,expected_key=key(store,record,row['kind']),file_revision=row['revision'])
    if result['verified_at'] and result['verified_key'] != result['expected_key']:
        result.update(state='stale',verified_at='',verified_key='')
    result['comparison'] = compare(record,raw['pages'],kind=row['kind']) if raw else None
    result['events'] = [dict(r) for r in store.connection.execute('SELECT at,action,note FROM proof_review_events WHERE proof_id=? ORDER BY id',(identifier,))]
    result['runs'] = [dict(r) for r in store.connection.execute('SELECT id,created_at,state,file_revision FROM proof_ocr_runs WHERE proof_id=? ORDER BY created_at,id',(identifier,))]
    return result


@database_read
def statuses(store, shipment_id):
    store.get(shipment_id)
    return {r['proof_id']:dict(r) for r in store.connection.execute('SELECT h.* FROM proof_review_heads h JOIN proof_files f ON f.id=h.proof_id WHERE f.shipment_id=?',(shipment_id,))}


def confirm(store, record, identifier, *, expected, run, revision, note=''):
    if not isinstance(note,str):
        raise ShippingError('검수 메모를 글자로 입력해 주세요.')
    with store._transaction():
        current = proof_storage.editable(store,record)
        file = file_row(store,current.id,identifier)
        data = read(store,current.id,identifier)
        if data['state'] == 'processing' or data['run_id'] != run or data['expected_key'] != expected or file['revision'] != revision:
            raise ShippingError('검수 중 자료가 바뀌었습니다. 최신 원본·비교 결과를 다시 확인해 주세요.')
        now = timestamp()
        store.connection.execute("UPDATE proof_review_heads SET state='confirmed',compared_key=?,verified_at=?,verified_key=? WHERE proof_id=?",(expected,now,expected,identifier))
        store.connection.execute('INSERT INTO proof_review_events(shipment_id,proof_id,run_id,at,action,note,expected_key) VALUES(?,?,?,?,?,?,?)',
            (current.id,identifier,run,now,'OCR 대조 후 사용자 확인' if data['raw'] else '원본 직접 확인',note,expected))
        return now


@database_read
def summaries(store, identifiers=None):
    """Metadata only: one result per shipment. Never reads original/OCR BLOBs."""
    from .shipping_trash import visible_clause
    c = store.connection
    where = visible_clause(c) + " AND s.status!='cancelled'"
    params = []
    if identifiers is not None:
        where += ' AND s.id IN (SELECT value FROM json_each(?))'
        params.append(json.dumps(list(identifiers)))
    values = {}
    sql = '''SELECT s.id,COALESCE(d.completed_at,'') AS delivered,COALESCE(p.state,'unknown') AS pallet,
        SUM(CASE WHEN f.id IS NOT NULL AND f.kind!='pallet_slip' THEN 1 ELSE 0 END) AS receipts,
        SUM(CASE WHEN f.kind='pallet_slip' THEN 1 ELSE 0 END) AS slips,
        SUM(CASE WHEN f.id IS NOT NULL AND (f.kind!='pallet_slip' OR COALESCE(p.state,'unknown')!='no') AND (h.state IS NULL OR h.state!='confirmed') THEN 1 ELSE 0 END) AS unchecked,
        SUM(CASE WHEN h.state='ready' AND h.outcome='불일치' AND (f.kind!='pallet_slip' OR COALESCE(p.state,'unknown')!='no') THEN 1 ELSE 0 END) AS different
        FROM shipments s LEFT JOIN delivery_state d ON d.shipment_id=s.id
        LEFT JOIN proof_pallets p ON p.shipment_id=s.id
        LEFT JOIN proof_files f ON f.shipment_id=s.id AND f.deleted_at=''
        LEFT JOIN proof_review_heads h ON h.proof_id=f.id WHERE '''+where+' GROUP BY s.id'
    for row in c.execute(sql,params):
        reasons = []
        if row['delivered']:
            if not row['receipts']: reasons.append('인수증·영수증·거래명세서 미첨부')
            if row['pallet'] == 'unknown': reasons.append('파레트 출고 여부 확인 필요')
            elif row['pallet'] == 'yes' and not row['slips']: reasons.append('파레트 전표 미첨부')
        if row['different']: reasons.append('증빙 내용 불일치 · 확인 필요')
        elif row['unchecked']: reasons.append('증빙 OCR·사용자 확인 필요')
        values[row['id']] = {'warning':bool(reasons),'reasons':reasons,
                             'caption':'증빙 확인 필요' if reasons else '증빙 대기' if not row['delivered'] else '증빙 확인됨'}
    return values


def warning_clause(alias='s'):
    """Bound-free metadata predicate shared by paginated inquiry and global counts."""
    if alias not in ('s','inquiry'):
        raise ValueError('internal SQL alias')
    sid=alias+'.id'
    pallet="COALESCE((SELECT state FROM proof_pallets WHERE shipment_id="+sid+"),'unknown')"
    return f'''({alias}.status!='cancelled' AND (
        (EXISTS(SELECT 1 FROM delivery_state WHERE shipment_id={sid} AND completed_at!='') AND (
            NOT EXISTS(SELECT 1 FROM proof_files WHERE shipment_id={sid} AND deleted_at='' AND kind!='pallet_slip')
            OR {pallet}='unknown'
            OR ({pallet}='yes' AND NOT EXISTS(SELECT 1 FROM proof_files WHERE shipment_id={sid} AND deleted_at='' AND kind='pallet_slip'))))
        OR EXISTS(SELECT 1 FROM proof_files f LEFT JOIN proof_review_heads h ON h.proof_id=f.id
            WHERE f.shipment_id={sid} AND f.deleted_at='' AND (f.kind!='pallet_slip' OR {pallet}!='no')
            AND (h.state IS NULL OR h.state!='confirmed'))))'''


@database_read
def warning_count(store):
    from .shipping_trash import visible_clause
    return store.connection.execute('SELECT COUNT(*) FROM shipments s WHERE '+visible_clause(store.connection)+' AND '+warning_clause()).fetchone()[0]
