from pathlib import Path
from contextlib import closing
import json
import shutil
import zipfile
from threading import Event

import pytest
from daily_backup import Cancelled, DailyBackups, digest
from workspace_backup.service import WorkspaceBackups


def make(paths, tmp_path):
    service=WorkspaceBackups(paths,tmp_path/'backups')
    return service,Path(service.create(paths['settings'].read_bytes(),purpose='manual')['path'])


def state(paths):
    return {k:digest(p) if p.exists() else None for k,p in paths.items()}


def test_selected_file_outside_listing_is_checked_without_changing_current_data(paths,tmp_path):
    from workspace_backup.inspection import inspect_archive
    service,source=make(paths,tmp_path)
    selected=tmp_path/'selected.zip';shutil.copyfile(source,selected)
    before=state(paths);original=digest(source)
    point=inspect_archive(paths,selected)
    assert point['valid'] and not point['legacy'] and point['path']==str(selected)
    assert point['files']['journal'] and point['files']['calendar'] and point['verified_at']
    assert state(paths)==before and digest(source)==original and digest(selected)==original
    assert len(service.listing())==1


@pytest.mark.parametrize('fault',['corrupt','hash','foreign','future','future-db','wrong-db','missing'])
def test_selected_invalid_archive_is_visible_but_never_authorized(paths,tmp_path,fault):
    from workspace_backup.inspection import inspect_archive
    _,source=make(paths,tmp_path)
    with zipfile.ZipFile(source) as z:members={n:z.read(n) for n in z.namelist()}
    m=json.loads(members['manifest.json'])
    if fault=='hash':members['calendar.sqlite3']+=b'x'
    if fault=='foreign':m['workspace']='0'*64
    if fault=='future':m['version']=999
    if fault=='future-db':
        import sqlite3
        from hashlib import sha256
        database=tmp_path/'future.sqlite3';database.write_bytes(members['calendar.sqlite3'])
        with closing(sqlite3.connect(database)) as c:c.execute('PRAGMA user_version=99');c.commit()
        members['calendar.sqlite3']=database.read_bytes()
        m['files']['calendar']={'size':len(members['calendar.sqlite3']),'sha256':sha256(members['calendar.sqlite3']).hexdigest()}
    if fault=='wrong-db':
        from hashlib import sha256
        members['calendar.sqlite3']=members['journal.sqlite3']
        m['files']['calendar']={'size':len(members['calendar.sqlite3']),'sha256':sha256(members['calendar.sqlite3']).hexdigest()}
    if fault=='missing':del members['journal.sqlite3']
    members['manifest.json']=json.dumps(m).encode()
    selected=tmp_path/'selected.zip'
    with zipfile.ZipFile(selected,'w') as z:
        for name,value in members.items():z.writestr(name,value)
    if fault=='corrupt':selected.write_bytes(b'not a zip')
    before=state(paths);point=inspect_archive(paths,selected)
    assert not point['valid'] and point['reason'] and point['files']=={}
    assert not point['created_at'] and state(paths)==before


def test_legacy_reinspection_keeps_original_reader_and_scope(paths,tmp_path):
    from workspace_backup.inspection import inspect_archive
    old=DailyBackups(paths['shipping'],tmp_path/'legacy').manual(paths['settings'].read_bytes())['path']
    before=state(paths)
    point=inspect_archive(paths,old,legacy=True)
    assert point['valid'] and point['legacy'] and set(point['files'])=={'shipping','settings'}
    assert not inspect_archive(paths,old)['valid']  # No fallback from a failed full parser.
    assert state(paths)==before


def test_verification_write_failure_and_cancellation_preserve_all_files(paths,tmp_path,monkeypatch):
    import workspace_backup.inspection as inspection
    _,source=make(paths,tmp_path);before=state(paths)
    def fail(*_,**__):raise OSError('synthetic verification write failure')
    monkeypatch.setattr(inspection,'read_archive',fail)
    point=inspection.inspect_archive(paths,source)
    assert not point['valid'] and 'synthetic' not in point['reason'] and state(paths)==before
    stop=Event();stop.set()
    with pytest.raises(Cancelled):inspection.inspect_archive(paths,source,stop=stop)
    assert state(paths)==before and not list(tmp_path.glob('.inspect-*'))


def test_archive_write_failure_keeps_previous_point_and_allows_retry(paths,tmp_path,monkeypatch):
    service,source=make(paths,tmp_path);before=state(paths)
    original=zipfile.ZipFile.open
    def fail(self,name,mode='r',*args,**kwargs):
        if name=='journal.sqlite3' and mode=='w':raise OSError('synthetic disk write failure')
        return original(self,name,mode,*args,**kwargs)
    with monkeypatch.context() as patch:
        patch.setattr(zipfile.ZipFile,'open',fail)
        with pytest.raises(OSError):service.create(paths['settings'].read_bytes(),purpose='manual')
    assert state(paths)==before and source.exists() and service.verify(source)
    assert len(service.listing())==1 and not list(service.root.glob('*.partial'))
    assert service.create(paths['settings'].read_bytes(),purpose='manual')['created']


def test_failed_rollback_keeps_undo_until_next_safe_recovery(paths,tmp_path,monkeypatch):
    import workspace_backup.restore as recovery
    service,source=make(paths,tmp_path)
    import sqlite3
    with closing(sqlite3.connect(paths['shipping'])) as c:
        c.execute("UPDATE shipments SET customer='합성 변경'");c.commit()
    before=state(paths);original=recovery._install;calls=[0]
    def fail(src,dst):
        calls[0]+=1
        if calls[0] in (2,3):raise OSError('synthetic forward and rollback failure')
        return original(src,dst)
    with monkeypatch.context() as patch:
        patch.setattr(recovery,'_install',fail)
        with pytest.raises(OSError):recovery.restore(paths,source)
    assert recovery.journal_path(paths).exists() and source.exists()
    assert recovery.recover_pending(paths)
    assert state(paths)==before and not recovery.journal_path(paths).exists()
