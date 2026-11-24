"""Safe SQLite snapshots, atomic publication, checked retention; no default DB discovery."""
from contextlib import ExitStack, closing
from datetime import datetime, timedelta, date
import json
import os
from pathlib import Path
import shutil
import tempfile
from uuid import uuid4
import zipfile

from daily_backup import BackupError, Cancelled, cancelled, digest, folder_lock, _copy_stream
from .format import FULL_ROLES as ROLES, NAMES, identity, connection, read_archive, validate,expanded


class WorkspaceBackups:
    def __init__(self, paths, base, *, days=14, clock=None, free_space=None):
        self.paths = expanded(paths); self.identity = identity(paths)
        self.root = Path(base).resolve()/('업무돌이-'+self.identity[:12])
        if type(days) is not int or days < 1:
            raise BackupError('보관 일수는 1일 이상으로 입력해 주세요.')
        self.days = days; self.clock = clock or (lambda: datetime.now().astimezone())
        self.free_space = free_space or (lambda p: shutil.disk_usage(p).free)

    def verify(self, archive, *, stop=None):
        with tempfile.TemporaryDirectory(prefix='.verify-', dir=self.root) as folder:
            m=read_archive(archive, folder, expected_identity=self.identity, stop=stop)
            from uni_data.drafts import validate_file
            for role in ROLES[4:]:
                if m['files'].get(role) is not None:validate_file(Path(folder)/NAMES[role],owner=self.paths[role.removesuffix('_drafts')],role=role.removesuffix('_drafts'))
            return m

    def listing(self, *, stop=None):
        points = []
        if not self.root.exists():
            return points
        for p in sorted(self.root.glob('*.workdori-backup.zip'), reverse=True):
            if p.is_symlink() or not p.is_file():
                continue
            cancelled(stop)
            try:
                m = self.verify(p, stop=stop)
                points.append(dict(path=str(p), valid=True, created_at=m['created_at'], day=m['day'],
                                   purpose=m['purpose'], files=m['files'], legacy=False))
            except Cancelled:
                raise
            except Exception as exc:
                reason=str(exc) if isinstance(exc,BackupError) else '백업 파일이 손상되었거나 불완전합니다.'
                points.append(dict(path=str(p), valid=False, created_at='', day='', purpose='', files={}, legacy=False,reason=reason))
        return sorted(points, key=lambda p: (p['created_at'], p['path']), reverse=True)

    def _capture(self, stage, settings, settings_present, *, stop=None):
        """Reserve all writers before copying; GUI blocks input only through this phase.

        All module jobs are idle before the controller enters this boundary. Independent
        external writers are also excluded by BEGIN IMMEDIATE. No journal mode changes.
        """
        present = {role: self.paths[role].exists() for role in ROLES}
        if not present['shipping']:
            raise BackupError('출고 자료를 찾지 못해 백업하지 않았습니다.')
        with ExitStack() as stack:
            readers = {}
            for role in (k for k in ROLES if k!='settings'):
                if not present[role]:
                    continue
                path = self.paths[role]
                if path.is_symlink():
                    raise BackupError('연결된 파일은 백업하지 않습니다.')
                lock = stack.enter_context(closing(connection(path)))
                lock.execute('BEGIN IMMEDIATE')
                readers[role] = stack.enter_context(closing(connection(path, readonly=True)))
            for role, source in readers.items():
                cancelled(stop)
                with closing(connection(stage/NAMES[role])) as output:
                    source.backup(output, pages=128, sleep=.01,
                                  progress=lambda *_: cancelled(stop))
        if settings_present:
            with (stage/NAMES['settings']).open('xb') as stream:
                stream.write(settings); stream.flush(); os.fsync(stream.fileno())
        present['settings'] = settings_present
        return present

    def create(self, settings=b'', *, settings_present=True, purpose='daily', stop=None,
               captured=lambda: None, begin_capture=lambda: None, checkpoint=lambda _: None):
        if purpose not in ('daily','manual','before-restore'):
            raise ValueError('Unknown backup purpose')
        self.root.mkdir(parents=True, exist_ok=True)
        with folder_lock(self.root):
            now = self.clock(); today = now.date().isoformat()
            # Do not accept an earlier partial-scope point after a module was first created.
            coverage = {k: self.paths[k].exists() for k in ROLES}
            coverage['settings'] = settings_present
            if purpose == 'daily':
                previous = next((p for p in self.listing(stop=stop) if p['valid'] and p['purpose']=='daily'
                                 and p['day']==today and {k:p['files'].get(k) is not None for k in ROLES}==coverage), None)
                if previous:
                    captured()
                    return dict(path=previous['path'], created=False, points=self.listing(stop=stop), cleanup_error='')
            size = sum(p.stat().st_size for p in self.paths.values() if p.exists())
            size += sum(p.with_name(p.name+'-wal').stat().st_size for k,p in self.paths.items()
                        if k!='settings' and p.with_name(p.name+'-wal').exists())
            if self.free_space(self.root) < 3*size + 3*len(settings) + 1024*1024:
                raise BackupError('백업 공간이 부족합니다. 다른 폴더를 선택하거나 여유 공간을 확보해 주세요.')
            target = self.root/(purpose+'-'+now.strftime('%Y%m%dT%H%M%S')+'-'+uuid4().hex+'.workdori-backup.zip')
            with tempfile.TemporaryDirectory(prefix='.snapshot-', dir=self.root) as folder:
                stage = Path(folder)
                fresh = begin_capture()
                if fresh is not None:
                    settings,settings_present=fresh
                present = self._capture(stage, settings, settings_present, stop=stop)
                captured(); checkpoint('captured')
                for role in ROLES:
                    if present[role]:
                        validate(stage/NAMES[role], role, stop)
                        if role.endswith('_drafts'):
                            from uni_data.drafts import validate_file
                            validate_file(stage/NAMES[role],owner=self.paths[role.removesuffix('_drafts')],role=role.removesuffix('_drafts'))
                m = dict(type='workdori-workspace', version=2, workspace=self.identity, day=today,
                         created_at=now.isoformat(), purpose=purpose, files={role:
                         dict(size=(stage/NAMES[role]).stat().st_size, sha256=digest(stage/NAMES[role]))
                         if present[role] else None for role in ROLES})
                partial = self.root/('.'+uuid4().hex+'.partial')
                try:
                    with zipfile.ZipFile(partial, 'x', compression=zipfile.ZIP_STORED) as z:
                        z.writestr('manifest.json', json.dumps(m, ensure_ascii=False))
                        for role in ROLES:
                            if present[role]:
                                with (stage/NAMES[role]).open('rb') as src,z.open(NAMES[role], 'w', force_zip64=True) as dst:
                                    while chunk := src.read(1024*1024):
                                        cancelled(stop); dst.write(chunk)
                    with partial.open('r+b') as f:
                        os.fsync(f.fileno())
                    self.verify(partial, stop=stop); cancelled(stop); checkpoint('verified')
                    os.rename(partial, target)
                finally:
                    if partial.exists():
                        partial.unlink()
            cleanup_error = ''
            if purpose == 'daily':
                cutoff = date.min if self.days >= now.date().toordinal() else now.date()-timedelta(days=self.days-1)
                self.verify(target, stop=stop)
                verified_stat=target.stat()
                for point in self.listing(stop=stop):
                    p = Path(point['path'])
                    if (not point['valid'] or point['purpose']!='daily' or point['day']>=cutoff.isoformat()
                            or p==target or p.resolve().parent!=self.root or p.is_symlink()):
                        continue
                    cancelled(stop)
                    try:
                        # A valid new public point must still exist before removing any old one.
                        current=target.stat()
                        if (current.st_size,current.st_mtime_ns)!=(verified_stat.st_size,verified_stat.st_mtime_ns):
                            raise BackupError('새 백업 파일이 변경되어 이전 백업 정리를 중지했습니다.')
                        p.unlink()
                    except OSError:
                        cleanup_error = '백업은 완료했지만 일부 오래된 백업은 정리하지 못했습니다.'
            return dict(path=str(target), created=True, points=self.listing(stop=stop), cleanup_error=cleanup_error)
