from pathlib import Path
from contextlib import closing
import json,zipfile
import pytest
from shipping_store import ShippingStore,Shipment
from work_journal.store import JournalStore
from work_calendar.store import CalendarStore
from uni_data.drafts import DraftStore,draft_path
from workspace_backup.format import targets
from workspace_backup.service import WorkspaceBackups
from workspace_backup.restore import restore
from daily_backup import DailyBackups,read_archive,restore_pair


def seed_drafts(paths):
    for role,kind in [('shipping','shipment'),('journal','todo'),('calendar','event')]:
        with closing(DraftStore(paths[role],role)) as d:d.save(kind,{'text':'합성 '+role},basis={'record':None})


def hashes(paths):
    from daily_backup import digest
    from workspace_backup.format import expanded
    return {k:digest(p) if p.exists() else None for k,p in expanded(paths).items()}


@pytest.mark.parametrize('step',['prepared','shipping','journal','calendar','settings','shipping_drafts','journal_drafts','calendar_drafts','validated'])
def test_partial_restore_failure_rolls_back_all_seven(paths,tmp_path,step):
    from workspace_backup.restore import journal_path
    seed_drafts(paths);service=WorkspaceBackups(paths,tmp_path/'backups');archive=service.create(paths['settings'].read_bytes(),purpose='manual')['path']
    with closing(DraftStore(paths['shipping'],'shipping')) as d:d.save('kpp',{'quantity':'12?'},basis={'record':None})
    before=hashes(paths)
    def interrupt(value):
        if value==step:raise RuntimeError('synthetic restore failure')
    with pytest.raises(RuntimeError):restore(paths,archive,checkpoint=interrupt)
    assert hashes(paths)==before and not journal_path(paths).exists()


@pytest.mark.parametrize('standalone',[False,True])
def test_real_process_exit_then_fresh_process_recovers_drafts(paths,tmp_path,standalone):
    import subprocess,sys,os
    from daily_backup import digest
    from workspace_backup.restore import journal_path
    from workspace_backup.format import expanded
    seed_drafts(paths)
    archive=(DailyBackups(paths['shipping'],tmp_path/'backups').manual(paths['settings'].read_bytes()) if standalone else WorkspaceBackups(paths,tmp_path/'backups').create(paths['settings'].read_bytes(),purpose='manual'))['path']
    with closing(DraftStore(paths['shipping'],'shipping')) as d:d.save('kpp',{'quantity':'after'},basis={'record':None})
    before=hashes(paths)
    helper='''
import json,os,sys
from pathlib import Path
from shipping_store import ShippingStore
from workspace_backup.restore import restore,recover_pending
from daily_backup import restore_pair,recover_pending as recover_pair
p={k:Path(v) for k,v in json.loads(sys.argv[1]).items()};single=sys.argv[3]=='True'
def checkpoint(step):
    if step==('drafts.sqlite3' if single else 'journal_drafts'):os._exit(77)
if sys.argv[4]=='restore':
    if single:restore_pair(p['shipping'],p['settings'],sys.argv[2],checkpoint=checkpoint)
    else:restore(p,sys.argv[2],checkpoint=checkpoint)
else:
    assert (recover_pair(p['shipping'],p['settings']) if single else recover_pending(p))
    with __import__('contextlib').closing(ShippingStore(p['shipping'])) as s:assert s.connection.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
'''
    env={**os.environ,'PYTHONPATH':str(Path(__file__).resolve().parents[3]/'src/uni_ocr')}
    args=[sys.executable,'-c',helper,json.dumps({k:str(v) for k,v in paths.items()}),str(archive),str(standalone)]
    child=subprocess.run(args+['restore'],env=env,capture_output=True,timeout=40);assert child.returncode==77,child.stderr.decode(errors='replace')
    child=subprocess.run(args+['recover'],env=env,capture_output=True,timeout=40);assert child.returncode==0,child.stderr.decode(errors='replace')
    assert hashes(paths)==before


def test_before_restore_returns_to_absent_draft_state(paths,tmp_path):
    from workspace_backup.format import expanded
    seed_drafts(paths);service=WorkspaceBackups(paths,tmp_path/'backups');archive=service.create(paths['settings'].read_bytes(),purpose='manual')['path']
    for k,p in expanded(paths).items():
        if k.endswith('_drafts'):p.unlink()
    recovery=restore(paths,archive);assert all(p.exists() for k,p in expanded(paths).items() if k.endswith('_drafts'))
    restore(paths,recovery);assert not any(p.exists() for k,p in expanded(paths).items() if k.endswith('_drafts'))


