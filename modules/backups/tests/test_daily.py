from datetime import datetime,timedelta
from pathlib import Path
from contextlib import closing
from threading import Event
import json,sqlite3,subprocess,sys,os,hashlib
import pytest
from shipping_store import ShippingStore,Shipment,Item
from daily_backup import DailyBackups,BackupError,Cancelled,read_archive,verify_archive,restore_pair,recover_pending,journal_folder


def saved(store,name='합성 거래처'):
    return store.save(Shipment(customer=name,shipping_company='jiwoo',items=[Item('합성 컵','12','박스','6.5온스')],memo='원문 보존'))


def test_daily_first_repeat_date_and_all_embedded_data(store,tmp_path):
    from proof_files import load
    import proof_storage
    from PIL import Image
    record=saved(store);path=tmp_path/'synthetic.png';Image.new('RGB',(50,50),'white').save(path)
    proof_storage.add(store,record,'statement',[load(path)])
    now=[datetime(2026,11,9,9)];service=DailyBackups(store.path,tmp_path/'archives',clock=lambda:now[0])
    result=service.daily(b'[General]\nuser=synthetic\n');assert result['created']
    digest=Path(result['path']).read_bytes()
    assert not service.daily(b'changed settings')['created'] and Path(result['path']).read_bytes()==digest
    destination=tmp_path/'extracted';destination.mkdir();read_archive(result['path'],destination)
    clone=ShippingStore(destination/'database.sqlite3')
    assert clone.get(record.id)==store.get(record.id)
    assert proof_storage.load(clone,record.id,proof_storage.listing(clone,record.id)[0]['id']).data==path.read_bytes()
    for table in ('history','proof_events','items','tasks'):
        assert [tuple(r) for r in clone.connection.execute('SELECT * FROM '+table)]==[tuple(r) for r in store.connection.execute('SELECT * FROM '+table)]
    clone.close();assert (destination/'settings.ini').read_bytes()==b'[General]\nuser=synthetic\n'
    now[0]+=timedelta(days=1);assert service.daily()['created'] and len(service.listing())==2


def test_space_failure_retry_and_corrupt_today_never_success(store,tmp_path):
    saved(store);service=DailyBackups(store.path,tmp_path/'archives',free_space=lambda _:0)
    with pytest.raises(BackupError,match='공간'):service.daily()
    assert service.listing()==[]
    service.free_space=lambda _:10**12;first=service.daily();Path(first['path']).write_bytes(b'broken zip')
    assert not service.listing()[0]['valid']
    retry=service.daily();assert retry['created'] and len(service.listing())==2
    assert verify_archive(retry['path'])


def test_retention_preserves_invalid_foreign_and_migration_backup(store,tmp_path):
    saved(store);now=[datetime(2026,11,1)];service=DailyBackups(store.path,tmp_path/'archives',days=14,clock=lambda:now[0])
    migration=tmp_path/'pre-migration.sqlite3';store.backup(migration);before=migration.read_bytes()
    for _ in range(16):service.daily();now[0]+=timedelta(days=1)
    assert len(service.listing())==14
    invalid=service.root/'2020-01-01.uni-backup.zip';invalid.write_bytes(b'bad')
    foreign=service.root/'unrelated.txt';foreign.write_text('keep')
    service.days=1;service.daily();points=service.listing()
    assert sum(p['valid'] for p in points)==1 and invalid.exists() and foreign.exists() and migration.read_bytes()==before


def test_snapshot_editing_during_wal_backup_keeps_db_and_blob_pair(store,tmp_path):
    from proof_files import load
    import proof_storage
    from PIL import Image
    store.connection.execute('PRAGMA journal_mode=WAL')
    record=saved(store);file=tmp_path/'before.png';Image.new('RGB',(60,60),'white').save(file)
    identifier=proof_storage.add(store,record,'statement',[load(file)])[0]
    service=DailyBackups(store.path,tmp_path/'archives');called=[]
    def update(*_):
        if called:return
        called.append(True)
        current=store.get(record.id);current.memo='after snapshot';store.save(current)
        proof_storage.trash(store,store.get(record.id),identifier,1)
    result=service.daily(progress=update);assert called
    target=tmp_path/'snapshot';target.mkdir();read_archive(result['path'],target)
    clone=ShippingStore(target/'database.sqlite3')
    assert clone.get(record.id).memo=='원문 보존'
    assert proof_storage.listing(clone,record.id)[0]['id']==identifier
    assert proof_storage.load(clone,record.id,identifier).data==file.read_bytes();clone.close()
    assert store.get(record.id).memo=='after snapshot' and not proof_storage.listing(store,record.id)


def test_cancelled_job_has_no_normal_point_and_can_retry(store,tmp_path):
    saved(store);service=DailyBackups(store.path,tmp_path/'archives');stop=Event()
    with pytest.raises(Cancelled):service.daily(stop=stop,progress=lambda *_:stop.set())
    assert not any(p['valid'] for p in service.listing())
    assert service.daily()['created']


