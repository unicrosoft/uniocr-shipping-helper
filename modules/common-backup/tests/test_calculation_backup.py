"""DB10 calculation and original evidence in legacy/full backup formats."""
from contextlib import closing
from copy import deepcopy
from dataclasses import asdict
from hashlib import sha256
from io import BytesIO
import json,os,subprocess,sys
from pathlib import Path

import pytest
from PIL import Image
from shipping_store import ShippingStore,Shipment,Item
from uni_data import shipment_calculation as calc
from uni_data.catalog_data import PRODUCT_FIELDS
from uni_data.reference_data import MASTER_FIELDS
from proof_files import ProofFile
from uni_data import proof_storage
from daily_backup import DailyBackups,digest
from workspace_backup.service import WorkspaceBackups
from workspace_backup.restore import restore
from work_calendar.store import CalendarStore
from work_journal.store import JournalStore
from test_workspace import dumps


def seed(s):
    c=s.references.save('customers',dict.fromkeys(MASTER_FIELDS['customers'],'')|dict(name='합성 계산 고객',business_number='0000000000'),state='ready')
    p=s.catalog.save('products',dict.fromkeys(PRODUCT_FIELDS,'')|dict(name='합성 제품',unit='박스',loading='40'),state='ready')
    price=s.catalog.save('prices',dict(customer_id=c['id'],product_id=p['id'],amount='15000.125',tax='unknown',note=''),state='ready',expected=(1,1))
    r=Shipment(customer=c['name'],shipping_company='jiwoo',items=[Item('합성 제품','65','박스')],memo='수기·원문 보존')
    r.reference=s.references.select(r,customer_id=c['id']);line=calc.new_line(r.items[0]);calc.choose(line,calc.selected(s,p['id'],c['id']))
    calc.confirm(line,c['id'],dict(unit_price='14000',manual_amount='900000',note='수기값 보존',manual_confirm=True))
    r.items=[Item(**line['item'])];r.calculation=dict(version=1,lines=[line],plan=None);calc.set_plan(r.calculation,2,0,'수기 준비')
    r=s.save(r)
    raw=BytesIO();Image.new('RGB',(50,50),'white').save(raw,format='PNG');raw=raw.getvalue()
    proof=proof_storage.add(s,r,'statement',[ProofFile('합성 증빙.png','image/png',raw,sha256(raw).hexdigest())])[0]
    return r,proof,raw


@pytest.mark.parametrize('legacy',[False,True])
def test_calculation_proof_backup_restore_and_fresh_process(paths,tmp_path,legacy):
    with closing(ShippingStore(paths['shipping'])) as s:r,proof,raw=seed(s);expected=asdict(r);history=s.history(r.id)
    j=JournalStore(paths['journal']);j.set_done(j.todos()[0]['id'],True);j.close()
    cal=CalendarStore(paths['calendar']);occ=cal.occurrences('2026-01-01','2026-01-31')[0];cal.set_done(occ,True);cal.close()
    before=dumps(paths)
    service=DailyBackups(paths['shipping'],tmp_path/'backup') if legacy else WorkspaceBackups(paths,tmp_path/'backup')
    point=(service.manual(paths['settings'].read_bytes()) if legacy else service.create(paths['settings'].read_bytes(),purpose='manual'))['path'];checksum=digest(point)
    with closing(ShippingStore(paths['shipping'])) as s:r=s.get(r.id);r.memo='변경';s.save(r)
    changed=dumps(paths);undo=restore(paths,point,legacy=legacy)
    with closing(ShippingStore(paths['shipping'])) as s:
        assert asdict(s.get(r.id))==expected and s.history(r.id)==history
        assert proof_storage.load(s,r.id,proof).data==raw
    after=dumps(paths);assert after['shipping']==before['shipping']
    assert after['journal']==before['journal'] and after['calendar']==before['calendar'] and digest(point)==checksum
    env=dict(os.environ,PYTHONUTF8='1',PYTHONPATH=os.pathsep.join(str(Path(__file__).resolve().parents[3]/p) for p in ('libraries/uni-data/src','libraries/uniocr/src')))
    code='from uni_data import Database;import sys,json;from dataclasses import asdict;d=Database(sys.argv[1]);print(json.dumps(asdict(d.get(sys.argv[2])),ensure_ascii=False));d.close()'
    child=subprocess.run([sys.executable,'-c',code,str(paths['shipping']),r.id],capture_output=True,encoding='utf-8',env=env,timeout=30)
    assert child.returncode==0 and json.loads(child.stdout)==expected
    restore(paths,undo);assert dumps(paths)['shipping']==changed['shipping']


