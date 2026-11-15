"""Format1 -> 2 only, with a verified durable original backup before DDL."""
from datetime import datetime
from contextlib import closing
from pathlib import Path
from uuid import uuid4
import hashlib,json,os,sqlite3
from .schema import validate_schema
from .rules import CalendarError


def publish_backup(path):
    path=Path(path)
    name=path.name+'.before-v2-'+datetime.now().strftime('%Y%m%d-%H%M%S')+'-'+uuid4().hex
    target=path.with_name(name+'.sqlite3');temporary=path.with_name(name+'.partial')
    # Caller holds BEGIN IMMEDIATE on another connection: no concurrent writer
    # can enter between this committed snapshot and the schema update.
    with temporary.open('xb'):pass
    try:
        with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True,timeout=1)) as source:
            with closing(sqlite3.connect(temporary)) as destination:source.backup(destination)
        with closing(sqlite3.connect(temporary)) as checked:
            if checked.execute('PRAGMA integrity_check').fetchall()!=[('ok',)] or checked.execute('PRAGMA foreign_key_check').fetchone():
                raise CalendarError('달력 전환 전 백업을 검증하지 못했습니다. 기존 자료는 전환하지 않았습니다.')
            if validate_schema(checked,allow_legacy=True)!=1:raise CalendarError('전환 전 백업 형식이 다릅니다.')
        with temporary.open('r+b') as stream:
            digest=hashlib.file_digest(stream,'sha256').hexdigest();os.fsync(stream.fileno())
        os.replace(temporary,target)
        metadata=target.with_suffix('.json')
        with metadata.open('x',encoding='utf-8') as stream:
            json.dump(dict(type='calendar-before-format2',format=1,sha256=digest,bytes=target.stat().st_size),stream)
            stream.flush();os.fsync(stream.fileno())
        return target
    finally:
        if temporary.exists():temporary.unlink()


def apply_upgrade(c):
    c.execute("ALTER TABLE versions ADD COLUMN color_key TEXT NOT NULL DEFAULT 'blue' CHECK(color_key IN ('yellow','pink','blue','green','purple','orange','gray'))")
    c.execute('PRAGMA user_version=2')
    validate_schema(c)


def upgrade(c,path):
    if validate_schema(c,allow_legacy=True)!=1:return None
    backup=publish_backup(path)  # Failure never authorizes a schema change.
    apply_upgrade(c)
    return backup
