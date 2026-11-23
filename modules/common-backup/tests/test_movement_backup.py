"""DB13 movements, old backups, original files, injected errors and restart."""
from contextlib import closing
from copy import deepcopy
import os,sys,json,subprocess
from pathlib import Path
import pytest
from shipping_store import ShippingStore,ShippingError
from daily_backup import DailyBackups,digest
from workspace_backup.service import WorkspaceBackups
from workspace_backup.restore import restore,recover_pending
from test_pallet_backup import seed
from test_workspace import dumps
from uni_data.kpp_movement.schema import TABLE_ORDER


def movement(s):
    a,d,r,proof,raw=seed(s)
    v=dict(day='2026-11-23',kind='return',company_id=a['company_id'],customer_id=a['customer_id'],place_id=a['place_id'],pallet_kind='KPP',size='1100',quantity='20',memo='합성 출납\n메모')
    saved=s.movements.save(v);v['memo']='검수 정정'
    return s.movements.save(v,identifier=saved['id'],revision=1,why='원본 확인'),d,raw


def point(paths,folder,legacy=False,**kwargs):
    if legacy:return DailyBackups(paths['shipping'],folder).manual(paths['settings'].read_bytes())['path']
    return WorkspaceBackups(paths,folder).create(paths['settings'].read_bytes(),purpose='manual',**kwargs)['path']


@pytest.mark.parametrize('legacy',[False,True])
def test_all_data_actual_restore_undo_reopen(paths,tmp_path,legacy):
    with closing(ShippingStore(paths['shipping'])) as s:
        a,d,raw=movement(s);history=s.movements.history(a['id']);legacy_dump={t:[tuple(r) for r in s.connection.execute('SELECT * FROM '+t)] for t in ('pallet_accounts','pallet_entry_revisions','pallet_files')}
    before=dumps(paths);archive=point(paths,tmp_path/'backup',legacy);checksum=digest(archive)
    with closing(ShippingStore(paths['shipping'])) as s:s.movements.save(a['value'],identifier=a['id'],revision=2,why='취소 시험',cancel=True)
    changed=dumps(paths);undo=restore(paths,archive,legacy=legacy)
    assert dumps(paths)['shipping']==before['shipping']
    with closing(ShippingStore(paths['shipping'])) as s:
        assert s.movements.get(a['id'])==a and s.movements.history(a['id'])==history
        assert legacy_dump=={t:[tuple(r) for r in s.connection.execute('SELECT * FROM '+t)] for t in legacy_dump}
        f=s.pallets.files(d['id'])[0];assert s.pallets.original(d['id'],f['id']).data==raw
    code='from shipping_store import ShippingStore;import sys;s=ShippingStore(sys.argv[1]);assert len(s.movements.list())==1;assert len(s.movements.history(s.movements.list()[0]["id"]))==2;s.close()'
    env=dict(os.environ,PYTHONPATH=str(Path(__file__).resolve().parents[3]/'src/uni_ocr'))
    subprocess.run([sys.executable,'-c',code,str(paths['shipping'])],env=env,check=True,capture_output=True,timeout=30)
    restore(paths,undo);assert dumps(paths)['shipping']==changed['shipping'] and digest(archive)==checksum


@pytest.mark.parametrize('version',[7,8,9,10,11,12])
@pytest.mark.parametrize('legacy',[False,True])
def test_old_archive_preserves_new_all_revisions_and_marks_missing_refs(paths,tmp_path,version,legacy):
    from qa_company import remove_movement_profile_for_legacy,remove_sales_profile_for_legacy,remove_pallet_profile_for_legacy,remove_reference_profile_for_legacy,remove_calculation_profile_for_legacy
    with closing(ShippingStore(paths['shipping'])) as s:
        if version==7:remove_reference_profile_for_legacy(s.connection)
        elif version==8:
            remove_calculation_profile_for_legacy(s.connection)
            from uni_data.catalog_data import TABLE_ORDER as CATALOG
            for t in reversed(CATALOG):s.connection.execute('DROP TABLE '+t)
        else:{9:remove_calculation_profile_for_legacy,10:remove_pallet_profile_for_legacy,11:remove_sales_profile_for_legacy,12:remove_movement_profile_for_legacy}[version](s.connection)
        s.connection.execute('PRAGMA user_version='+str(version));s.connection.commit()
    archive=point(paths,tmp_path/'old',legacy);checksum=digest(archive)
    with closing(ShippingStore(paths['shipping'],upgrade=True)) as s:a,_,_=movement(s);history=s.movements.history(a['id'])
    restore(paths,archive,legacy=legacy)
    with closing(ShippingStore(paths['shipping'])) as s:
        assert s.movements.get(a['id'])==a and s.movements.history(a['id'])==history
        if version>=8:assert '연결 확인 필요' in s.movements.health(a)
        else:assert s.movements.health(a)==''  # DB7 preserves current masters too.
        assert s.connection.execute('PRAGMA user_version').fetchone()[0]==13
    assert digest(archive)==checksum


