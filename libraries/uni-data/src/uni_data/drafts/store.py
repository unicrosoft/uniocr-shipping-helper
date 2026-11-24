from contextlib import closing
from datetime import datetime
from pathlib import Path
from uuid import uuid4
import hashlib,json,sqlite3,os,tempfile,re

APPLICATION_ID=0x57445246
FORMAT=1
KINDS={'shipping':{'shipment','kpp'},'journal':{'todo','entry'},'calendar':{'event'}}
LEGACY_KINDS={role:frozenset(kinds) for role,kinds in KINDS.items()}
LINK_KINDS=frozenset({'place_form','price_form'})
KINDS['shipping']=KINDS['shipping']|LINK_KINDS
TABLES={
 'draft_meta':('version','role','owner_key'),
 'draft_entries':('id','kind','source_ref','basis_json','revision','state','title','payload_json','created_at','updated_at','needs_recheck','result_ref'),
 'draft_history':('draft_id','revision','action','at','payload_json','basis_json'),
}

class DraftError(Exception):pass


def allowed_kinds(role,version):
    if role not in KINDS:raise DraftError('임시 작성의 소속을 확인하지 못했습니다.')
    if version==1:return LEGACY_KINDS[role]
    if version==2 and role=='shipping':return KINDS[role]
    raise DraftError('지원하지 않는 임시 보관 형식입니다. 기존 자료는 변경하지 않았습니다.')


def current_format(c,role,owner=None):
    version=c.execute('PRAGMA user_version').fetchone()[0]
    meta=c.execute('SELECT version,role,owner_key FROM draft_meta').fetchall()
    if (c.execute('PRAGMA application_id').fetchone()[0]!=APPLICATION_ID or len(meta)!=1 or meta[0][0]!=version
            or meta[0][1]!=role or owner is not None and meta[0][2]!=owner_key(owner,role)):
        raise DraftError('임시 보관 형식이나 소속이 변경됐습니다. 입력은 유지합니다.')
    allowed_kinds(role,version)
    return version

def stamp():return datetime.now().astimezone().isoformat(timespec='microseconds')

def owner_key(owner,role):
    if role not in KINDS:raise DraftError('임시 작성의 소속 자료를 확인하지 못했습니다.')
    return hashlib.sha256((role+'\0'+str(Path(owner).resolve()).casefold()).encode('utf-8')).hexdigest()

def draft_path(owner,role):
    owner=Path(owner).absolute()
    return owner.parent/'workdori-drafts'/('draft-'+owner_key(owner,role)[:32]+'.sqlite3')

def packed(value):
    try:
        if not isinstance(value,dict) or not value:raise ValueError()
        def safe(v):
            if v is None or type(v) in (str,int,bool):return
            if isinstance(v,list):
                for x in v:safe(x)
            elif isinstance(v,dict) and all(isinstance(k,str) for k in v):
                for x in v.values():safe(x)
            else:raise ValueError()
        safe(value)
        return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False)
    except (ValueError,TypeError,RecursionError,UnicodeError):raise DraftError('임시 작성 내용을 보관 가능한 형식으로 확인하지 못했습니다. 입력은 유지합니다.') from None

