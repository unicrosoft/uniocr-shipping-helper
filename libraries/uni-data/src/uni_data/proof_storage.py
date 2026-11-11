"""Transactional supporting documents and task completion policy; original OCR is separate."""
import json,re
from uuid import uuid4
from .shipping_store import ShippingError,timestamp,database_read
from .proof_files import KINDS,PALLETS,ProofFile,validate

TABLES={'proof_meta':{'version'},'proof_pallets':{'shipment_id','state','revision','updated_at'},
 'proof_files':{'id','shipment_id','kind','name','media_type','sha256','original','created_at','deleted_at','revision'},
 'proof_events':{'id','shipment_id','at','action','payload_json'},
 'proof_tasks':{'task_id','shipment_id','family'}}
TASKS={'영수증 처리':'receipt','전표 마감':'slip'}


def validate_extension(connection,*,required=False):
    found={r[0] for r in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")} & set(TABLES)
    if not found and not required:return False
    if found!=set(TABLES) or [r[0] for r in connection.execute('SELECT version FROM proof_meta')]!=[1]:
        raise ShippingError('증빙 보관 형식을 확인하지 못했습니다. 기존 파일은 변경하지 않았습니다.')
    for table,columns in TABLES.items():
        if {r[1] for r in connection.execute('PRAGMA table_info('+table+')')}!=columns:
            raise ShippingError('증빙 보관 구조를 확인하지 못했습니다. 정상 백업을 확인해 주세요.')
    return True


def create_extension(c):
    if validate_extension(c):return
    for sql in ('CREATE TABLE proof_meta(version INTEGER NOT NULL)','INSERT INTO proof_meta VALUES(1)',
        "CREATE TABLE proof_pallets(shipment_id TEXT PRIMARY KEY REFERENCES shipments(id),state TEXT NOT NULL CHECK(state IN ('unknown','yes','no')),revision INTEGER NOT NULL,updated_at TEXT NOT NULL)",
        'CREATE TABLE proof_files(id TEXT PRIMARY KEY,shipment_id TEXT NOT NULL REFERENCES shipments(id),kind TEXT NOT NULL,name TEXT NOT NULL,media_type TEXT NOT NULL,sha256 TEXT NOT NULL,original BLOB NOT NULL,created_at TEXT NOT NULL,deleted_at TEXT NOT NULL,revision INTEGER NOT NULL,UNIQUE(shipment_id,kind,sha256))',
        'CREATE INDEX proof_shipment ON proof_files(shipment_id,kind,deleted_at)',
        'CREATE TABLE proof_events(id INTEGER PRIMARY KEY,shipment_id TEXT NOT NULL REFERENCES shipments(id),at TEXT NOT NULL,action TEXT NOT NULL,payload_json TEXT NOT NULL)',
        'CREATE INDEX proof_event_shipment ON proof_events(shipment_id,id)',
        "CREATE TABLE proof_tasks(task_id TEXT PRIMARY KEY,shipment_id TEXT NOT NULL REFERENCES shipments(id),family TEXT NOT NULL CHECK(family IN ('receipt','slip')))"):
        c.execute(sql)
    for title,family in TASKS.items():
        c.execute('INSERT INTO proof_tasks SELECT id,shipment_id,? FROM tasks WHERE trim(title)=?',(family,title))


def family(store,record,task):
    row=store.connection.execute('SELECT shipment_id,family FROM proof_tasks WHERE task_id=?',(task.id,)).fetchone()
    if row and (row['shipment_id']!=record.id or row['family'] not in ('receipt','slip')):
        raise ShippingError('업무의 증빙 연결을 확인하지 못했습니다. 기존 자료는 유지합니다.')
    return row['family'] if row else TASKS.get(task.title.strip())


def bind_tasks(store,record):
    for task in record.tasks:
        category=family(store,record,task)
        if category:store.connection.execute('INSERT OR IGNORE INTO proof_tasks VALUES(?,?,?)',(task.id,record.id,category))


@database_read
def context(store,record):
    state,revision='unknown',0
    row=store.connection.execute('SELECT * FROM proof_pallets WHERE shipment_id=?',(record.id,)).fetchone()
    if row:
        state,revision=row['state'],row['revision']
        if state not in PALLETS or type(revision) is not int or revision<1:raise ShippingError('파레트 출고 구분을 다시 확인해 주세요.')
    counts={'receipt':0,'slip':0}
    for row in store.connection.execute("SELECT kind,COUNT(*) AS total FROM proof_files WHERE shipment_id=? AND deleted_at='' GROUP BY kind",(record.id,)):
        if row['kind'] not in KINDS:raise ShippingError('증빙 종류를 확인하지 못했습니다. 기존 파일은 보존합니다.')
        counts['slip' if row['kind']=='pallet_slip' else 'receipt']+=row['total']
    return {'pallet':state,'revision':revision,**counts,'families':{t.id:family(store,record,t) for t in record.tasks}}


def missing(store,record,task):
    category=family(store,record,task)
    if category is None:return ''
    data=context(store,record)
    if category=='receipt' and not data['receipt']:return '영수증·인수증·거래명세서 중 1개 이상을 첨부해 주세요.'
    if category=='slip':
        if data['pallet']=='unknown':return '파레트 출고 있음·없음을 직접 선택해 주세요.'
        if data['pallet']=='yes' and not data['slip']:return '파레트 출고 전표를 1개 이상 첨부해 주세요.'
    if category=='receipt' or (category=='slip' and data['pallet']=='yes'):
        matching=next(r for r in listing(store,record.id) if (r['kind']=='pallet_slip')==(category=='slip'))
        load(store,record.id,matching['id'])
    return ''


def guard_completion(store,record,before):
    old={t.id:t for t in before.tasks} if before else {}
    for task in record.tasks:
        prior=old.get(task.id)
        if task.state=='done' and not task.excluded and (not prior or prior.state!='done' or prior.excluded):
            error=missing(store,record,task)
            if error:raise ShippingError(task.title+'를 완료할 수 없습니다. '+error+' 기존 완료 기록은 유지됩니다.')


def editable(store,record):
    from .shipping_trash import assert_visible
    assert_visible(store.connection,record.id)
    current=store.get(record.id)
    if current.version!=record.version:raise ShippingError('출고가 변경되었습니다. 입력을 보관하고 최신 출고에서 다시 확인해 주세요.')
    return current


def event(store,identifier,action,payload):
    store.connection.execute('INSERT INTO proof_events(shipment_id,at,action,payload_json) VALUES(?,?,?,?)',
        (identifier,timestamp(),action,json.dumps(payload,ensure_ascii=False)))


def set_pallet(store,record,state,revision):
    if state not in PALLETS:raise ShippingError('파레트 출고 구분을 선택해 주세요.')
    with store._transaction():
        editable(store,record);before=context(store,record)
        if revision!=before['revision']:raise ShippingError('다른 창에서 파레트 구분이 바뀌었습니다. 최신 내용을 확인해 주세요.')
        if state==before['pallet']:return revision
        # An existing completion is preserved; changing the classification never silently reopens it.
        store.connection.execute('INSERT INTO proof_pallets VALUES(?,?,?,?) ON CONFLICT(shipment_id) DO UPDATE SET state=excluded.state,revision=excluded.revision,updated_at=excluded.updated_at',
            (record.id,state,revision+1,timestamp()))
        from .proof_review import invalidate
        invalidate(store,record)
        event(store,record.id,'파레트 출고 구분 수정',{'이전':PALLETS[before['pallet']],'변경':PALLETS[state]})
        return revision+1


def add(store,record,kind,files):
    if kind not in KINDS or not files:raise ShippingError('증빙 종류와 첨부할 파일을 선택해 주세요.')
    files=tuple(validate(f) for f in files)
    if len({f.sha256 for f in files})!=len(files):raise ShippingError('같은 파일이 중복 선택됐습니다. 한 번만 선택해 주세요.')
    with store._transaction():
        editable(store,record)
        for f in files:
            prior=store.connection.execute('SELECT deleted_at FROM proof_files WHERE shipment_id=? AND kind=? AND sha256=?',(record.id,kind,f.sha256)).fetchone()
            if prior:raise ShippingError('이미 보관한 동일 증빙입니다. 삭제한 파일이라면 삭제 목록에서 복원해 주세요.')
        ids=[]
        for f in files:
            identifier=uuid4().hex;ids.append(identifier)
            store.connection.execute('INSERT INTO proof_files VALUES(?,?,?,?,?,?,?,?,?,?)',
                (identifier,record.id,kind,f.name,f.media_type,f.sha256,f.data,timestamp(),'',1))
            event(store,record.id,'증빙 첨부',{'종류':KINDS[kind],'파일':f.name})
        from .proof_review import attached
        attached(store,ids)
        return tuple(ids)


@database_read
def listing(store,identifier,*,deleted=False):
    store.get(identifier)
    rows=[dict(r) for r in store.connection.execute('SELECT id,kind,name,media_type,sha256,created_at,deleted_at,revision,length(original) AS size FROM proof_files WHERE shipment_id=?'+('' if deleted else " AND deleted_at=''")+' ORDER BY created_at,id',(identifier,))]
    for row in rows:
        if (not all(isinstance(row[k],str) for k in ('id','kind','name','media_type','sha256','created_at','deleted_at'))
                or row['kind'] not in KINDS or not re.fullmatch('[0-9a-f]{32}',row['id'])
                or not re.fullmatch('[0-9a-f]{64}',row['sha256']) or not row['name'].strip()
                or type(row['revision']) is not int or row['revision']<1 or type(row['size']) is not int or row['size']<1):
            raise ShippingError('증빙 목록의 저장 정보를 확인하지 못했습니다. 기존 파일은 보존합니다.')
    return rows


@database_read
def load(store,shipment_id,identifier):
    store.get(shipment_id)
    row=store.connection.execute('SELECT * FROM proof_files WHERE shipment_id=? AND id=?',(shipment_id,identifier)).fetchone()
    if row is None or row['kind'] not in KINDS:raise ShippingError('보관한 증빙을 찾지 못했습니다. 목록을 새로 열어 주세요.')
    if not isinstance(row['original'],bytes):raise ShippingError('증빙 원본의 저장 정보를 확인하지 못했습니다. 기존 파일은 보존합니다.')
    return validate(ProofFile(row['name'],row['media_type'],bytes(row['original']),row['sha256']))


def trash(store,record,identifier,revision,*,restore=False):
    with store._transaction():
        current=editable(store,record)
        row=store.connection.execute('SELECT kind,name,revision,deleted_at FROM proof_files WHERE shipment_id=? AND id=?',(record.id,identifier)).fetchone()
        if row is None or row['revision']!=revision:raise ShippingError('증빙 목록이 바뀌었습니다. 최신 목록을 확인해 주세요.')
        if row['kind'] not in KINDS:raise ShippingError('증빙 종류를 확인하지 못했습니다.')
        if bool(row['deleted_at'])!=restore:raise ShippingError('이미 처리된 증빙입니다. 목록을 새로 열어 주세요.')
        category='slip' if row['kind']=='pallet_slip' else 'receipt';data=context(store,current)
        needed=category=='receipt' or data['pallet']=='yes'
        if not restore and needed and data[category]<=1 and any(t.state=='done' and not t.excluded and family(store,current,t)==category for t in current.tasks):
            raise ShippingError('완료 업무의 마지막 필수 증빙입니다. 해당 업무를 먼저 완료 해제한 뒤 삭제해 주세요. 기존 파일은 보존합니다.')
        store.connection.execute('UPDATE proof_files SET deleted_at=?,revision=revision+1 WHERE id=?',('' if restore else timestamp(),identifier))
        from .proof_review import file_changed
        file_changed(store,identifier)
        event(store,record.id,'증빙 복원' if restore else '증빙 삭제(복원 가능)',{'종류':KINDS[row['kind']],'파일':row['name']})


@database_read
def history_text(store,identifier):
    lines=[]
    for row in store.connection.execute('SELECT at,action,payload_json FROM proof_events WHERE shipment_id=? ORDER BY id',(identifier,)):
        if not isinstance(row['at'],str) or not isinstance(row['action'],str):raise ShippingError('증빙 이력을 확인하지 못했습니다. 기존 파일은 보존합니다.')
        try:payload=json.loads(row['payload_json'])
        except (ValueError,TypeError) as exc:raise ShippingError('증빙 이력을 확인하지 못했습니다. 기존 파일은 보존합니다.') from exc
        if not isinstance(payload,dict) or not all(isinstance(k,str) and isinstance(v,str) for k,v in payload.items()):raise ShippingError('증빙 이력을 확인하지 못했습니다.')
        lines.append(row['at']+' · '+row['action']+' · '+' / '.join(k+': '+v for k,v in payload.items()))
    return '\n'.join(lines)
