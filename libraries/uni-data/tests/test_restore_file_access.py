"""Real Windows file-denial boundaries, synthetic public-API data only.

Locks and file attributes are fault injection, not evidence about the historical
locking process. Do not retry, close foreign processes, or relax permissions in
product code to make these checks pass.
"""
from contextlib import contextmanager, closing
from dataclasses import asdict
from hashlib import sha256
import ctypes
import os
import subprocess
import sys
import pytest
from uni_data import Database, Item, ShippingError
from uni_data.sqlite import connect
from uni_data.proof_files import ProofFile
from test_repository import shipment, evidence, png


def snapshot(path):
    with closing(connect(path, readonly=True)) as connection:
        assert connection.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
        assert connection.execute('PRAGMA user_version').fetchone()[0]==11
        return sha256('\n'.join(connection.iterdump()).encode()).hexdigest()


@contextmanager
def blocker(path, kind):
    from ctypes import wintypes as w
    kernel=ctypes.WinDLL('kernel32',use_last_error=True)
    if kind=='held_handle':
        kernel.CreateFileW.argtypes=[w.LPCWSTR,w.DWORD,w.DWORD,ctypes.c_void_p,w.DWORD,w.DWORD,ctypes.c_void_p]
        kernel.CreateFileW.restype=w.HANDLE;kernel.CloseHandle.argtypes=[w.HANDLE]
        # Allow SQLite reads/writes, but deliberately withhold FILE_SHARE_DELETE.
        handle=kernel.CreateFileW(str(path),0x80000000,3,None,3,0x80,None)
        if handle==w.HANDLE(-1).value:raise ctypes.WinError(ctypes.get_last_error())
        try:yield
        finally:assert kernel.CloseHandle(handle)
    else:
        kernel.GetFileAttributesW.argtypes=[w.LPCWSTR];kernel.GetFileAttributesW.restype=w.DWORD
        kernel.SetFileAttributesW.argtypes=[w.LPCWSTR,w.DWORD]
        before=kernel.GetFileAttributesW(str(path));assert before!=0xffffffff
        assert kernel.SetFileAttributesW(str(path),before|1)
        try:yield
        finally:assert kernel.SetFileAttributesW(str(path),before)


@pytest.mark.parametrize('fault',['none','held_handle','read_only_attribute'])
def test_restore_access_failure_preserves_data_then_explicit_retry_and_fresh_process(tmp_path,fault):
    if fault!='none' and sys.platform!='win32':pytest.skip('Real Windows file sharing/attributes required')
    path=tmp_path/'synthetic.sqlite3';backup=tmp_path/'backup.sqlite3'
    database=Database(path,create=True)
    try:
        r=shipment(items=[Item('합성 품목','2박스+낱개3','박스','규격 원문','품목 비고')],memo='보존할 합성 메모')
        ev=evidence(r);r=database.register_request(r,ev,automatic=True)
        raw=png();database.add_proofs(r,'delivery_receipt',[ProofFile('합성 인수증.png','image/png',raw,sha256(raw).hexdigest())])
        r.tasks[0].state='done';r=database.save(r)
        other=database.save(shipment(loading_date='2034-06-22'))
        expected=snapshot(path);original_record=asdict(r);history=database.history(r.id)
        original_archive=database.request_evidence(r.id);proof=database.proofs(r.id)[0]
        database.backup(backup);backup_hash=sha256(backup.read_bytes()).hexdigest()
        r.memo='복원 전의 새 합성 입력';database.save(r)
        database.set_trashed(other.id,other.version,True)
        current=snapshot(path)
        if fault!='none':
            with blocker(path,fault):
                with pytest.raises(ShippingError) as caught:database.restore(backup)
                assert isinstance(caught.value.__cause__,PermissionError)
                assert caught.value.__cause__.winerror==5
                assert snapshot(path)==current
                assert database.get(r.id).memo=='복원 전의 새 합성 입력'
                assert len(database.list())==1
                assert len(list(tmp_path.glob('before-restore-*.sqlite3')))==1
                assert not list(tmp_path.glob('restore-*.partial'))
            # User retries explicitly after the TEST removes its own blocker.
        database.restore(backup)
        assert snapshot(path)==expected and sha256(backup.read_bytes()).hexdigest()==backup_hash
        assert len(database.list())==2 and asdict(database.get(r.id))==original_record
        assert database.history(r.id)==history and database.request_evidence(r.id)==original_archive
        assert database.proof(r.id,proof['id']).data==raw
        assert database.metadata().version==11
    finally:database.close()
    program='''
from pathlib import Path
import hashlib,sqlite3,sys
path=Path(sys.argv[1]);c=sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True)
try:
    assert c.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
    assert c.execute('PRAGMA user_version').fetchone()[0]==11
    assert hashlib.sha256('\\n'.join(c.iterdump()).encode()).hexdigest()==sys.argv[2]
finally:c.close()
'''
    result=subprocess.run([sys.executable,'-c',program,str(path),expected],capture_output=True,text=True,timeout=30)
    assert result.returncode==0,result.stderr
