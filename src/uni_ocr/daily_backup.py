"""Local, checked DB+settings snapshots. No GUI, default paths or business DB discovery."""
from contextlib import contextmanager,closing
from datetime import date,datetime,timedelta
import hashlib,json,os,re,shutil,sqlite3,tempfile,zipfile
from pathlib import Path
from uuid import uuid4
import _uni_data_library
from uni_data.sqlite import connect
from uni_data.shipping_store import _check_database


class BackupError(Exception):pass
class Cancelled(BackupError):pass
NAMES={'manifest.json','database.sqlite3','settings.ini'}
PATTERN=re.compile(r'^\d{4}-\d{2}-\d{2}(?:-retry-[0-9a-f]{8})?\.uni-backup\.zip$')
PATTERNS={'daily':PATTERN,
    'manual':re.compile(r'^manual-\d{8}T\d{6}-[0-9a-f]{32}\.uni-backup\.zip$'),
    'before-restore':re.compile(r'^before-restore-[0-9a-f]{32}\.uni-backup\.zip$')}


def digest(path):
    with Path(path).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def workspace_id(path):return hashlib.sha256(str(Path(path).resolve()).casefold().encode()).hexdigest()


def cancelled(stop):
    if stop is not None and stop.is_set():raise Cancelled('백업을 중지했습니다. 이전 정상 백업과 현재 자료는 유지됩니다.')


def durable_json(path,value):
    partial=Path(path).with_name(Path(path).name+'.'+uuid4().hex+'.partial')
    try:
        with partial.open('x',encoding='utf-8') as f:
            json.dump(value,f,ensure_ascii=False);f.flush();os.fsync(f.fileno())
        os.replace(partial,path)
    finally:
        if partial.exists():partial.unlink()


def validate_database(path,*,stop=None):
    """Includes embedded proof/request files and history; no native image decoding."""
    with closing(connect(path,readonly=True)) as c:
        _check_database(c)
        from uni_data.pallets.schema import validate_data
        validate_data(c,stop=lambda:cancelled(stop))
        from uni_data.sales.schema import validate_data as validate_sales
        validate_sales(c,stop=lambda:cancelled(stop))
        from uni_data.kpp_movement.schema import validate_data as validate_movements
        validate_movements(c,stop=lambda:cancelled(stop))
        if c.execute('PRAGMA quick_check').fetchall()[0][0]!='ok' or c.execute('PRAGMA foreign_key_check').fetchone():
            raise BackupError('데이터베이스 무결성 검사를 통과하지 못했습니다.')
        tables={r[0] for r in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        for table,column,hash_column in (('proof_files','original','sha256'),('request_sources','original','sha256'),('request_pages','image','image_sha256')):
            if table not in tables:continue
            for row in c.execute(f'SELECT rowid,{hash_column} FROM {table}'):
                cancelled(stop)
                sha=hashlib.sha256()
                with c.blobopen(table,column,row[0],readonly=True) as blob:
                    while data:=blob.read(1024*1024):cancelled(stop);sha.update(data)
                if sha.hexdigest()!=row[1]:raise BackupError('백업에 보관된 원본 파일의 무결성을 확인하지 못했습니다.')


def _copy_stream(source,target,stop=None):
    with Path(target).open('xb') as output:
        while data:=source.read(1024*1024):
            cancelled(stop);output.write(data)
        output.flush();os.fsync(output.fileno())


def read_archive(path,destination,*,identity=None,stop=None):
    """Strict member list; never extract paths from ZIP names."""
    path=Path(path);destination=Path(destination)
    with zipfile.ZipFile(path) as z:
        entries=z.infolist()
        if len(entries)!=3 or {e.filename for e in entries}!=NAMES or any(e.compress_type!=zipfile.ZIP_STORED for e in entries):
            raise BackupError('이 프로그램의 완전한 백업 묶음이 아닙니다.')
        if z.getinfo('manifest.json').file_size>65536:raise BackupError('백업 설명 정보를 확인하지 못했습니다.')
        m=json.loads(z.read('manifest.json'))
        if (set(m)!={'version','workspace','day','created_at','purpose','settings_present','files'} or m['version']!=1
                or not re.fullmatch('[0-9a-f]{64}',m['workspace']) or type(m['settings_present']) is not bool
                or m['purpose'] not in PATTERNS or set(m['files'])!={'database.sqlite3','settings.ini'}):
            raise BackupError('백업 형식을 확인하지 못했습니다.')
        date.fromisoformat(m['day']);datetime.fromisoformat(m['created_at'])
        if identity is not None and m['workspace']!=identity:raise BackupError('다른 자료의 백업입니다.')
        for name in ('database.sqlite3','settings.ini'):
            entry=m['files'][name]
            if set(entry)!={'size','sha256'} or type(entry['size']) is not int or entry['size']<0 or not re.fullmatch('[0-9a-f]{64}',entry['sha256']):
                raise BackupError('백업 파일 정보를 확인하지 못했습니다.')
            if z.getinfo(name).file_size!=entry['size']:raise BackupError('백업 파일 크기가 맞지 않습니다.')
            with z.open(name) as stream:_copy_stream(stream,destination/name,stop)
            if digest(destination/name)!=entry['sha256']:raise BackupError('백업 파일이 손상되었습니다. 다른 정상 백업을 선택해 주세요.')
    validate_database(destination/'database.sqlite3',stop=stop)
    return m


def verify_archive(path,*,identity=None,stop=None):
    with tempfile.TemporaryDirectory(prefix='.verify-',dir=Path(path).parent) as folder:
        return read_archive(path,folder,identity=identity,stop=stop)


@contextmanager
def folder_lock(root):
    """OS lock releases even when the process dies; stale file is never a success marker."""
    with (root/'.backup.lock').open('a+b') as f:
        f.seek(0,2)
        if not f.tell():f.write(b'0');f.flush()
        f.seek(0)
        if os.name=='nt':
            import msvcrt
            try:msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
            except OSError as exc:raise BackupError('다른 백업 작업이 진행 중입니다. 잠시 후 다시 시도해 주세요.') from exc
        else:
            import fcntl
            try:fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
            except OSError as exc:raise BackupError('다른 백업 작업이 진행 중입니다.') from exc
        try:yield
        finally:
            if os.name=='nt':f.seek(0);msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK,1)
            else:fcntl.flock(f,fcntl.LOCK_UN)