def test_process_death_before_publication_keeps_previous_backup(store,tmp_path):
    saved(store);old=DailyBackups(store.path,tmp_path/'archives',clock=lambda:datetime(2026,11,8)).daily();before=Path(old['path']).read_bytes()
    code="""import sys,os;from daily_backup import DailyBackups;from datetime import datetime
s=DailyBackups(sys.argv[1],sys.argv[2],clock=lambda:datetime(2026,11,9))
s.daily(progress=lambda *_:os._exit(77))
"""
    env=dict(os.environ,PYTHONPATH=str(Path(__file__).resolve().parents[3]/'src/uni_ocr'))
    # Use the actual source root, independent of the current pytest directory.
    import daily_backup
    env['PYTHONPATH']=str(Path(daily_backup.__file__).parent)
    result=subprocess.run([sys.executable,'-c',code,str(store.path),str(tmp_path/'archives')],env=env,timeout=30)
    assert result.returncode==77 and Path(old['path']).read_bytes()==before
    service=DailyBackups(store.path,tmp_path/'archives',clock=lambda:datetime(2026,11,9))
    assert len(service.listing())==1 and service.daily()['created']


def restore_context(tmp_path):
    path=tmp_path/'synthetic.db';settings=tmp_path/'settings.ini';store=ShippingStore(path)
    record=saved(store,'backup customer');settings.write_bytes(b'[General]\nvalue=backup\n')
    backup=DailyBackups(path,tmp_path/'archives').daily(settings.read_bytes())['path']
    record.customer='current customer';store.save(record);store.close();settings.write_bytes(b'[General]\nvalue=current\n')
    return path,settings,backup,record.id


def test_restore_pair_and_pre_restore_recovery(tmp_path):
    path,settings,backup,identifier=restore_context(tmp_path)
    recovery=restore_pair(path,settings,backup)
    with closing(sqlite3.connect(path)) as c:assert c.execute('SELECT customer FROM shipments').fetchone()[0]=='backup customer'
    assert b'value=backup' in settings.read_bytes() and not journal_folder(path).exists()
    restore_pair(path,settings,recovery)
    with closing(sqlite3.connect(path)) as c:assert c.execute('SELECT customer FROM shipments').fetchone()[0]=='current customer'
    assert b'value=current' in settings.read_bytes()


@pytest.mark.parametrize('stage',['prepared','database.sqlite3','settings.ini','validated'])
@pytest.mark.parametrize('crash',[False,True])
def test_failed_or_interrupted_restore_rolls_back_both_files(tmp_path,stage,crash):
    path,settings,backup,_=restore_context(tmp_path);before=(path.read_bytes(),settings.read_bytes())
    class Crash(BaseException):pass
    def fail(at):
        if at==stage:raise Crash() if crash else OSError('simulated write error')
    with pytest.raises(Crash if crash else OSError):restore_pair(path,settings,backup,checkpoint=fail)
    if crash:assert journal_folder(path).exists() and recover_pending(path,settings)
    assert (path.read_bytes(),settings.read_bytes())==before


def test_corrupt_restore_refused_before_current_files_change(tmp_path):
    path,settings,backup,_=restore_context(tmp_path);before=(path.read_bytes(),settings.read_bytes())
    Path(backup).write_bytes(b'broken')
    with pytest.raises(Exception):restore_pair(path,settings,backup)
    assert (path.read_bytes(),settings.read_bytes())==before


def test_manifest_file_corruption_refused(store,tmp_path):
    import zipfile
    saved(store);backup=DailyBackups(store.path,tmp_path/'archives').daily()['path']
    with zipfile.ZipFile(backup) as z:entries={n:z.read(n) for n in z.namelist()}
    entries['settings.ini']=b'changed without manifest hash'
    with zipfile.ZipFile(backup,'w') as z:
        for name,value in entries.items():z.writestr(name,value)
    with pytest.raises(BackupError):verify_archive(backup)


def test_committed_restore_cleanup_failure_does_not_leave_active_rollback(tmp_path,monkeypatch):
    import daily_backup
    path,settings,backup,_=restore_context(tmp_path);original=daily_backup.shutil.rmtree
    def fail_committed(folder,*a,**k):
        if '-committed-' in str(folder):raise OSError('simulated cleanup error')
        return original(folder,*a,**k)
    monkeypatch.setattr(daily_backup.shutil,'rmtree',fail_committed)
    assert restore_pair(path,settings,backup).exists()
    assert not journal_folder(path).exists() and not recover_pending(path,settings)
    with closing(sqlite3.connect(path)) as c:assert c.execute('SELECT customer FROM shipments').fetchone()[0]=='backup customer'


def test_restore_refuses_live_wal_without_changing_files(tmp_path):
    path,settings,backup,_=restore_context(tmp_path)
    with closing(sqlite3.connect(path)) as c:
        c.execute('PRAGMA journal_mode=WAL');c.execute("UPDATE shipments SET memo='external writer'");c.commit()
        before=(path.read_bytes(),settings.read_bytes(),Path(str(path)+'-wal').read_bytes())
        with pytest.raises(BackupError,match='변경 기록'):restore_pair(path,settings,backup)
        assert (path.read_bytes(),settings.read_bytes(),Path(str(path)+'-wal').read_bytes())==before
