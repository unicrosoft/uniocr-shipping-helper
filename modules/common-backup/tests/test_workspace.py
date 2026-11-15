from datetime import datetime, timedelta, timezone
from contextlib import closing
from pathlib import Path
import json
import os
import sqlite3
from threading import Event
import zipfile

import pytest
from daily_backup import DailyBackups, BackupError, Cancelled, digest, verify_archive
from workspace_backup.format import connection, ROLES, NAMES, read_archive, targets
from workspace_backup.service import WorkspaceBackups
from workspace_backup.restore import restore, recover_pending, journal_path


def dumps(paths):
    result={}
    for role,path in paths.items():
        if role=='settings':result[role]=path.read_bytes() if path.exists() else None
        elif path.exists():
            with closing(connection(path,readonly=True)) as c:result[role]='\n'.join(c.iterdump())
        else:result[role]=None
    return result


def change(paths):
    with closing(connection(paths['shipping'])) as c:
        c.execute("UPDATE shipments SET customer='수정 합성'");c.commit()
    with closing(connection(paths['journal'])) as c:
        c.execute("UPDATE todos SET text='수정 할 일'");c.commit()
    with closing(connection(paths['calendar'])) as c:
        c.execute("UPDATE versions SET title='수정 일정'");c.commit()
    paths['settings'].write_bytes(b'[synthetic]\nvalue=after\n')


def create(service,paths,**kwargs):
    return service.create(paths['settings'].read_bytes() if paths['settings'].exists() else b'',
                          settings_present=paths['settings'].exists(),**kwargs)


def test_full_restore_and_return_to_before_restore(paths,tmp_path):
    before=dumps(paths);service=WorkspaceBackups(paths,tmp_path/'backups')
    point=create(service,paths,purpose='manual');assert service.verify(point['path'])['files']['calendar']
    change(paths);changed=dumps(paths)
    recovery=restore(paths,point['path'])
    now=dumps(paths)
    assert all(now[k]==before[k] for k in ROLES[:3])
    assert b'before' in now['settings']
    restore(paths,recovery)
    now=dumps(paths)
    assert all(now[k]==changed[k] for k in ROLES[:3]) and b'after' in now['settings']
    assert not journal_path(paths).exists()


def test_daily_restart_coverage_new_day_and_retention(paths,tmp_path):
    today=[datetime(2026,11,13,8,30,tzinfo=timezone.utc)]
    service=WorkspaceBackups(paths,tmp_path/'backup',days=2,clock=lambda:today[0])
    first=create(service,paths);assert first['created']
    assert not create(WorkspaceBackups(paths,tmp_path/'backup',clock=lambda:today[0]),paths)['created']
    manual=create(service,paths,purpose='manual')['path']
    for n in range(1,4):today[0]+=timedelta(days=1);create(service,paths)
    listing=service.listing();assert len([p for p in listing if p['purpose']=='daily'])==2
    assert Path(manual).exists() and all(p['valid'] for p in listing)


def test_missing_module_does_not_create_or_erase_current_module(paths,tmp_path):
    paths['calendar'].unlink();service=WorkspaceBackups(paths,tmp_path/'backup')
    point=create(service,paths);assert not paths['calendar'].exists()
    assert service.verify(point['path'])['files']['calendar'] is None
    from work_calendar.store import CalendarStore
    from work_calendar.rules import Event
    c=CalendarStore(paths['calendar']);c.add(Event('새 달력','2026-11-13'));c.close()
    second=create(service,paths);assert second['created']
    old=dumps(paths)['calendar'];restore(paths,point['path'])
    assert dumps(paths)['calendar']==old


@pytest.mark.parametrize('step',['prepared','shipping','journal','calendar','settings','validated'])
def test_replacement_failure_rolls_back_all_files(paths,tmp_path,step):
    service=WorkspaceBackups(paths,tmp_path/'backup');point=create(service,paths)
    change(paths);before={k:digest(p) for k,p in paths.items()}
    def checkpoint(value):
        if value==step:raise RuntimeError('injected failure')
    with pytest.raises(RuntimeError):restore(paths,point['path'],checkpoint=checkpoint)
    assert before=={k:digest(p) for k,p in paths.items()}
    assert not journal_path(paths).exists()


def test_missing_before_state_is_restored_and_undo_journal_retains_absence(paths,tmp_path):
    service=WorkspaceBackups(paths,tmp_path/'backup');full=create(service,paths)
    paths['journal'].unlink();paths['settings'].unlink()
    recovery=restore(paths,full['path'])
    assert paths['journal'].exists() and paths['settings'].exists()
    restore(paths,recovery)
    assert not paths['journal'].exists() and not paths['settings'].exists()


def test_concurrent_post_capture_edit_is_not_mixed_into_backup(paths,tmp_path):
    service=WorkspaceBackups(paths,tmp_path/'backup');before=dumps(paths)
    point=create(service,paths,checkpoint=lambda step:change(paths) if step=='captured' else None)
    assert dumps(paths)!=before
    stage=tmp_path/'read';stage.mkdir();read_archive(point['path'],stage)
    archived={k:stage/NAMES[k] for k in ROLES}
    assert dumps(archived)==before


