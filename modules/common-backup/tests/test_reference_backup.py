"""DB8 masters, original DB7 archives, atomic restore and separate-process reopen."""
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys

import pytest
from shipping_store import ShippingStore, Shipment
from daily_backup import DailyBackups, restore_pair, digest
from workspace_backup.service import WorkspaceBackups
from workspace_backup.restore import restore
from uni_data.reference_data import MASTER_FIELDS


def add_master(store):
    values = dict.fromkeys(MASTER_FIELDS['customers'], '')
    values.update(name='합성 기준 거래처', business_number='1234567890')
    return store.references.save('customers', values, state='ready')


def inspect(path):
    with closing(ShippingStore(path)) as s:
        return {'records': [s.get(row['id']).customer for row in s.list()],
                'customers':s.references.list('customers'),
                'history':[dict(r) for r in s.connection.execute('SELECT * FROM reference_events ORDER BY id')]}


def make7(paths):
    from qa_company import remove_reference_profile_for_legacy
    with closing(ShippingStore(paths['shipping'])) as s:
        remove_reference_profile_for_legacy(s.connection)
        s.connection.execute('PRAGMA user_version=7');s.connection.commit()


def test_db8_full_backup_restore_return_and_process_reopen(paths, tmp_path):
    with closing(ShippingStore(paths['shipping'])) as s: customer=add_master(s)
    before=inspect(paths['shipping'])
    service=WorkspaceBackups(paths,tmp_path/'backups')
    point=service.create(paths['settings'].read_bytes(),purpose='manual')['path']
    with closing(ShippingStore(paths['shipping'])) as s:
        r=s.references.get('customers',customer['id']); values={k:r[k] for k in MASTER_FIELDS['customers']};values['name']='변경된 합성'
        s.references.save('customers',values,identifier=r['id'],revision=r['revision'])
        s.save(Shipment(customer='새 출고',shipping_company='jiwoo'))
    changed=inspect(paths['shipping'])
    recovery=restore(paths,point)
    assert inspect(paths['shipping'])==before
    env={**os.environ,'PYTHONPATH':os.pathsep.join(str(Path(__file__).resolve().parents[3]/v) for v in ('libraries/uni-data/src','libraries/uniocr/src')),'PYTHONUTF8':'1'}
    code="from uni_data.shipping_store import ShippingStore;import sys,json;s=ShippingStore(sys.argv[1]);print(json.dumps(s.references.list('customers'),ensure_ascii=False));s.close()"
    result=subprocess.run([sys.executable,'-c',code,str(paths['shipping'])],env=env,capture_output=True,encoding='utf-8',timeout=30)
    assert result.returncode==0 and json.loads(result.stdout)==before['customers']
    restore(paths,recovery);assert inspect(paths['shipping'])==changed


@pytest.mark.parametrize('legacy',[False,True])
def test_db7_archive_keeps_current_masters_without_linking(paths,tmp_path,legacy):
    make7(paths)
    service=DailyBackups(paths['shipping'],tmp_path/'backups') if legacy else WorkspaceBackups(paths,tmp_path/'backups')
    point=(service.manual(paths['settings'].read_bytes()) if legacy else service.create(paths['settings'].read_bytes(),purpose='manual'))['path']
    archive_hash=digest(point)
    with closing(ShippingStore(paths['shipping'],upgrade=True)) as s:
        customer=add_master(s)
        s.save(Shipment(customer='현시점 추가 출고',shipping_company='jiwoo'))
    before=inspect(paths['shipping'])
    recovery=restore(paths,point,legacy=legacy)
    after=inspect(paths['shipping'])
    assert after['customers']==before['customers'] and after['history']==before['history']
    assert '현시점 추가 출고' not in after['records'] and digest(point)==archive_hash
    with closing(ShippingStore(paths['shipping'],upgrade=True)) as s:
        assert all(s.get(row['id']).reference['customer_id'] is None for row in s.list())
    restore(paths,recovery);assert inspect(paths['shipping'])==before


def test_db7_prepared_restore_failure_rolls_back_current_full_bytes(paths,tmp_path):
    make7(paths);service=WorkspaceBackups(paths,tmp_path/'backups')
    point=service.create(paths['settings'].read_bytes(),purpose='manual')['path']
    with closing(ShippingStore(paths['shipping'],upgrade=True)) as s:add_master(s)
    before={k:digest(p) for k,p in paths.items()}
    def fail(step):
        if step=='shipping':raise RuntimeError('synthetic partial replacement')
    with pytest.raises(RuntimeError):restore(paths,point,checkpoint=fail)
    assert {k:digest(p) for k,p in paths.items()}==before