class DailyBackups:
    def __init__(self,database,base,*,days=14,clock=None,free_space=None):
        self.database=Path(database).resolve();self.identity=workspace_id(self.database)
        self.base=Path(base).resolve();self.root=self.base/(self.database.stem+'-'+self.identity[:12])
        if type(days) is not int or days<1:raise BackupError('보관 일수는 1일 이상으로 입력해 주세요.')
        self.days=days;self.clock=clock or (lambda:datetime.now().astimezone())
        self.free_space=free_space or (lambda p:shutil.disk_usage(p).free)

    def listing(self,*,stop=None,purpose='daily'):
        if purpose not in PATTERNS:raise ValueError('Unknown backup purpose')
        result=[]
        if not self.root.exists():return result
        for path in sorted(self.root.iterdir(),reverse=True):
            if not PATTERNS[purpose].fullmatch(path.name) or path.is_symlink() or not path.is_file():continue
            cancelled(stop)
            try:
                m=verify_archive(path,identity=self.identity,stop=stop)
                if m['purpose']!=purpose:continue
                result.append({'path':str(path),'day':m['day'],'valid':True,'created_at':m['created_at'],'purpose':purpose})
            except Cancelled:raise
            except Exception:result.append({'path':str(path),'day':path.name[:10] if purpose=='daily' else '',
                                           'valid':False,'created_at':'','purpose':purpose})
        return sorted(result,key=lambda p:(p['created_at'] or p['day'],p['path']),reverse=True)

    def manual(self,settings=b'',*,settings_present=True,stop=None,progress=None):
        """Always publish a new checked point; never clean up or replace daily points."""
        self.root.mkdir(parents=True,exist_ok=True)
        with folder_lock(self.root):
            target=self.root/('manual-'+self.clock().strftime('%Y%m%dT%H%M%S')+'-'+uuid4().hex+'.uni-backup.zip')
            self._publish(target,settings,settings_present,purpose='manual',stop=stop,progress=progress)
            points=self.listing(stop=stop,purpose='manual')
            if not any(p['path']==str(target) and p['valid'] for p in points):
                raise BackupError('방금 만든 백업의 무결성을 다시 확인하지 못했습니다. 정상 백업으로 표시하지 않습니다. 현재 자료와 이전 백업은 유지됩니다.')
            return {'path':str(target),'created':True,'points':points,'cleanup_error':''}

    def _snapshot(self,target,*,stop=None,progress=None):
        cancelled(stop)
        with closing(connect(self.database,readonly=True)) as source,closing(connect(target)) as output:
            source.execute('BEGIN');source.execute('SELECT COUNT(*) FROM sqlite_master').fetchone()
            def step(status,remaining,total):
                cancelled(stop)
                if progress:progress(remaining,total)
            source.backup(output,pages=64,progress=step,sleep=.01)
        validate_database(target,stop=stop)

    def _publish(self,target,settings,settings_present,*,purpose,stop=None,progress=None):
        self.root.mkdir(parents=True,exist_ok=True)
        with closing(connect(self.database,readonly=True)) as source:
            size=source.execute('PRAGMA page_count').fetchone()[0]*source.execute('PRAGMA page_size').fetchone()[0]
        if self.free_space(self.root)<3*size+3*len(settings)+1024*1024:
            raise BackupError('백업 공간이 부족합니다. 여유 공간을 확보하거나 백업 위치를 바꾼 뒤 다시 시도해 주세요.')
        with tempfile.TemporaryDirectory(prefix='.snapshot-',dir=self.root) as folder:
            stage=Path(folder);self._snapshot(stage/'database.sqlite3',stop=stop,progress=progress)
            with (stage/'settings.ini').open('xb') as f:f.write(settings);f.flush();os.fsync(f.fileno())
            now=self.clock();m={'version':1,'workspace':self.identity,'day':now.date().isoformat(),
                'created_at':now.isoformat(),'purpose':purpose,'settings_present':settings_present,'files':{
                    name:{'size':(stage/name).stat().st_size,'sha256':digest(stage/name)} for name in ('database.sqlite3','settings.ini')}}
            partial=self.root/('.'+uuid4().hex+'.partial')
            try:
                with zipfile.ZipFile(partial,'x',compression=zipfile.ZIP_STORED) as z:
                    z.writestr('manifest.json',json.dumps(m,ensure_ascii=False))
                    for name in ('database.sqlite3','settings.ini'):
                        with (stage/name).open('rb') as source,z.open(name,'w',force_zip64=True) as output:
                            while data:=source.read(1024*1024):cancelled(stop);output.write(data)
                with partial.open('r+b') as f:os.fsync(f.fileno())
                verify_archive(partial,identity=self.identity,stop=stop);cancelled(stop)
                os.rename(partial,target)
            finally:
                if partial.exists():partial.unlink()
        return target

    def daily(self,settings=b'',*,settings_present=True,stop=None,progress=None):
        self.root.mkdir(parents=True,exist_ok=True)
        with folder_lock(self.root):
            today=self.clock().date().isoformat();points=self.listing(stop=stop)
            existing=next((p for p in points if p['valid'] and p['day']==today),None)
            target=Path(existing['path']) if existing else self.root/(today+'.uni-backup.zip')
            if not existing:
                if target.exists():target=self.root/(today+'-retry-'+uuid4().hex[:8]+'.uni-backup.zip')
                self._publish(target,settings,settings_present,purpose='daily',stop=stop,progress=progress)
                points=self.listing(stop=stop)
            cleanup_error=''
            cutoff=(date.min if self.days>=self.clock().date().toordinal() else self.clock().date()-timedelta(days=self.days-1)).isoformat()
            # Newest verified point is never a deletion target. Invalid or foreign files stay untouched.
            for point in points:
                path=Path(point['path'])
                if not point['valid'] or point['day']>=cutoff or path==target:continue
                try:
                    cancelled(stop)
                    if not target.is_file() or path.resolve().parent!=self.root.resolve():break
                    path.unlink()
                except Cancelled:raise
                except OSError:cleanup_error='백업은 완료했지만 일부 오래된 백업을 정리하지 못했습니다.'
            return {'path':str(target),'created':not bool(existing),'points':self.listing(stop=stop),'cleanup_error':cleanup_error}