def test_external_writer_defers_backup_without_changes(paths,tmp_path):
    service=WorkspaceBackups(paths,tmp_path/'backup');before=dumps(paths)
    with closing(connection(paths['calendar'])) as writer:
        writer.execute('BEGIN IMMEDIATE')
        with pytest.raises(sqlite3.OperationalError):create(service,paths)
    assert dumps(paths)==before and not list(service.root.glob('*.workdori-backup.zip'))


def test_legacy_restore_keeps_journal_calendar_and_old_reader(paths,tmp_path):
    legacy=DailyBackups(paths['shipping'],tmp_path/'legacy')
    old=legacy.manual(paths['settings'].read_bytes())['path'];verify_archive(old)
    before=dumps(paths);change(paths);changed=dumps(paths)
    recovery=restore(paths,old,legacy=True)
    now=dumps(paths)
    assert now['shipping']==before['shipping']
    assert now['journal']==changed['journal'] and now['calendar']==changed['calendar']
    assert Path(recovery).exists();verify_archive(old)


@pytest.mark.parametrize('fault',['space','cancel','verify'])
def test_failed_backup_keeps_previous_point_and_retries(paths,tmp_path,fault):
    service=WorkspaceBackups(paths,tmp_path/'backup');first=create(service,paths,purpose='manual')['path']
    original=service.free_space;stop=Event()
    if fault=='space':service.free_space=lambda _:0
    if fault=='cancel':stop.set()
    def fail(step):
        if fault=='verify' and step=='verified':raise RuntimeError('injected')
    with pytest.raises((BackupError,RuntimeError)):
        create(service,paths,purpose='manual',stop=stop,checkpoint=fail)
    assert Path(first).exists() and service.verify(first)
    assert len(list(service.root.glob('*.workdori-backup.zip')))==1
    service.free_space=original;assert create(service,paths,purpose='manual')['created']


@pytest.mark.parametrize('fault',['hash','extra','duplicate','foreign','future','wrong-db'])
def test_invalid_archive_refused_and_current_untouched(paths,tmp_path,fault):
    service=WorkspaceBackups(paths,tmp_path/'backup');point=create(service,paths)['path']
    with zipfile.ZipFile(point) as z:members={n:z.read(n) for n in z.namelist()}
    m=json.loads(members['manifest.json'])
    if fault=='hash':members['calendar.sqlite3']+=b'x'
    if fault=='extra':members['../../other-file']=b'bad'
    if fault=='foreign':m['workspace']='0'*64
    if fault=='future':m['version']=99
    if fault=='wrong-db':
        members['calendar.sqlite3']=members['journal.sqlite3']
        import hashlib
        m['files']['calendar']=dict(size=len(members['calendar.sqlite3']),sha256=hashlib.sha256(members['calendar.sqlite3']).hexdigest())
    members['manifest.json']=json.dumps(m).encode()
    bad=tmp_path/'bad.zip'
    with zipfile.ZipFile(bad,'w') as z:
        for name,data in members.items():z.writestr(name,data)
        if fault=='duplicate':z.writestr('manifest.json',members['manifest.json'])
    before={k:digest(p) for k,p in paths.items()}
    with pytest.raises(Exception):restore(paths,bad)
    assert before=={k:digest(p) for k,p in paths.items()}


def test_targets_must_be_distinct(paths):
    with pytest.raises(BackupError):targets(paths['shipping'],paths['shipping'],paths['calendar'],paths['settings'])


@pytest.mark.parametrize('step',['shipping','journal','calendar'])
def test_real_process_interruption_startup_rolls_back(paths,tmp_path,step):
    import subprocess,sys
    service=WorkspaceBackups(paths,tmp_path/'backup');point=create(service,paths)['path']
    change(paths);before={k:digest(p) for k,p in paths.items()}
    helper="""
import sys,json,os
from pathlib import Path
from workspace_backup.restore import restore
paths={k:Path(v) for k,v in json.loads(sys.argv[1]).items()}
def interrupt(step):
    if step==sys.argv[3]:os._exit(77)
restore(paths,sys.argv[2],checkpoint=interrupt)
"""
    env={**os.environ,'PYTHONPATH':str(Path(__file__).resolve().parents[3]/'src/uni_ocr')}
    child=subprocess.run([sys.executable,'-c',helper,json.dumps({k:str(v) for k,v in paths.items()}),point,step],env=env,timeout=30,capture_output=True)
    assert child.returncode==77,child.stderr.decode(errors='replace')
    assert journal_path(paths).exists()
    assert recover_pending(paths)
    assert before=={k:digest(p) for k,p in paths.items()}


def test_tampered_undo_target_refused_before_any_write(paths,tmp_path):
    # The journal never authorizes arbitrary paths; targets always come from composition.
    folder=journal_path(paths);folder.mkdir()
    (folder/'journal.json').write_text(json.dumps({'version':1,'paths':{},'old':{}}),encoding='utf-8')
    before={k:digest(p) for k,p in paths.items()}
    with pytest.raises(BackupError):recover_pending(paths)
    assert before=={k:digest(p) for k,p in paths.items()}