@pytest.mark.parametrize('step',['prepared','shipping','journal','calendar','settings','validated'])
def test_partial_failure_rolls_back_all_modules(paths,tmp_path,step):
    with closing(ShippingStore(paths['shipping'])) as s:a,_,_=movement(s)
    archive=point(paths,tmp_path/'backup')
    with closing(ShippingStore(paths['shipping'])) as s:s.movements.save(a['value'],identifier=a['id'],revision=2,why='현재 취소',cancel=True)
    before={k:digest(p) for k,p in paths.items()}
    def fail(at):
        if at==step:raise RuntimeError('합성 복원 중단')
    with pytest.raises(RuntimeError):restore(paths,archive,checkpoint=fail)
    assert before=={k:digest(p) for k,p in paths.items()}


def test_corruption_and_write_failure_do_not_publish(paths,tmp_path):
    with closing(ShippingStore(paths['shipping'])) as s:
        a,_,_=movement(s);s.connection.execute("UPDATE kpp_movement_records SET state='cancelled'");s.connection.commit()
    with pytest.raises(Exception):point(paths,tmp_path/'broken')
    assert not list((tmp_path/'broken').glob('*.zip'))


def test_real_process_interruption_recovery_with_movement_history(paths,tmp_path):
    with closing(ShippingStore(paths['shipping'])) as s:a,_,_=movement(s)
    archive=point(paths,tmp_path/'backup')
    with closing(ShippingStore(paths['shipping'])) as s:s.movements.save(a['value'],identifier=a['id'],revision=2,why='중단 전 취소',cancel=True)
    before={k:digest(p) for k,p in paths.items()}
    code='''import sys,json,os
from pathlib import Path
from workspace_backup.restore import restore
paths={k:Path(v) for k,v in json.loads(sys.argv[1]).items()}
def fail(step):
 if step=='journal':os._exit(77)
restore(paths,sys.argv[2],checkpoint=fail)
'''
    env=dict(os.environ,PYTHONPATH=str(Path(__file__).resolve().parents[3]/'src/uni_ocr'))
    p=subprocess.run([sys.executable,'-c',code,json.dumps({k:str(v) for k,v in paths.items()}),str(archive)],env=env,capture_output=True,timeout=30)
    assert p.returncode==77,p.stderr
    assert recover_pending(paths) and before=={k:digest(p) for k,p in paths.items()}


def test_snapshot_does_not_mix_later_edits(paths,tmp_path):
    with closing(ShippingStore(paths['shipping'])) as s:a,_,_=movement(s)
    def later(step):
        if step=='captured':
            with closing(ShippingStore(paths['shipping'])) as s:s.movements.save(a['value'],identifier=a['id'],revision=2,why='백업 후 취소',cancel=True)
    archive=point(paths,tmp_path/'backup',checkpoint=later)
    with closing(ShippingStore(paths['shipping'])) as s:assert s.movements.get(a['id'])['state']=='cancelled'
    restore(paths,archive)
    with closing(ShippingStore(paths['shipping'])) as s:assert s.movements.get(a['id'])==a


def test_explicit_app_upgrade_has_full_and_sqlite_prebackups(paths,tmp_path,monkeypatch):
    from shipping_launch import backup_before_upgrade,DatabaseChoice,open_repository
    from qa_company import remove_movement_profile_for_legacy
    from uni_data.api import MigrationRequired
    with closing(ShippingStore(paths['shipping'])) as s:
        remove_movement_profile_for_legacy(s.connection);s.connection.execute('PRAGMA user_version=12');s.connection.commit()
    before={k:digest(p) for k,p in paths.items()}
    with pytest.raises(MigrationRequired):open_repository(DatabaseChoice(paths['shipping']))
    choice=DatabaseChoice(paths['shipping'],upgrade=True)
    original=WorkspaceBackups.create
    monkeypatch.setattr(WorkspaceBackups,'create',lambda *a,**kw:(_ for _ in ()).throw(ShippingError('합성 보관 실패')))
    with pytest.raises(ShippingError):backup_before_upgrade(choice,paths)
    assert before=={k:digest(p) for k,p in paths.items()}
    monkeypatch.setattr(WorkspaceBackups,'create',original)
    archive=backup_before_upgrade(choice,paths)
    assert Path(archive).is_file() and before=={k:digest(p) for k,p in paths.items()}
    with closing(open_repository(choice)) as s:
        assert s.migration_backup.is_file() and not s.movements.list()
        import sqlite3
        with closing(sqlite3.connect(s.migration_backup)) as c:assert c.execute('PRAGMA user_version').fetchone()[0]==12
