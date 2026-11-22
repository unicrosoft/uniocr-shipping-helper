"""Real Windows directory sharing, with only synthetic stores and owned children."""
from contextlib import closing
from dataclasses import replace
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from workspace_backup.format import ROLES, connection
from workspace_backup.restore import journal_path, restore
from workspace_backup.service import WorkspaceBackups

pytestmark = pytest.mark.skipif(sys.platform != 'win32', reason='Actual Windows directory sharing required')

HOLDER = r'''
import ctypes,json,sys
from ctypes import wintypes
from pathlib import Path
root=Path(sys.argv[1]).resolve();folder=Path(sys.argv[2]).resolve()
assert folder.is_relative_to(root) and folder.exists()
k=ctypes.WinDLL('kernel32',use_last_error=True)
k.CreateFileW.argtypes=[wintypes.LPCWSTR,wintypes.DWORD,wintypes.DWORD,ctypes.c_void_p,wintypes.DWORD,wintypes.DWORD,wintypes.HANDLE]
k.CreateFileW.restype=wintypes.HANDLE
k.CloseHandle.argtypes=[wintypes.HANDLE];k.CloseHandle.restype=wintypes.BOOL
# Read access only; do not grant or change permissions. Share mode is local to this handle.
h=k.CreateFileW(str(folder),0x80000000,int(sys.argv[3]),None,3,0x02000000,None)
if h==wintypes.HANDLE(-1).value:raise ctypes.WinError(ctypes.get_last_error())
try:
    print(json.dumps({'ready':True,'pid':__import__('os').getpid()}),flush=True)
    sys.stdin.readline()
finally:
    if not k.CloseHandle(h):raise ctypes.WinError(ctypes.get_last_error())
'''

REOPEN = r'''
import hashlib,json,sqlite3,sys
from pathlib import Path
from contextlib import closing
root=Path(sys.argv[1]).resolve()
paths={k:Path(v) for k,v in json.loads(sys.argv[2]).items()}
def audit(event,args):
    if event!='sqlite3.connect' or str(args[0])==':memory:':return
    raw=str(args[0])
    if raw.startswith('file:'):
        from urllib.parse import unquote,urlsplit
        raw=unquote(urlsplit(raw).path).lstrip('/')
    assert Path(raw).resolve().is_relative_to(root), 'DB outside synthetic root'
sys.addaudithook(audit)
from workspace_backup.restore import recover_pending,journal_path
try:recovered=recover_pending(paths)
except PermissionError as exc:
    print(json.dumps({'opened':False,'blocked':True,'winerror':exc.winerror,'pending':journal_path(paths).exists()}),flush=True)
    sys.exit(23)
from shipping_store import ShippingStore
from work_journal.store import JournalStore
from work_calendar.store import CalendarStore
stores=[]
try:
    stores.append(ShippingStore(paths['shipping']))
    stores.append(JournalStore(paths['journal']))
    stores.append(CalendarStore(paths['calendar']))
    checks={}
    for role in ('shipping','journal','calendar'):
        with closing(sqlite3.connect(paths[role].resolve().as_uri()+'?mode=ro',uri=True)) as c:
            checks[role]={'version':c.execute('PRAGMA user_version').fetchone()[0],
                'integrity':c.execute('PRAGMA integrity_check').fetchone()[0],
                'content':hashlib.sha256('\n'.join(c.iterdump()).encode()).hexdigest()}
    rows=stores[-1].occurrences('2026-11-15','2026-12-15')
    colored=[r for r in rows if r.event.title=='합성 색상 보존']
    assert [(r.date,r.event.color_key,r.done) for r in colored]==[('2026-11-15','yellow',True),('2026-12-15','blue',False)]
    print(json.dumps({'opened':True,'recovered':recovered,'pending':journal_path(paths).exists(),'databases':checks}),flush=True)
finally:
    for s in reversed(stores):s.close()
'''