def test_partial_restore_rolls_back_calculations_and_every_other_module(paths,tmp_path):
    with closing(ShippingStore(paths['shipping'])) as s:r,_,_=seed(s)
    point=WorkspaceBackups(paths,tmp_path/'backup').create(paths['settings'].read_bytes(),purpose='manual')['path']
    with closing(ShippingStore(paths['shipping'])) as s:
        r=s.get(r.id);r.calculation['lines'][0]['pending']=dict(unit_price='미정',manual_amount='',note='실패시 보존',manual_confirm=True);s.save(r)
    before={k:digest(p) for k,p in paths.items()}
    def fail(step):
        if step=='journal':raise RuntimeError('synthetic interruption after shipping replacement')
    with pytest.raises(RuntimeError):restore(paths,point,checkpoint=fail)
    assert {k:digest(p) for k,p in paths.items()}==before


@pytest.mark.parametrize('legacy',[False,True])
def test_old_db9_archive_restores_its_catalog_without_today_calculation(paths,tmp_path,legacy):
    from qa_company import remove_calculation_profile_for_legacy
    with closing(ShippingStore(paths['shipping'],upgrade=True)) as s:
        r,_,_=seed(s);remove_calculation_profile_for_legacy(s.connection);s.connection.execute('PRAGMA user_version=9');s.connection.commit()
        archived_price=s.catalog.list('prices')
    service=DailyBackups(paths['shipping'],tmp_path/'backup') if legacy else WorkspaceBackups(paths,tmp_path/'backup')
    point=(service.manual(paths['settings'].read_bytes()) if legacy else service.create(paths['settings'].read_bytes(),purpose='manual'))['path']
    checksum=digest(point)
    with closing(ShippingStore(paths['shipping'],upgrade=True)) as s:
        r=s.get(r.id);new=calc.new_line(r.items[0]);new['pending']=dict(unit_price='999',manual_amount='',note='현재 자료',manual_confirm=True)
        r.calculation=dict(version=1,lines=[new],plan=None);s.save(r)
    undo=restore(paths,point,legacy=legacy)
    with closing(ShippingStore(paths['shipping'],upgrade=True)) as s:
        assert s.get(r.id).calculation is None and s.catalog.list('prices')==archived_price
        assert s.connection.execute('PRAGMA user_version').fetchone()[0]==13
    assert digest(point)==checksum
    restore(paths,undo)
    with closing(ShippingStore(paths['shipping'],upgrade=True)) as s:assert s.get(r.id).calculation['lines'][0]['pending']['note']=='현재 자료'


def test_full_preupgrade_point_precedes_db9_to10_and_keeps_all_roles(paths,tmp_path):
    from qa_company import remove_calculation_profile_for_legacy
    from shipping_launch import backup_before_upgrade,DatabaseChoice,open_repository
    from workspace_backup.format import read_archive,NAMES
    import sqlite3
    with closing(ShippingStore(paths['shipping'])) as s:
        remove_calculation_profile_for_legacy(s.connection);s.connection.execute('PRAGMA user_version=9');s.connection.commit()
    before=dumps(paths);hashes={k:digest(p) for k,p in paths.items()}
    choice=DatabaseChoice(paths['shipping'],upgrade=True)
    point=backup_before_upgrade(choice,paths)
    assert {k:digest(p) for k,p in paths.items()}==hashes
    folder=tmp_path/'read-preupgrade';folder.mkdir();metadata=read_archive(point,folder)
    with closing(sqlite3.connect(folder/NAMES['shipping'])) as c:
        assert c.execute('PRAGMA user_version').fetchone()[0]==9
        assert '\n'.join(c.iterdump())==before['shipping']
    assert metadata['files']['journal'] and metadata['files']['calendar'] and metadata['files']['settings']
    with closing(open_repository(choice)) as s:
        assert s.connection.execute('PRAGMA user_version').fetchone()[0]==13 and s.migration_backup.exists()
    assert all(dumps(paths)[k]==before[k] for k in ('journal','calendar','settings'))
