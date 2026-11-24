"""Strict new archive boundary. Paths in a manifest never choose restore targets."""
from contextlib import closing
from datetime import date, datetime
import hashlib
import json
from pathlib import Path
import sqlite3
import zipfile

from daily_backup import BackupError, cancelled, digest, _copy_stream, validate_database

ROLES = ('shipping', 'journal', 'calendar', 'settings')
NAMES = dict(shipping='shipping.sqlite3', journal='journal.sqlite3',
             calendar='calendar.sqlite3', settings='settings.ini')
DRAFT_ROLES=('shipping_drafts','journal_drafts','calendar_drafts')
FULL_ROLES=ROLES+DRAFT_ROLES
NAMES.update({r:r+'.sqlite3' for r in DRAFT_ROLES})

def expanded(paths):
    from uni_data.drafts import draft_path
    values=targets(*(paths[k] for k in ROLES))
    values.update({k+'_drafts':draft_path(paths[k],k) for k in ROLES[:3]})
    if len({str(p.resolve()).casefold() for p in values.values()})!=len(values) or any(p.is_symlink() or p.parent.is_symlink() for p in values.values()):
        raise BackupError('서로 겹치거나 연결된 임시 보관 경로는 백업·복원할 수 없습니다.')
    return values

def archive_roles(version):
    if type(version) is not int or version not in (1,2):raise BackupError('지원하는 전체 백업 형식이 아닙니다.')
    return ROLES if version==1 else FULL_ROLES


def targets(shipping, journal, calendar, settings):
    values = dict(zip(ROLES, map(lambda p: Path(p).absolute(), (shipping, journal, calendar, settings))))
    if len({str(p.resolve()).casefold() for p in values.values()}) != 4:
        raise BackupError('서로 다른 모듈의 저장 위치가 겹칩니다. 백업하지 않았습니다.')
    for path in values.values():
        if path.is_symlink():
            raise BackupError('연결된 파일 경로는 백업·복원 대상으로 사용할 수 없습니다.')
    return values


def identity(paths):
    return hashlib.sha256(json.dumps({k: str(paths[k].resolve()).casefold() for k in ROLES},
                                     sort_keys=True).encode()).hexdigest()


def connection(path, *, readonly=False):
    if readonly:
        return sqlite3.connect(Path(path).resolve().as_uri() + '?mode=ro', uri=True, timeout=1)
    return sqlite3.connect(path, timeout=1)


def validate(path, role, stop=None):
    if role in DRAFT_ROLES:
        from uni_data.drafts import validate_file,DraftError
        try:validate_file(path,role=role.removesuffix('_drafts'))
        except (DraftError,sqlite3.Error,OSError) as exc:raise BackupError('임시 작성 보관 파일을 확인하지 못했습니다.') from exc
        return
    if role == 'settings':
        return  # Raw INI bytes are preserved; QSettings validation is done before replacement.
    if role == 'shipping':
        validate_database(path, stop=stop)
        return
    with closing(connection(path, readonly=True)) as c:
        if c.execute('PRAGMA quick_check').fetchall() != [('ok',)] or c.execute('PRAGMA foreign_key_check').fetchone():
            raise BackupError('보관 자료의 무결성을 확인하지 못했습니다.')
        if role == 'calendar':
            from work_calendar.schema import validate_schema
            from work_calendar.rules import CalendarError
            try:validate_schema(c,allow_legacy=True)
            except CalendarError as exc:raise BackupError(str(exc)) from None
            return
        else:
            from work_journal.store import APPLICATION_ID, FORMAT
            expected = dict(todos=('id','text','done','created_at','updated_at'),
                            entries=('id','day','text','created_at','updated_at'))
        names = {r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")}
        if (c.execute('PRAGMA application_id').fetchone()[0] != APPLICATION_ID
                or c.execute('PRAGMA user_version').fetchone()[0] != FORMAT or names != set(expected)):
            raise BackupError('모듈 자료의 종류 또는 저장 형식이 맞지 않습니다.')
        for table, cols in expected.items():
            if tuple(r[1] for r in c.execute('PRAGMA table_info('+table+')')) != tuple(cols):
                raise BackupError('모듈 자료 구조를 확인하지 못했습니다.')


def read_archive(archive, destination, *, expected_identity=None, stop=None):
    """Only fixed members are copied; no extract/extractall, no manifest paths."""
    destination = Path(destination)
    with zipfile.ZipFile(archive) as z:
        entries = z.infolist()
        if len(entries) != len({e.filename for e in entries}) or 'manifest.json' not in z.namelist():
            raise BackupError('완전한 업무돌이 백업 묶음이 아닙니다.')
        if z.getinfo('manifest.json').file_size > 65536:
            raise BackupError('백업 설명 정보를 확인하지 못했습니다.')
        m = json.loads(z.read('manifest.json'))
        roles=archive_roles(m.get('version'))
        if (set(m) != {'type','version','workspace','day','created_at','purpose','files'}
                or m['type'] != 'workdori-workspace'
                or m['purpose'] not in ('daily','manual','before-restore')
                or set(m['files']) != set(roles)
                or not isinstance(m['workspace'],str) or len(m['workspace']) != 64
                or any(ch not in '0123456789abcdef' for ch in m['workspace'])):
            raise BackupError('지원하는 전체 백업 형식이 아닙니다.')
        date.fromisoformat(m['day']); datetime.fromisoformat(m['created_at'])
        if expected_identity is not None and m['workspace'] != expected_identity:
            raise BackupError('다른 업무 자료의 백업입니다. 현재 자료를 변경하지 않았습니다.')
        members = {'manifest.json'}
        for role in roles:
            entry = m['files'][role]
            if entry is None:
                if role == 'shipping':
                    raise BackupError('출고 자료가 없는 전체 백업입니다.')
                continue
            if (not isinstance(entry, dict) or set(entry) != {'size','sha256'}
                    or type(entry['size']) is not int or entry['size'] < 0
                    or not isinstance(entry['sha256'], str) or len(entry['sha256']) != 64
                    or any(ch not in '0123456789abcdef' for ch in entry['sha256'])):
                raise BackupError('백업 파일 정보를 확인하지 못했습니다.')
            members.add(NAMES[role])
        if set(z.namelist()) != members or any(e.compress_type != zipfile.ZIP_STORED or e.flag_bits & 1 for e in entries):
            raise BackupError('백업에 예상하지 않은 파일이 있습니다.')
        for role in roles:
            entry = m['files'][role]
            if entry is None:
                continue
            name = NAMES[role]; cancelled(stop)
            if z.getinfo(name).file_size != entry['size']:
                raise BackupError('백업 파일 크기가 맞지 않습니다.')
            with z.open(name) as stream:
                _copy_stream(stream, destination/name, stop)
            if digest(destination/name) != entry['sha256']:
                raise BackupError('백업 파일이 손상되어 복원하지 않았습니다.')
            validate(destination/name, role, stop)
    return m