def test_external_draft_writer_blocks_capture_and_keeps_previous(paths,tmp_path):
    import sqlite3
    seed_drafts(paths);service=WorkspaceBackups(paths,tmp_path/'backups');archive=service.create(paths['settings'].read_bytes(),purpose='manual')['path'];before=hashes(paths)
    with closing(DraftStore(paths['journal'],'journal')) as writer:
        writer.connection.execute('BEGIN IMMEDIATE')
        with pytest.raises(sqlite3.OperationalError):service.create(paths['settings'].read_bytes(),purpose='manual')
    assert hashes(paths)==before and service.verify(archive)
    assert len(list(service.root.glob('*.workdori-backup.zip')))==1


@pytest.mark.parametrize('fault',['hash','owner','format'])
def test_bad_draft_archive_never_changes_live_files(paths,tmp_path,fault):
    import hashlib,sqlite3
    seed_drafts(paths);service=WorkspaceBackups(paths,tmp_path/'backups');archive=service.create(paths['settings'].read_bytes(),purpose='manual')['path']
    with zipfile.ZipFile(archive) as z:members={n:z.read(n) for n in z.namelist()}
    m=json.loads(members['manifest.json']);name='journal_drafts.sqlite3';copy=tmp_path/'bad-draft.db';copy.write_bytes(members[name])
    if fault=='hash':members[name]+=b'corrupt'
    else:
        with closing(sqlite3.connect(copy)) as c:
            if fault=='owner':c.execute('UPDATE draft_meta SET owner_key=?',('0'*64,))
            else:c.execute('PRAGMA user_version=999')
            c.commit()
        members[name]=copy.read_bytes();m['files']['journal_drafts']=dict(size=len(members[name]),sha256=hashlib.sha256(members[name]).hexdigest())
    members['manifest.json']=json.dumps(m).encode();bad=tmp_path/'bad.zip'
    with zipfile.ZipFile(bad,'x') as z:
        for n,b in members.items():z.writestr(n,b)
    before=hashes(paths)
    with pytest.raises(Exception):restore(paths,bad)
    assert hashes(paths)==before


@pytest.mark.parametrize('single',[False,True])
def test_legacy1_recovery_journal_still_restores_original_scope(paths,tmp_path,single):
    from daily_backup import recover_pending as recover_pair,journal_folder
    from workspace_backup.restore import journal_path,recover_pending
    from workspace_backup.format import ROLES,NAMES
    seed_drafts(paths)
    point=(DailyBackups(paths['shipping'],tmp_path/'backups').manual(paths['settings'].read_bytes()) if single else WorkspaceBackups(paths,tmp_path/'backups').create(paths['settings'].read_bytes(),purpose='manual'))['path']
    paths['settings'].write_bytes(b'[synthetic]\nmodified=true\n');before=hashes(paths)
    class Interruption(BaseException):pass
    def stop(stage):
        if stage==('database.sqlite3' if single else 'shipping'):raise Interruption()
    with pytest.raises(Interruption):
        if single:restore_pair(paths['shipping'],paths['settings'],point,checkpoint=stop)
        else:restore(paths,point,checkpoint=stop)
    folder=journal_folder(paths['shipping']) if single else journal_path(paths);m=json.loads((folder/'journal.json').read_text(encoding='utf-8'));m['version']=1
    # Construct the exact old journal contract, including its original member scope.
    if single:m['files'].pop('drafts.sqlite3');(folder/'drafts.sqlite3').unlink()
    else:
        for role in list(m['paths']):
            if role not in ROLES:m['paths'].pop(role);m['old'].pop(role);(folder/NAMES[role]).unlink()
    (folder/'journal.json').write_text(json.dumps(m),encoding='utf-8')
    assert (recover_pair(paths['shipping'],paths['settings']) if single else recover_pending(paths))
    assert hashes(paths)==before and not folder.exists()


