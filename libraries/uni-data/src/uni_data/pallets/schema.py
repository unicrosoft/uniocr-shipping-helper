"""DB11 pallet extension. No application imports, default paths or migrations here."""
import hashlib
from types import SimpleNamespace
from ..shipping_store import ShippingError

TABLES={
 'pallet_meta':{'version'},
 'pallet_accounts':{'id','scope_key','revision','created_at','snapshot_json'},
 'pallet_owners':{'id','kind','created_at'},
 'pallet_entries':{'id','account_id','revision','operation_id'},
 'pallet_entry_revisions':{'entry_id','revision','at','action','payload_json'},
 'pallet_aj_documents':{'id','revision','operation_id'},
 'pallet_aj_revisions':{'document_id','revision','at','action','payload_json'},
 'pallet_files':{'id','owner_id','name','media_type','sha256','original','created_at','retired_at','revision'},
 'pallet_source_links':{'owner_id','snapshot_json','revision'},
 'pallet_events':{'id','entity_id','at','action','payload_json'},
}
TABLE_ORDER=tuple(TABLES)


def validate_schema(c,*,required=False):
    present={r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")} & TABLES.keys()
    if not present and not required:return False
    if not required or present!=TABLES.keys() or [r[0] for r in c.execute('SELECT version FROM pallet_meta')]!=[1]:
        raise ShippingError('파레트 자료의 저장 형식을 확인하지 못했습니다. 기존 자료는 유지합니다.')
    for table,columns in TABLES.items():
        if {r[1] for r in c.execute('PRAGMA table_info('+table+')')}!=columns:
            raise ShippingError('파레트 자료 구조를 확인하지 못했습니다. 정상 백업을 확인해 주세요.')
    required_triggers={t+'_'+op for t in ('pallet_entry_revisions','pallet_aj_revisions','pallet_events') for op in ('update','delete')}|{'pallet_original_immutable','pallet_original_retained'}
    if not required_triggers<={r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='trigger'")}:
        raise ShippingError('파레트 이력·원본 보존 장치를 확인하지 못했습니다.')
    for table,key,kind in (('pallet_entries','entry_id','entry'),('pallet_aj_documents','document_id','aj')):
        revisions='pallet_entry_revisions' if kind=='entry' else 'pallet_aj_revisions'
        if c.execute('SELECT 1 FROM '+table+' h LEFT JOIN pallet_owners o ON o.id=h.id LEFT JOIN '+revisions+' r ON r.'+key+'=h.id AND r.revision=h.revision WHERE o.kind IS NOT ? OR r.revision IS NULL LIMIT 1',(kind,)).fetchone():
            raise ShippingError('파레트 기록과 변경 이력의 연결을 확인하지 못했습니다.')
    return True


def create_schema(c):
    if {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")} & TABLES.keys():
        validate_schema(c,required=True);return
    statements=(
     'CREATE TABLE pallet_meta(version INTEGER NOT NULL)', 'INSERT INTO pallet_meta VALUES(1)',
     'CREATE TABLE pallet_accounts(id TEXT PRIMARY KEY,scope_key TEXT NOT NULL UNIQUE,revision INTEGER NOT NULL CHECK(revision>0),created_at TEXT NOT NULL,snapshot_json TEXT NOT NULL)',
     "CREATE TABLE pallet_owners(id TEXT PRIMARY KEY,kind TEXT NOT NULL CHECK(kind IN ('entry','aj')),created_at TEXT NOT NULL)",
     'CREATE TABLE pallet_entries(id TEXT PRIMARY KEY REFERENCES pallet_owners(id),account_id TEXT NOT NULL REFERENCES pallet_accounts(id),revision INTEGER NOT NULL CHECK(revision>0),operation_id TEXT NOT NULL UNIQUE)',
     'CREATE TABLE pallet_entry_revisions(entry_id TEXT NOT NULL REFERENCES pallet_entries(id),revision INTEGER NOT NULL CHECK(revision>0),at TEXT NOT NULL,action TEXT NOT NULL,payload_json TEXT NOT NULL,PRIMARY KEY(entry_id,revision))',
     'CREATE TABLE pallet_aj_documents(id TEXT PRIMARY KEY REFERENCES pallet_owners(id),revision INTEGER NOT NULL CHECK(revision>0),operation_id TEXT NOT NULL UNIQUE)',
     'CREATE TABLE pallet_aj_revisions(document_id TEXT NOT NULL REFERENCES pallet_aj_documents(id),revision INTEGER NOT NULL CHECK(revision>0),at TEXT NOT NULL,action TEXT NOT NULL,payload_json TEXT NOT NULL,PRIMARY KEY(document_id,revision))',
     'CREATE TABLE pallet_files(id TEXT PRIMARY KEY,owner_id TEXT NOT NULL REFERENCES pallet_owners(id),name TEXT NOT NULL,media_type TEXT NOT NULL,sha256 TEXT NOT NULL,original BLOB NOT NULL,created_at TEXT NOT NULL,retired_at TEXT NOT NULL,revision INTEGER NOT NULL CHECK(revision>0),UNIQUE(owner_id,sha256))',
     'CREATE TABLE pallet_source_links(owner_id TEXT PRIMARY KEY REFERENCES pallet_owners(id),snapshot_json TEXT NOT NULL,revision INTEGER NOT NULL CHECK(revision>0))',
     'CREATE TABLE pallet_events(id INTEGER PRIMARY KEY,entity_id TEXT NOT NULL,at TEXT NOT NULL,action TEXT NOT NULL,payload_json TEXT NOT NULL)',
     'CREATE INDEX pallet_entry_account ON pallet_entries(account_id,id)',
     'CREATE INDEX pallet_file_owner ON pallet_files(owner_id,retired_at)',
     'CREATE INDEX pallet_event_entity ON pallet_events(entity_id,id)',
    )
    for sql in statements:c.execute(sql)
    for table in ('pallet_entry_revisions','pallet_aj_revisions','pallet_events'):
        for operation in ('UPDATE','DELETE'):
            c.execute('CREATE TRIGGER '+table+'_'+operation.lower()+" BEFORE "+operation+' ON '+table+" BEGIN SELECT RAISE(ABORT,'Immutable pallet history'); END")
    c.execute("CREATE TRIGGER pallet_original_immutable BEFORE UPDATE OF original,sha256,name,media_type ON pallet_files BEGIN SELECT RAISE(ABORT,'Immutable pallet original'); END")
    c.execute("CREATE TRIGGER pallet_original_retained BEFORE DELETE ON pallet_files BEGIN SELECT RAISE(ABORT,'Retained pallet original'); END")


def validate_data(c,*,stop=None):
    if not validate_schema(c,required=c.execute('PRAGMA user_version').fetchone()[0]>=11):return
    from . import PalletStore
    store=PalletStore(SimpleNamespace(connection=c))
    from .common import unpack
    from .documents import validate_document
    for row in c.execute('SELECT payload_json FROM pallet_entry_revisions'):
        if stop:stop()
        store._validate_entry(unpack(row[0]))
    for row in c.execute('SELECT payload_json FROM pallet_aj_revisions'):
        if stop:stop()
        validate_document(unpack(row[0]))
    for row in c.execute('SELECT snapshot_json FROM pallet_source_links'):
        if stop:stop()
        value=unpack(row[0])
        if value and not {'shipment_id','company_id','customer_id','place_id'}<=value.keys():raise ShippingError('파레트 출처 연결 정보를 확인하지 못했습니다.')
    for row in c.execute('SELECT id FROM pallet_accounts'):
        if stop:stop()
        store.account(row[0]);store.project(row[0])
    for row in c.execute('SELECT id FROM pallet_aj_documents'):
        if stop:stop()
        store.document(row[0])
    for row in c.execute('SELECT id,owner_id,sha256,length(original) FROM pallet_files'):
        if stop:stop()
        if row[3]<1:raise ShippingError('파레트 원본이 비어 있습니다. 복원하지 않았습니다.')
        digest=hashlib.sha256()
        # sqlite blobopen avoids loading all retained originals into memory.
        rid=c.execute('SELECT rowid FROM pallet_files WHERE id=?',(row[0],)).fetchone()[0]
        with c.blobopen('pallet_files','original',rid,readonly=True) as blob:
            while chunk:=blob.read(1024*1024):
                if stop:stop()
                digest.update(chunk)
        if digest.hexdigest()!=row[2]:raise ShippingError('파레트 첨부 원본의 무결성을 확인하지 못했습니다.')