def journal_folder(database):
    path=Path(database).resolve()
    return path.parent/('.uni-restore-'+workspace_id(path)[:16])


def remove_journal(folder,database):
    """Only delete our exact, resolved recovery directory under the chosen DB folder."""
    expected=journal_folder(database)
    if folder.is_symlink() or folder.resolve()!=expected.resolve() or folder.resolve().parent!=Path(database).resolve().parent:
        raise BackupError('복원 임시 보관 위치를 확인하지 못했습니다.')
    shutil.rmtree(folder)


def commit_journal(journal,database):
    # Atomic directory rename is the commit point. Interrupted cleanup cannot
    # leave an active journal whose old payload was already partly deleted.
    completed=journal.with_name(journal.name+'-committed-'+uuid4().hex)
    if journal.resolve().parent!=Path(database).resolve().parent or journal.is_symlink():
        raise BackupError('복원 임시 보관 위치를 확인하지 못했습니다.')
    os.rename(journal,completed)
    try:
        if completed.resolve().parent==Path(database).resolve().parent and not completed.is_symlink():shutil.rmtree(completed)
    except OSError:pass  # A harmless committed staging folder; public recovery ZIP stays intact.


def recover_pending(database,settings):
    """Called before DB open. An unfinished pair replacement always rolls back as a pair."""
    database=Path(database).resolve();settings=Path(settings).resolve();journal=journal_folder(database)
    if not journal.exists():return False
    if journal.is_symlink() or journal.resolve().parent!=database.parent:raise BackupError('복원 보관 위치를 확인하지 못했습니다. 기존 자료는 열지 않았습니다.')
    m=json.loads((journal/'journal.json').read_text(encoding='utf-8'))
    if set(m)!={'version','database','settings','old_settings_present','files'} or m['version']!=1 or m['database']!=str(database) or m['settings']!=str(settings):
        raise BackupError('중단된 복원 정보를 확인하지 못했습니다. 현재 자료를 열지 않았습니다. 복원 전 보관본을 확인해 주세요.')
    for name in ('database.sqlite3','settings.ini'):
        if digest(journal/name)!=m['files'][name]:raise BackupError('복원 전 보관본이 손상되어 자동 복구를 중지했습니다.')
    validate_database(journal/'database.sqlite3')
    for name,target in (('database.sqlite3',database),('settings.ini',settings)):
        target.parent.mkdir(parents=True,exist_ok=True)
        temporary=target.with_name(target.name+'.'+uuid4().hex+'.restore')
        try:
            with (journal/name).open('rb') as stream:_copy_stream(stream,temporary)
            os.replace(temporary,target)
        finally:
            if temporary.exists():temporary.unlink()
    if not m['old_settings_present'] and settings.exists():settings.unlink()
    commit_journal(journal,database)
    return True


