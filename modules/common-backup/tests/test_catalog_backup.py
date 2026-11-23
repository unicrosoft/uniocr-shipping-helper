"""DB9 full restore and DB8 catalog carry-forward, synthetic workspaces only."""
from contextlib import closing
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest
from shipping_store import ShippingStore
from uni_data.catalog_data import PRODUCT_FIELDS, TABLE_ORDER
from uni_data.reference_data import MASTER_FIELDS
from workspace_backup.service import WorkspaceBackups
from workspace_backup.restore import restore
from daily_backup import DailyBackups, digest


def add(s):
    c=s.references.save('customers',dict.fromkeys(MASTER_FIELDS['customers'],'')|dict(name='합성 단가 거래처',business_number='0000000000'),state='ready')
    p=s.catalog.save('products',dict.fromkeys(PRODUCT_FIELDS,'')|dict(name='합성 제품',loading='72'),state='ready')
    v=s.catalog.save('prices',dict(customer_id=c['id'],product_id=p['id'],amount='12,345.125',tax='unknown',note='합성 현재 단가'),state='ready',expected=(1,1))
    return c,p,v


def snapshot(path):
    with closing(ShippingStore(path)) as s:
        return {name:[dict(r) for r in s.connection.execute('SELECT * FROM '+name+' ORDER BY rowid')] for name in TABLE_ORDER}


@pytest.mark.parametrize('legacy',[False,True])
def test_db8_restore_preserves_catalog_orphan_and_return(paths,tmp_path,legacy):
    with closing(ShippingStore(paths['shipping'],upgrade=True)) as s:
        from qa_company import remove_calculation_profile_for_legacy
        remove_calculation_profile_for_legacy(s.connection)
        for name in reversed(TABLE_ORDER):s.connection.execute('DROP TABLE '+name)
        s.connection.execute('PRAGMA user_version=8');s.connection.commit()
    service=DailyBackups(paths['shipping'],tmp_path/'backups') if legacy else WorkspaceBackups(paths,tmp_path/'backups')
    point=(service.manual(paths['settings'].read_bytes()) if legacy else service.create(paths['settings'].read_bytes(),purpose='manual'))['path']
    checksum=digest(point)
    with closing(ShippingStore(paths['shipping'],upgrade=True)) as s:c,p,v=add(s)
    before=snapshot(paths['shipping']);undo=restore(paths,point,legacy=legacy)
    assert snapshot(paths['shipping'])==before and digest(point)==checksum
    with closing(ShippingStore(paths['shipping'],upgrade=True)) as s:
        assert not any(r['id']==c['id'] for r in s.references.list('customers'))
        assert s.catalog.issues(s.catalog.get('prices',v['id']))==['거래처 연결 확인 필요']
        assert s.connection.execute('PRAGMA foreign_key_check').fetchall()==[]
    restore(paths,undo)
    assert snapshot(paths['shipping'])==before
    with closing(ShippingStore(paths['shipping'],upgrade=True)) as s:assert s.catalog.issues(s.catalog.get('prices',v['id']))==[]


def test_db9_backup_restore_full_comparison_and_fresh_process(paths,tmp_path):
    with closing(ShippingStore(paths['shipping'])) as s:c,p,v=add(s)
    before=snapshot(paths['shipping']);service=WorkspaceBackups(paths,tmp_path/'backups')
    point=service.create(paths['settings'].read_bytes(),purpose='manual')['path']
    with closing(ShippingStore(paths['shipping'])) as s:s.catalog.set_active('products',p['id'],1,False)
    changed=snapshot(paths['shipping']);undo=restore(paths,point)
    assert snapshot(paths['shipping'])==before
    env={**os.environ,'PYTHONUTF8':'1','PYTHONPATH':os.pathsep.join(str(Path(__file__).resolve().parents[3]/v) for v in ('libraries/uni-data/src','libraries/uniocr/src'))}
    code="from uni_data import Database;import sys,json;d=Database(sys.argv[1]);print(json.dumps(d.catalog.list('prices'),ensure_ascii=False));d.close()"
    result=subprocess.run([sys.executable,'-c',code,str(paths['shipping'])],env=env,capture_output=True,encoding='utf-8',timeout=30)
    assert result.returncode==0 and json.loads(result.stdout)==[v]
    restore(paths,undo);assert snapshot(paths['shipping'])==changed


def test_partial_restore_failure_rolls_back_catalog_and_other_modules(paths,tmp_path):
    with closing(ShippingStore(paths['shipping'])) as s:add(s)
    service=WorkspaceBackups(paths,tmp_path/'backups');point=service.create(paths['settings'].read_bytes(),purpose='manual')['path']
    with closing(ShippingStore(paths['shipping'])) as s:add_product=s.catalog.save('products',dict.fromkeys(PRODUCT_FIELDS,'')|dict(name='복원 전 보존'))
    before={k:digest(p) for k,p in paths.items()}
    def fail(step):
        if step=='shipping':raise RuntimeError('synthetic partial replacement')
    with pytest.raises(RuntimeError):restore(paths,point,checkpoint=fail)
    assert {k:digest(p) for k,p in paths.items()}==before