class DirectoryHolder:
    def __init__(self, root, folder, share):
        self.child = subprocess.Popen([sys.executable,'-u','-c',HOLDER,str(root),str(folder),str(share)],
                                      stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
        # communicate is bounded through a helper thread: a stuck child must not hang pytest.
        from concurrent.futures import ThreadPoolExecutor
        pool=ThreadPoolExecutor(1)
        try:
            ready=pool.submit(self.child.stdout.readline).result(timeout=10)
            self.ready=json.loads(ready)
            assert self.ready['ready'] and self.ready['pid']!=os.getpid()
        except BaseException:
            self.child.kill();self.child.communicate(timeout=5)
            raise
        finally:pool.shutdown(wait=True)

    def close(self):
        if self.child.poll() is not None:
            assert self.child.returncode==0
            return
        try:_,err=self.child.communicate('release\n',timeout=10)
        except subprocess.TimeoutExpired:
            self.child.kill();self.child.communicate(timeout=5)
            raise
        assert self.child.returncode==0,err


def hashes(paths):
    return {k:hashlib.sha256(p.read_bytes()).hexdigest() for k,p in paths.items()}


def database_contents(paths):
    result={}
    for role in ROLES[:3]:
        with closing(connection(paths[role],readonly=True)) as c:
            result[role]=hashlib.sha256('\n'.join(c.iterdump()).encode()).hexdigest()
    return result


def reopen(root,paths,*,blocked=False):
    env={**os.environ,'PYTHONPATH':str(Path(__file__).resolve().parents[3]/'src/uni_ocr')}
    child=subprocess.run([sys.executable,'-c',REOPEN,str(root),json.dumps({k:str(v) for k,v in paths.items()})],
                         env=env,capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=30)
    assert child.returncode==(23 if blocked else 0),child.stdout+child.stderr
    result=json.loads(child.stdout.strip().splitlines()[-1])
    assert result['opened'] is not blocked
    return result


def test_delete_shared_directory_handle_allows_rename(tmp_path):
    folder=tmp_path/'synthetic-folder';folder.mkdir()
    holder=DirectoryHolder(tmp_path,folder,7)  # READ | WRITE | DELETE
    try:
        destination=folder.with_name('renamed')
        os.rename(folder,destination)
        assert destination.is_dir() and not folder.exists()
    finally:holder.close()


@pytest.mark.parametrize('share',[3,7])
def test_open_child_file_blocks_parent_directory_rename_until_closed(tmp_path,share):
    folder=tmp_path/'synthetic-folder';folder.mkdir()
    child=folder/'journal.json';child.write_text('synthetic')
    holder=DirectoryHolder(tmp_path,child,share)
    destination=folder.with_name('renamed')
    try:
        with pytest.raises(PermissionError) as failure:os.rename(folder,destination)
        assert failure.value.winerror==5 and folder.is_dir() and not destination.exists()
    finally:holder.close()
    os.rename(folder,destination)
    assert destination.is_dir() and not folder.exists()


@pytest.mark.parametrize('persistent',[False,True],ids=['transient-lock','persistent-lock'])
@pytest.mark.parametrize('kind,winerror',[('directory',32),('journal-file',5)])
def test_real_directory_lock_restore_rollback_and_fresh_restart(paths,tmp_path,monkeypatch,request,persistent,kind,winerror):
    from work_calendar.store import CalendarStore
    from work_calendar.rules import Event
    calendar=CalendarStore(paths['calendar'])
    try:
        calendar.add(Event('합성 색상 보존','2026-11-15',kind='monthly',color_key='yellow'))
        nov=next(r for r in calendar.occurrences('2026-11-15','2026-11-15') if r.event.title=='합성 색상 보존')
        calendar.set_done(nov,True)
        dec=next(r for r in calendar.occurrences('2026-12-15','2026-12-15') if r.series==nov.series)
        calendar.change(dec,replace(dec.event,color_key='blue'),scope='following')
    finally:calendar.close()
    service=WorkspaceBackups(paths,tmp_path/'backups')
    baseline=database_contents(paths)
    archive=service.create(paths['settings'].read_bytes(),purpose='manual')['path']
    archive_hash=hashlib.sha256(Path(archive).read_bytes()).hexdigest()
    with closing(connection(paths['shipping'])) as c:
        c.execute("UPDATE shipments SET customer='복원 전 합성 변경'");c.commit()
    before=hashes(paths);before_contents=database_contents(paths)
    folder=journal_path(paths);holders=[];errors=[];original=os.rename
    def checkpoint(step):
        if step=='validated':holders.append(DirectoryHolder(tmp_path,folder if kind=='directory' else folder/'journal.json',3))  # No DELETE sharing
    def observed_rename(src,dst,*args,**kwargs):
        try:return original(src,dst,*args,**kwargs)
        except PermissionError as exc:
            if Path(src)==folder:
                errors.append(exc.winerror)
                if not persistent:holders[0].close()
            raise
    try:
        with monkeypatch.context() as patch:
            patch.setattr(os,'rename',observed_rename)
            with pytest.raises(PermissionError) as failure:restore(paths,archive,checkpoint=checkpoint)
        assert failure.value.winerror==winerror and errors==([winerror,winerror] if persistent else [winerror])
        request.node.user_properties.extend([('native_winerrors',json.dumps(errors)),('holder_is_external_process',True)])
        assert before==hashes(paths)  # No partially restored module or false success.
        assert folder.exists() is persistent
        if persistent:
            denied=reopen(tmp_path,paths,blocked=True)
            assert denied['winerror']==winerror and denied['pending'] and before==hashes(paths)
    finally:
        for holder in holders:holder.close()
    result=reopen(tmp_path,paths)
    assert not result['pending'] and result['recovered'] is persistent
    assert {k:r['content'] for k,r in result['databases'].items()}==before_contents
    assert before==hashes(paths)
    assert {k:r['version'] for k,r in result['databases'].items()}==dict(shipping=10,journal=1,calendar=2)
    assert all(r['integrity']=='ok' for r in result['databases'].values())
    # A later explicit restore must work; neither recovery nor restart retries the requested restore.
    restore(paths,archive)
    result=reopen(tmp_path,paths)
    assert not result['pending'] and not result['recovered']
    assert {k:r['content'] for k,r in result['databases'].items()}==baseline
    assert Path(archive).exists() and hashlib.sha256(Path(archive).read_bytes()).hexdigest()==archive_hash
    assert service.verify(archive) and not list(tmp_path.glob('.workdori-restore-*'))