def restore_pair(database,settings,archive,*,transform_settings=None,checkpoint=lambda stage:None):
    """All live connections/settings writers must be closed by the caller first."""
    database=Path(database).resolve();settings=Path(settings).resolve();journal=journal_folder(database)
    recover_pending(database,settings)
    for suffix in ('-wal','-journal'):
        sidecar=database.with_name(database.name+suffix)
        if sidecar.exists() and sidecar.stat().st_size:
            raise BackupError('자료 파일에 사용 중이거나 정리되지 않은 변경 기록이 있습니다. 다른 연결을 닫고 정상 종료한 뒤 다시 복원해 주세요. 현재 자료는 변경하지 않았습니다.')
    with tempfile.TemporaryDirectory(prefix='.restore-',dir=database.parent) as folder:
        stage=Path(folder);read_archive(archive,stage,identity=workspace_id(database))
        from uni_data.reference_restore import prepare_legacy_reference_restore
        prepare_legacy_reference_restore(stage/'database.sqlite3', database)
        if transform_settings:transform_settings(stage/'settings.ini')
        service=DailyBackups(database,database.parent/'복원 전 보관')
        service.root.mkdir(parents=True,exist_ok=True)
        recovery=service.root/('before-restore-'+uuid4().hex+'.uni-backup.zip')
        old_present=settings.exists();old=settings.read_bytes() if old_present else b''
        with folder_lock(service.root):service._publish(recovery,old,old_present,purpose='before-restore')
        journal.mkdir()
        try:
            # Writers are closed here. Keep the exact original bytes for rollback,
            # in addition to the public SQLite-API recovery snapshot.
            with database.open('rb') as stream:_copy_stream(stream,journal/'database.sqlite3')
            with (journal/'settings.ini').open('xb') as stream:stream.write(old);stream.flush();os.fsync(stream.fileno())
            validate_database(journal/'database.sqlite3')
            durable_json(journal/'journal.json',{'version':1,'database':str(database),'settings':str(settings),
                'old_settings_present':old_present,'files':{name:digest(journal/name) for name in ('database.sqlite3','settings.ini')}})
            checkpoint('prepared')
            for name,target in (('database.sqlite3',database),('settings.ini',settings)):
                target.parent.mkdir(parents=True,exist_ok=True)
                replacement=target.with_name(target.name+'.'+uuid4().hex+'.restore')
                try:
                    with (stage/name).open('rb') as stream:_copy_stream(stream,replacement)
                    os.replace(replacement,target)
                finally:
                    if replacement.exists():replacement.unlink()
                checkpoint(name)
            validate_database(database)
            if digest(database)!=digest(stage/'database.sqlite3') or digest(settings)!=digest(stage/'settings.ini'):
                raise BackupError('복원 결과가 선택한 백업과 다릅니다.')
            checkpoint('validated')
            commit_journal(journal,database)
            return recovery
        except Exception:
            if (journal/'journal.json').exists():recover_pending(database,settings)
            elif journal.exists():remove_journal(journal,database)
            raise
