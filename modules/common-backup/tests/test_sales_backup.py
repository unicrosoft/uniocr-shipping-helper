"""DB12 sales snapshots, original attachments and all-module restore safety."""
from contextlib import closing
from copy import deepcopy
from pathlib import Path
import sqlite3
import pytest
from shipping_store import ShippingStore,ShippingError
from daily_backup import DailyBackups,digest,validate_database
from workspace_backup.service import WorkspaceBackups
from workspace_backup.restore import restore,recover_pending
from shipping_launch import backup_before_upgrade,DatabaseChoice,open_repository
from uni_data.api import MigrationRequired
from test_workspace import dumps
from test_pallet_backup import seed


def sale(s,r):
    v=s.sales.candidate(r.id);v['day']='2026-11-22'
    for l in v['lines']:l.update(unit_price='14000',manual_amount='900000')
    a=s.sales.save(v,confirm=True);v=deepcopy(a['value']);v['memo']='수기 금액 확인 메모'
    return s.sales.save(v,identifier=a['id'],revision=1,confirm=True,why='합성 메모 정정')


def point(paths,folder,legacy):
    service=DailyBackups(paths['shipping'],folder)if legacy else WorkspaceBackups(paths,folder)
    return (service.manual(paths['settings'].read_bytes())if legacy else service.create(paths['settings'].read_bytes(),purpose='manual'))['path']


@pytest.mark.parametrize('legacy',[False,True])
def test_sales_complete_restore_undo_and_original_hash(paths,tmp_path,legacy):
    with closing(ShippingStore(paths['shipping']))as s:
        a,doc,r,proof,raw=seed(s);saved=sale(s,r);history=s.sales.history(saved['id'])
    before=dumps(paths);archive=point(paths,tmp_path/'backups',legacy);checksum=digest(archive)
    with closing(ShippingStore(paths['shipping']))as s:s.sales.cancel(saved['id'],2,'합성 취소')
    changed=dumps(paths);undo=restore(paths,archive,legacy=legacy)
    assert dumps(paths)['shipping']==before['shipping']
    with closing(ShippingStore(paths['shipping']))as s:
        assert s.sales.get(saved['id'])==saved and s.sales.history(saved['id'])==history
        file=s.pallets.files(doc['id'])[0];assert s.pallets.original(doc['id'],file['id']).data==raw
        assert s.pallets.project(a['id'])['balance']==10
    assert digest(archive)==checksum
    restore(paths,undo);assert dumps(paths)['shipping']==changed['shipping']
    if not legacy:assert all(dumps(paths)[k]==changed[k]for k in ('journal','calendar'))


@pytest.mark.parametrize('version',[10,11])
@pytest.mark.parametrize('legacy',[False,True])
def test_legacy_backup_keeps_current_sales_and_rechecks_link(paths,tmp_path,version,legacy):
    from qa_company import remove_sales_profile_for_legacy,remove_pallet_profile_for_legacy
    with closing(ShippingStore(paths['shipping'],upgrade=True))as s:
        (remove_sales_profile_for_legacy if version==11 else remove_pallet_profile_for_legacy)(s.connection)
        s.connection.execute('PRAGMA user_version='+str(version));s.connection.commit()
    archive=point(paths,tmp_path/'old',legacy);checksum=digest(archive)
    with closing(ShippingStore(paths['shipping'],upgrade=True))as s:
        a,doc,r,_,_=seed(s);saved=sale(s,r);history=s.sales.history(saved['id'])
    restore(paths,archive,legacy=legacy)
    with closing(ShippingStore(paths['shipping'],upgrade=True))as s:
        assert s.sales.get(saved['id'])==saved and s.sales.history(saved['id'])==history
        assert '확인 필요' in s.sales.health(saved['value'])
        assert s.sales.summary()['groups'][0]['amount']=='900000'
        if version==10:assert s.pallets.document(doc['id'])==doc
        else:assert not s.pallets.documents()
        assert s.connection.execute('PRAGMA user_version').fetchone()[0]==13
    assert digest(archive)==checksum


@pytest.mark.parametrize('stage',['prepared','shipping','journal','calendar','settings','validated'])
def test_sales_partial_restore_failure_rolls_back_every_module(paths,tmp_path,stage):
    with closing(ShippingStore(paths['shipping']))as s:_,_,r,_,_=seed(s);saved=sale(s,r)
    archive=point(paths,tmp_path/'backups',False)
    with closing(ShippingStore(paths['shipping']))as s:s.sales.cancel(saved['id'],2,'복원 전 취소')
    before={k:digest(p)for k,p in paths.items()}
    def fault(step):
        if step==stage:raise RuntimeError('synthetic restore fault')
    with pytest.raises(RuntimeError):restore(paths,archive,checkpoint=fault)
    assert {k:digest(p)for k,p in paths.items()}==before and not recover_pending(paths)


def test_migration_full_backup_then_db11_backup_and_exact_source(paths):
    from qa_company import remove_sales_profile_for_legacy
    with closing(ShippingStore(paths['shipping']))as s:
        _,_,r,_,_=seed(s);before=s.get(r.id);history=s.history(r.id)
        remove_sales_profile_for_legacy(s.connection);s.connection.execute('PRAGMA user_version=11');s.connection.commit()
    checksum=digest(paths['shipping']);choice=DatabaseChoice(paths['shipping'],upgrade=True)
    with pytest.raises(MigrationRequired):open_repository(DatabaseChoice(paths['shipping']))
    assert digest(paths['shipping'])==checksum
    full=backup_before_upgrade(choice,paths);assert Path(full).exists()and digest(paths['shipping'])==checksum
    with closing(open_repository(choice))as s:
        assert s.get(r.id)==before and s.history(r.id)==history and not s.sales.listing()
        assert s.migration_backup.exists()
        with sqlite3.connect(s.migration_backup)as c:assert c.execute('PRAGMA user_version').fetchone()[0]==11


def test_bad_sales_revision_never_publishes_normal_backup(paths,tmp_path):
    with closing(ShippingStore(paths['shipping']))as s:_,_,r,_,_=seed(s);saved=sale(s,r)
    with sqlite3.connect(paths['shipping'])as c:
        c.execute('DROP TRIGGER sales_revisions_update');c.execute("UPDATE sales_revisions SET payload_json='{}'")
        c.execute("CREATE TRIGGER sales_revisions_update BEFORE UPDATE ON sales_revisions BEGIN SELECT RAISE(ABORT,'sales history immutable'); END")
    with pytest.raises(ShippingError):validate_database(paths['shipping'])
    service=WorkspaceBackups(paths,tmp_path/'bad')
    with pytest.raises(Exception):service.create(paths['settings'].read_bytes(),purpose='manual')
    assert not list(service.root.glob('*.zip'))


def test_post_capture_sales_edit_is_not_mixed_into_archive(paths,tmp_path):
    with closing(ShippingStore(paths['shipping']))as s:_,_,r,_,_=seed(s);saved=sale(s,r)
    def after(step):
        if step=='captured':
            with closing(ShippingStore(paths['shipping']))as s:s.sales.cancel(saved['id'],2,'백업 스냅샷 이후 취소')
    service=WorkspaceBackups(paths,tmp_path/'backups');archive=service.create(paths['settings'].read_bytes(),purpose='manual',checkpoint=after)['path']
    restore(paths,archive)
    with closing(ShippingStore(paths['shipping']))as s:assert s.sales.get(saved['id'])==saved