def validate_connection(c,*,owner=None,role=None):
    try:
        version=c.execute('PRAGMA user_version').fetchone()[0]
        if c.execute('PRAGMA application_id').fetchone()[0]!=APPLICATION_ID:raise ValueError()
        names={r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
        if names!=set(TABLES):raise ValueError()
        for table,cols in TABLES.items():
            if tuple(r[1]for r in c.execute('PRAGMA table_info('+table+')'))!=cols:raise ValueError()
        meta=c.execute('SELECT version,role,owner_key FROM draft_meta').fetchall()
        if len(meta)!=1 or type(meta[0][0]) is not int or meta[0][0]!=version or meta[0][1] not in KINDS or not isinstance(meta[0][2],str) or not re.fullmatch('[0-9a-f]{64}',meta[0][2]):raise ValueError()
        kinds=allowed_kinds(meta[0][1],version)
        if role is not None and meta[0][1]!=role:raise ValueError()
        if owner is not None and meta[0][2]!=owner_key(owner,meta[0][1]):raise ValueError()
        if [tuple(r) for r in c.execute('PRAGMA quick_check')]!=[('ok',)] or c.execute('PRAGMA foreign_key_check').fetchone():raise ValueError()
        for r in c.execute('SELECT kind,revision,state,payload_json,basis_json,needs_recheck FROM draft_entries'):
            if r[0] not in kinds or type(r[1]) is not int or r[1]<1 or r[2] not in ('draft','pending','applied') or type(r[5]) is not int or r[5] not in (0,1):raise ValueError()
            packed(json.loads(r[3]));packed(json.loads(r[4]))
        for r in c.execute('SELECT payload_json,basis_json,revision,action FROM draft_history'):
            packed(json.loads(r[0]));packed(json.loads(r[1]))
            if type(r[2]) is not int or r[2]<1 or r[3] not in ('save','pending','applied'):raise ValueError()
        for row in c.execute('''SELECT e.revision,e.state,e.payload_json,e.basis_json,h.revision,h.action,h.payload_json,h.basis_json,
                              (SELECT COUNT(*) FROM draft_history WHERE draft_id=e.id) FROM draft_entries e
                              LEFT JOIN draft_history h ON h.draft_id=e.id AND h.revision=e.revision'''):
            if row[0]!=row[4] or row[0]!=row[8] or row[2:4]!=row[6:8] or row[5]!=('save' if row[1]=='draft' else row[1]):raise ValueError()
        return dict(version=version,role=meta[0][1],owner_key=meta[0][2])
    except (ValueError,TypeError,KeyError,sqlite3.Error,RecursionError):raise DraftError('임시 보관 파일의 형식·소속·무결성을 확인하지 못했습니다. 기존 자료는 변경하지 않았습니다.') from None

def validate_file(path,*,owner=None,role=None):
    with closing(sqlite3.connect(Path(path).resolve().as_uri()+'?mode=ro',uri=True)) as c:return validate_connection(c,owner=owner,role=role)

def mark_recheck(path):
    validate_file(path)
    with closing(sqlite3.connect(path)) as c:
        with c:c.execute('UPDATE draft_entries SET needs_recheck=1')

class DraftStore:
    def __init__(self,owner,role,*,path=None,create=True):
        self.owner=Path(owner).absolute();self.role=role;self.path=Path(path) if path is not None else draft_path(owner,role);self.connection=None;self.migration_backup=None
        if self.path.is_symlink() or self.path.parent.is_symlink():raise DraftError('연결된 임시 보관 파일은 사용하지 않습니다.')
        if not create and not self.path.is_file():raise DraftError('보관한 임시 작성이 없습니다.')
        try:
            self.path.parent.mkdir(parents=True,exist_ok=True)
            if not self.path.exists() and create:
                with tempfile.TemporaryDirectory(prefix='.draft-init-',dir=self.path.parent) as folder:
                    candidate=Path(folder)/'new.sqlite3'
                    with closing(sqlite3.connect(candidate)) as c:
                        c.execute('BEGIN IMMEDIATE')
                        c.execute('CREATE TABLE draft_meta(version INTEGER NOT NULL,role TEXT NOT NULL,owner_key TEXT NOT NULL)')
                        c.execute('CREATE TABLE draft_entries(id TEXT PRIMARY KEY,kind TEXT NOT NULL,source_ref TEXT NOT NULL,basis_json TEXT NOT NULL,revision INTEGER NOT NULL,state TEXT NOT NULL,title TEXT NOT NULL,payload_json TEXT NOT NULL,created_at TEXT NOT NULL,updated_at TEXT NOT NULL,needs_recheck INTEGER NOT NULL,result_ref TEXT NOT NULL)')
                        c.execute('CREATE TABLE draft_history(draft_id TEXT NOT NULL REFERENCES draft_entries(id),revision INTEGER NOT NULL,action TEXT NOT NULL,at TEXT NOT NULL,payload_json TEXT NOT NULL,basis_json TEXT NOT NULL,PRIMARY KEY(draft_id,revision))')
                        c.execute('INSERT INTO draft_meta VALUES(?,?,?)',(FORMAT,role,owner_key(owner,role)))
                        c.execute('PRAGMA application_id='+str(APPLICATION_ID));c.execute('PRAGMA user_version=1');c.commit()
                    validate_file(candidate,owner=owner,role=role)
                    try:
                        if os.name=='nt':os.rename(candidate,self.path) # Windows rename is exclusive.
                        else:os.link(candidate,self.path)
                    except FileExistsError:pass # Another creator won; validate instead of overwrite.
            if self.path.is_symlink():raise DraftError('연결된 임시 보관 파일은 사용하지 않습니다.')
            c=self.connection=sqlite3.connect(self.path.resolve().as_uri()+'?mode=rw',uri=True,timeout=1);c.execute('PRAGMA foreign_keys=ON')
            validate_connection(c,owner=owner,role=role)
            c.row_factory=sqlite3.Row
        except (sqlite3.Error,OSError,DraftError):
            self.close();raise DraftError('임시 보관 파일을 열지 못했습니다. 기존 업무 자료와 입력은 유지합니다.') from None

    def close(self):
        if self.connection is not None:self.connection.close();self.connection=None

    def row(self,row):
        if row is None:raise DraftError('임시 작성 항목을 다시 선택해 주세요.')
        value=dict(row);value['payload']=json.loads(value.pop('payload_json'));value['basis']=json.loads(value.pop('basis_json'));return value

    def get(self,identifier):return self.row(self.connection.execute('SELECT * FROM draft_entries WHERE id=?',(identifier,)).fetchone())

    def listing(self,kind,*,source_ref=''):
        if kind not in KINDS[self.role]:raise DraftError('다른 화면의 임시 작성은 불러올 수 없습니다.')
        return [self.row(r)for r in self.connection.execute('SELECT * FROM draft_entries WHERE kind=? AND source_ref=? AND state!=? ORDER BY updated_at DESC,id',(kind,str(source_ref),'applied'))]

    def all_entries(self,*,include_applied=False):
        """Owner-scoped overview across input types and original records; read only."""
        return [self.row(r) for r in self.connection.execute(
            'SELECT * FROM draft_entries'+('' if include_applied else ' WHERE state!=?')+' ORDER BY updated_at DESC,id',
            () if include_applied else ('applied',))]

    def save(self,kind,payload,*,basis,source_ref='',title='',identifier=None,revision=0):
        if kind not in KINDS[self.role]:raise DraftError('임시 작성 화면을 확인해 주세요.')
        raw=packed(payload);base=packed(basis);identifier=identifier or uuid4().hex;at=stamp()
        try:
            c=self.connection;c.execute('BEGIN IMMEDIATE')
            version=current_format(c,self.role,self.owner)
            if kind not in allowed_kinds(self.role,version):
                from .migration import upgrade_reserved
                self.migration_backup=upgrade_reserved(self)
            if revision:
                old=self.get(identifier)
                if old['revision']!=revision or old['kind']!=kind or old['source_ref']!=str(source_ref) or old['state']!='draft':raise DraftError('임시 작성이 다른 창에서 변경됐거나 반영 결과 확인이 필요합니다. 입력은 유지합니다.')
                c.execute('UPDATE draft_entries SET basis_json=?,revision=?,title=?,payload_json=?,updated_at=? WHERE id=?',(base,revision+1,title,raw,at,identifier))
            else:c.execute('INSERT INTO draft_entries VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',(identifier,kind,str(source_ref),base,1,'draft',title,raw,at,at,0,''))
            c.execute('INSERT INTO draft_history VALUES(?,?,?,?,?,?)',(identifier,revision+1,'save',at,raw,base));c.commit();return self.get(identifier)
        except (sqlite3.Error,OSError,DraftError) as exc:
            self.connection.rollback()
            if isinstance(exc,DraftError):raise
            raise DraftError('임시 작성을 저장하지 못했습니다. 기존 임시본과 화면 입력은 유지합니다.') from None

    def transition(self,identifier,revision,state,*,result_ref=''):
        if state not in ('pending','applied'):raise DraftError('임시 작성 반영 상태를 확인해 주세요.')
        try:
            c=self.connection;c.execute('BEGIN IMMEDIATE');old=self.get(identifier)
            current_format(c,self.role,self.owner)
            if old['revision']!=revision or old['state']!=('draft' if state=='pending' else 'pending'):raise DraftError('반영 상태가 달라 자동으로 다시 처리하지 않았습니다.')
            c.execute('UPDATE draft_entries SET state=?,revision=?,updated_at=?,result_ref=? WHERE id=?',(state,revision+1,stamp(),str(result_ref),identifier))
            c.execute('INSERT INTO draft_history VALUES(?,?,?,?,?,?)',(identifier,revision+1,state,stamp(),packed(old['payload']),packed(old['basis'])));c.commit();return self.get(identifier)
        except (sqlite3.Error,OSError,DraftError) as exc:
            self.connection.rollback()
            if isinstance(exc,DraftError):raise
            raise DraftError('임시본의 반영 결과를 기록하지 못했습니다. 다시 저장하지 말고 원기록을 확인해 주세요.') from None
