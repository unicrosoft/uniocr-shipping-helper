"""Format2 is needed only for linked master forms. Caller holds a write reservation."""
from contextlib import closing
from datetime import datetime
from pathlib import Path
from uuid import uuid4
import hashlib,json,os,sqlite3,tempfile


def contents(c):
    """Stream a deterministic logical fingerprint without copying all history."""
    h=hashlib.sha256()
    for table,order in [('draft_meta','version'),('draft_entries','id'),('draft_history','draft_id,revision')]:
        h.update(table.encode())
        for row in c.execute('SELECT * FROM '+table+' ORDER BY '+order):
            h.update(json.dumps(tuple(row),ensure_ascii=False,separators=(',',':')).encode('utf8'));h.update(b'\n')
    return h.hexdigest()


def file_hash(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def upgrade_reserved(store):
    from .store import DraftError,validate_connection,validate_file,current_format
    c=store.connection
    if not c.in_transaction or store.role!='shipping' or current_format(c,store.role)!=1:
        raise DraftError('임시 보관 형식 전환 조건을 확인하지 못했습니다. 입력은 유지합니다.')
    validate_connection(c,owner=store.owner,role=store.role)
    folder=store.path.parent/'before-format2'
    if folder.is_symlink():raise DraftError('전환 전 보관 위치가 연결된 폴더입니다. 기존 자료는 유지합니다.')
    folder.mkdir(exist_ok=True)
    if not folder.resolve().is_relative_to(store.path.parent.resolve()):raise DraftError('전환 전 보관 위치를 확인하지 못했습니다.')
    final=folder/(store.path.stem+'-'+uuid4().hex)
    with tempfile.TemporaryDirectory(prefix='.draft-upgrade-',dir=folder) as name:
        stage=Path(name);copy=stage/'drafts.sqlite3'
        # BEGIN IMMEDIATE prevents other writers, while a separate read connection
        # can use SQLite's backup API without backing up a write transaction.
        with closing(sqlite3.connect(store.path.resolve().as_uri()+'?mode=ro',uri=True,timeout=1)) as source,closing(sqlite3.connect(copy)) as target:
            source.backup(target)
        info=validate_file(copy,owner=store.owner,role=store.role)
        with closing(sqlite3.connect(copy)) as check:
            if info['version']!=1 or contents(c)!=contents(check):raise DraftError('전환 전 사본의 값과 이력을 확인하지 못했습니다. 기존 자료는 유지합니다.')
        with copy.open('r+b') as f:os.fsync(f.fileno())
        data=dict(type='workdori-draft-before-format2',created_at=datetime.now().astimezone().isoformat(),
                  owner_key=info['owner_key'],size=copy.stat().st_size,sha256=file_hash(copy))
        with (stage/'manifest.json').open('x',encoding='utf8') as f:
            json.dump(data,f,ensure_ascii=False,indent=2);f.flush();os.fsync(f.fileno())
        if final.exists():raise DraftError('전환 전 사본 위치가 이미 있습니다. 기존 자료는 유지합니다.')
        os.rename(stage,final)
    copy=final/'drafts.sqlite3'
    if file_hash(copy)!=data['sha256'] or copy.stat().st_size!=data['size']:raise DraftError('전환 전 사본 검증에 실패했습니다. 기존 자료는 유지합니다.')
    # The format change and first new entry commit together in DraftStore.save.
    c.execute('UPDATE draft_meta SET version=2');c.execute('PRAGMA user_version=2')
    return final