def test_standalone_wal_edit_after_capture_preserves_matching_draft_point(paths,tmp_path):
    import sqlite3
    with closing(ShippingStore(paths['shipping'])) as s,closing(DraftStore(paths['shipping'],'shipping')) as d:
        s.connection.execute('PRAGMA journal_mode=WAL');d.connection.execute('PRAGMA journal_mode=WAL')
        r=d.save('shipment',{'memo':'snapshot'},basis={'record':None});ship=s.get(s.list()[0]['id']);before=ship.memo;called=[]
        def edit(*_):
            if called:return
            called.append(True);ship.memo='after capture';s.save(ship)
            d.save('shipment',{'memo':'after capture'},basis={'record':None},identifier=r['id'],revision=r['revision'])
        archive=DailyBackups(s.path,tmp_path/'backups').manual(paths['settings'].read_bytes(),progress=edit)['path']
        stage=tmp_path/'snapshot';stage.mkdir();read_archive(archive,stage)
        with closing(ShippingStore(stage/'database.sqlite3')) as clone:assert clone.get(ship.id).memo==before
        with closing(DraftStore(s.path,'shipping',path=stage/'drafts.sqlite3',create=False)) as clone:assert clone.get(r['id'])==r
        assert d.get(r['id'])['payload']['memo']=='after capture' and s.get(ship.id).memo=='after capture'

def legacy_copy(source,target,*,workspace):
    with zipfile.ZipFile(source) as z:files={n:z.read(n) for n in z.namelist()}
    m=json.loads(files['manifest.json']);m['version']=1
    if workspace:
        for role in list(m['files']):
            if role.endswith('_drafts'):m['files'].pop(role);files.pop(role+'.sqlite3',None)
    else:m['files'].pop('drafts.sqlite3');files.pop('drafts.sqlite3',None)
    files['manifest.json']=json.dumps(m).encode()
    with zipfile.ZipFile(target,'x',compression=zipfile.ZIP_STORED) as z:
        for n,v in files.items():z.writestr(n,v)
    return target

def test_integrated2_roundtrip_and_legacy1_preserves_drafts(tmp_path):
    paths=targets(*(tmp_path/n for n in ('s.db','j.db','c.db','settings.ini')))
    with closing(ShippingStore(paths['shipping'])) as s:s.save(Shipment(customer='合成',shipping_company='jiwoo'))
    with closing(JournalStore(paths['journal'])):pass
    with closing(CalendarStore(paths['calendar'])):pass
    paths['settings'].write_bytes(b'[modules]\n')
    rows={}
    for role,kind in [('shipping','kpp'),('journal','entry'),('calendar','event')]:
        with closing(DraftStore(paths[role],role)) as d:rows[role]=d.save(kind,{'text':'합성 '+role,'missing':''},basis={'id':None})
    service=WorkspaceBackups(paths,tmp_path/'backups');point=service.create(paths['settings'].read_bytes(),purpose='manual')['path']
    assert service.verify(point)['version']==2
    with closing(DraftStore(paths['shipping'],'shipping')) as d:
        r=rows['shipping'];d.save('kpp',{'text':'after'},basis={'id':None},identifier=r['id'],revision=1)
    restore(paths,point)
    for role,r in rows.items():
        with closing(DraftStore(paths[role],role)) as d:assert d.get(r['id'])==r
    old=legacy_copy(point,tmp_path/'old.zip',workspace=True);restore(paths,old)
    for role,r in rows.items():
        with closing(DraftStore(paths[role],role)) as d:
            x=d.get(r['id']);assert x['payload']==r['payload'] and x['needs_recheck']==1

def test_standalone2_and_legacy1_keep_working_copy(tmp_path):
    db=tmp_path/'s.db';settings=tmp_path/'s.ini';settings.write_bytes(b'[modules]\n')
    with closing(ShippingStore(db)) as s:s.save(Shipment(customer='합성',shipping_company='jiwoo'))
    with closing(DraftStore(db,'shipping')) as d:r=d.save('shipment',{'customer':''},basis={'id':None})
    point=DailyBackups(db,tmp_path/'backups').manual(settings.read_bytes())['path']
    stage=tmp_path/'stage';stage.mkdir();assert read_archive(point,stage)['version']==2
    old=legacy_copy(point,tmp_path/'old.zip',workspace=False)
    restore_pair(db,settings,point)
    with closing(DraftStore(db,'shipping')) as d:assert d.get(r['id'])==r
    restore_pair(db,settings,old)
    with closing(DraftStore(db,'shipping')) as d:assert d.get(r['id'])['needs_recheck']==1
