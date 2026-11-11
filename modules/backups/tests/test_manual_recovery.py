"""Current full snapshots and user-selected pre-restore snapshots; isolated data only."""
from contextlib import closing
from datetime import datetime,timedelta
from pathlib import Path
from threading import Event
import sqlite3
import pytest
from daily_backup import DailyBackups,BackupError,Cancelled,read_archive,verify_archive,restore_pair
from shipping_store import ShippingStore,Shipment


def contents(archive,destination):
    destination.mkdir();read_archive(archive,destination)
    with closing(sqlite3.connect(destination/'database.sqlite3')) as connection:
        customers=[r[0] for r in connection.execute('SELECT customer FROM shipments')]
    return customers,(destination/'settings.ini').read_bytes()


def test_manual_always_saves_latest_pair_without_overwriting_today(store,tmp_path):
    service=DailyBackups(store.path,tmp_path/'archives',clock=lambda:datetime(2026,11,10,9))
    daily=service.daily(b'before')['path'];original=Path(daily).read_bytes()
    record=store.save(Shipment(customer='합성 최신 자료',shipping_company='jiwoo'))
    first=service.manual(b'latest')['path'];record.customer='합성 두 번째 자료';store.save(record)
    second=service.manual(b'second')['path']
    assert first!=second and Path(daily).read_bytes()==original
    assert contents(daily,tmp_path/'day')[0]==[]
    assert contents(first,tmp_path/'one')==(['합성 최신 자료'],b'latest')
    assert contents(second,tmp_path/'two')==(['합성 두 번째 자료'],b'second')
    assert len(service.listing())==1 and len(service.listing(purpose='manual'))==2
    assert verify_archive(first)['purpose']=='manual'


def test_retention_never_deletes_manual_or_recovery_points(store,tmp_path):
    now=[datetime(2026,11,1,9)];service=DailyBackups(store.path,tmp_path/'archives',days=1,clock=lambda:now[0])
    manual=service.manual(b'keep')['path'];service.daily()
    for _ in range(3):now[0]+=timedelta(days=1);service.daily()
    assert Path(manual).is_file() and len(service.listing())==1 and len(service.listing(purpose='manual'))==1
    path=store.path;store.close()
    settings=tmp_path/'settings.ini';settings.write_bytes(b'current')
    recovery=restore_pair(path,settings,manual)
    recovery_service=DailyBackups(path,path.parent/'복원 전 보관')
    points=recovery_service.listing(purpose='before-restore')
    assert len(points)==1 and points[0]['path']==str(recovery)
    assert verify_archive(recovery)['purpose']=='before-restore'
    service.clock=lambda:datetime(2027,1,1);service.daily()
    assert Path(manual).is_file() and recovery.is_file()


def test_manual_snapshot_includes_proof_original_and_history(store,tmp_path):
    from PIL import Image
    from proof_files import load
    import proof_storage
    record=store.save(Shipment(customer='합성',shipping_company='jiwoo'))
    image=tmp_path/'synthetic.png';Image.new('RGB',(80,80),'white').save(image)
    identifier=proof_storage.add(store,record,'statement',[load(image)])[0]
    service=DailyBackups(store.path,tmp_path/'archives');archive=service.manual(b'local rules')['path']
    stage=tmp_path/'snapshot';contents(archive,stage)
    clone=ShippingStore(stage/'database.sqlite3')
    try:
        assert proof_storage.load(clone,record.id,identifier).data==image.read_bytes()
        for table in ('history','proof_events'):
            assert [tuple(r) for r in clone.connection.execute('SELECT * FROM '+table)]==[tuple(r) for r in store.connection.execute('SELECT * FROM '+table)]
    finally:clone.close()


def test_failed_and_cancelled_manual_keep_previous_normal_points(store,tmp_path):
    service=DailyBackups(store.path,tmp_path/'archives');daily=service.daily()['path'];manual=service.manual()['path']
    before={p:Path(p).read_bytes() for p in (daily,manual)}
    service.free_space=lambda _:0
    with pytest.raises(BackupError,match='공간'):service.manual()
    service.free_space=lambda _:10**12;stop=Event()
    with pytest.raises(Cancelled):service.manual(stop=stop,progress=lambda *_:stop.set())
    assert all(Path(p).read_bytes()==value for p,value in before.items())
    assert len(service.listing(purpose='manual'))==1
    assert service.manual()['created']


def test_corrupt_manual_and_old_recovery_names_are_checked(store,tmp_path):
    service=DailyBackups(store.path,tmp_path/'archives');path=Path(service.manual()['path']);path.write_bytes(b'broken')
    assert not service.listing(purpose='manual')[0]['valid']
    # The before-restore name is the same format written by 3.38.
    store.close();settings=tmp_path/'settings.ini';settings.write_bytes(b'current')
    good=service.manual()['path'];recovery=restore_pair(service.database,settings,good)
    recovery.write_bytes(b'broken recovery')
    other=DailyBackups(service.database,service.database.parent/'복원 전 보관')
    assert not other.listing(purpose='before-restore')[0]['valid']


def test_foreign_workspace_backup_is_refused_before_replacement(tmp_path):
    first=tmp_path/'first.db';second=tmp_path/'second.db';settings=tmp_path/'settings.ini';settings.write_bytes(b'keep')
    ShippingStore(first).close();ShippingStore(second).close()
    archive=DailyBackups(first,tmp_path/'archives').manual()['path'];before=(second.read_bytes(),settings.read_bytes())
    with pytest.raises(BackupError,match='다른 자료'):restore_pair(second,settings,archive)
    assert (second.read_bytes(),settings.read_bytes())==before
