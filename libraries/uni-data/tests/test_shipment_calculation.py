"""Synthetic DB10 snapshots, migration, failure and actual process reopen."""
from contextlib import closing
from copy import deepcopy
from dataclasses import asdict
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import os

import pytest
from uni_data.shipping_store import ShippingStore, ShippingError, Shipment, Item, _check_database
from uni_data.api import Database, MigrationRequired
from uni_data.catalog_data import PRODUCT_FIELDS, PRICE_FIELDS
from uni_data.reference_data import MASTER_FIELDS
from uni_data import shipment_calculation as calc


def seed(s):
    customer=s.references.save('customers',dict.fromkeys(MASTER_FIELDS['customers'],'')|dict(name='합성 고객',business_number='0000000000'),state='ready')
    products=[];prices=[]
    for name,loading,amount in [('합성 A','40','15000'),('합성 B','80','8000')]:
        p=s.catalog.save('products',dict.fromkeys(PRODUCT_FIELDS,'')|dict(name=name,spec='합성 규격',unit='박스',loading=loading),state='ready')
        products.append(p)
        prices.append(s.catalog.save('prices',dict(customer_id=customer['id'],product_id=p['id'],amount=amount,tax='unknown',note='합성'),state='ready',expected=(customer['revision'],p['revision'])))
    r=Shipment(customer=customer['name'],shipping_company='jiwoo',items=[Item('원래 A','65','박스'),Item('원래 B','80','박스')],special='원문·특이사항 그대로')
    r.reference=s.references.select(r,customer_id=customer['id'])
    lines=[]
    for item,p in zip(r.items,products):
        l=calc.new_line(item);calc.choose(l,calc.selected(s,p['id'],customer['id']));calc.confirm(l,customer['id'],calc.draft(l));lines.append(l)
    r.items=[Item(**l['item']) for l in lines];r.calculation=dict(version=1,lines=lines,plan=None)
    return r,customer,products,prices


def change_price(s,price,amount):
    c=s.references.get('customers',price['customer_id']);p=s.catalog.get('products',price['product_id'])
    return s.catalog.save('prices',{f:price[f] for f in PRICE_FIELDS}|dict(amount=amount),identifier=price['id'],revision=price['revision'],state='ready',expected=(c['revision'],p['revision']))


def test_snapshot_save_price_changes_and_separate_process_reopen(tmp_path):
    path=tmp_path/'s.db'
    with closing(ShippingStore(path)) as s:
        r,c,ps,prices=seed(s);saved=s.save(r);original=asdict(saved);history=s.history(saved.id)
        change_price(s,prices[0],'20000')
        assert asdict(s.get(saved.id))==original and s.history(saved.id)==history
        assert calc.summary(saved.calculation,c['id'])==dict(boxes=145,pallets=2,loose=25,pending=0,loading_pending=0,groups={'unknown':'1615000'})
        saved.memo='메모만 수정';saved=s.save(saved)
        assert saved.calculation==original['calculation'] and asdict(saved)['items']==original['items']
        expected=asdict(saved)
    env=dict(os.environ,PYTHONPATH=os.pathsep.join((str(Path(__file__).resolve().parents[1]/'src'),str(Path(__file__).resolve().parents[2]/'uniocr/src'))),PYTHONUTF8='1')
    code='import json,sys;from dataclasses import asdict;from uni_data.shipping_store import ShippingStore; s=ShippingStore(sys.argv[1]); print(json.dumps(asdict(s.get(sys.argv[2])),ensure_ascii=False));s.close()'
    p=subprocess.run([sys.executable,'-c',code,str(path),saved.id],capture_output=True,text=True,encoding='utf-8',env=env,check=True)
    assert json.loads(p.stdout)==expected


def test_manual_amount_and_plan_keep_original_basis_after_quantity_change(tmp_path):
    with closing(ShippingStore(tmp_path/'s.db')) as s:
        r,c,_,_=seed(s);l=r.calculation['lines'][0]
        v=calc.draft(l)|dict(unit_price='14000',manual_amount='900000',manual_confirm=True,note='수기 정정')
        calc.confirm(l,c['id'],v);calc.set_plan(r.calculation,3,0,'직접 확인');r=s.save(r)
        prior=deepcopy(r.calculation);r.items[0].quantity='70';r.calculation['lines'][0]['item']['quantity']='70'
        assert calc.state(r.calculation['lines'][0],c['id'])=='입력 변경 · 계산 확인'
        assert not calc.plan_current(r.calculation,c['id'])
        assert calc.draft(r.calculation['lines'][0])['manual_amount']=='900000'
        r=s.save(r);assert r.calculation['lines'][0]['applied']['signature']['quantity']=='65'
        l=r.calculation['lines'][0];calc.confirm(l,c['id'],calc.draft(l));r=s.save(r)
        assert r.calculation['lines'][0]['applied']['calculated']=='980000'
        assert r.calculation['lines'][0]['applied']['final']=='900000'
        assert json.loads(s.history(r.id)[1]['before_json'])['calculation']==prior


def test_reorder_undo_trash_and_history_remain_consistent(tmp_path):
    with closing(ShippingStore(tmp_path/'s.db')) as s:
        r,c,_,_=seed(s);r=s.save(r);original=deepcopy(r.calculation)
        r.items.reverse();r.calculation['lines'].reverse();r=s.save(r)
        assert r.calculation['lines'][0]['key']==original['lines'][1]['key']
        removed=r.calculation['lines'].pop();item=r.items.pop();r=s.save(r)
        r.items.append(item);r.calculation['lines'].append(removed);r=s.save(r)
        before=deepcopy(r.calculation)
        r=s.set_trashed(r.id,r.version,True);r=s.set_trashed(r.id,r.version,False)
        assert r.calculation==before
        _check_database(s.connection)


def test_new_source_race_rejected_unchanged_historical_sources_allowed(tmp_path):
    with closing(ShippingStore(tmp_path/'s.db')) as s:
        r,c,ps,prices=seed(s);change_price(s,prices[0],'20000')
        with pytest.raises(ShippingError,match='変更|변경'):s.save(r)
        assert not s.list()
        calc.choose(r.calculation['lines'][0],calc.selected(s,ps[0]['id'],c['id']))
        calc.confirm(r.calculation['lines'][0],c['id'],calc.draft(r.calculation['lines'][0]));r=s.save(r)
        s.catalog.set_active('products',ps[0]['id'],ps[0]['revision'],False)
        r.memo='이전 단가 보존';r=s.save(r)
        assert r.calculation['lines'][0]['applied']['unit_price']=='20000'


def test_exact_large_decimal_zero_mixed_tax_and_unknown_quantities(tmp_path):
    with closing(ShippingStore(tmp_path/'s.db')) as s:
        r,c,_,_=seed(s);l=r.calculation['lines'][0]
        l['item']['quantity']='9999999999999999999999999999999999999999'
        amount='123456789012345678901234567890.123456789'
        calc.confirm(l,c['id'],dict(unit_price=amount,manual_amount='',note='',manual_confirm=True))
        assert l['applied']['calculated'].endswith('876543211')
        total=calc.exact_sum([l['applied']['final']]*100)
        from decimal import Decimal,localcontext
        with localcontext() as ctx:
            ctx.prec=300;assert Decimal(total)==Decimal(l['applied']['final'])*100
        l['item']['quantity']='0';calc.confirm(l,c['id'],dict(unit_price='0',manual_amount='',note='',manual_confirm=True))
        assert l['applied']['final']=='0'
        l['binding']['price']['tax']='included';calc.confirm(l,c['id'],calc.draft(l))
        r.calculation['lines'][1]['binding']['price']['tax']='excluded';calc.confirm(r.calculation['lines'][1],c['id'],calc.draft(r.calculation['lines'][1]))
        assert len(calc.summary(r.calculation,c['id'])['groups'])==2
        for q,u in [('2박스+낱개3','박스'),('','박스'),('10','개')]:
            with pytest.raises(ShippingError):calc.calculate(dict(l['item'],quantity=q,unit=u),l['binding'],'100')


def test_pending_invalid_input_and_legacy_free_text_can_save(tmp_path):
    with closing(ShippingStore(tmp_path/'s.db')) as s:
        r,c,_,_=seed(s);l=r.calculation['lines'][0]
        l['pending']=dict(unit_price='잘못 입력',manual_amount='미정',note='보존할 메모',manual_confirm=False)
        r=s.save(r);assert s.get(r.id).calculation['lines'][0]['pending']==l['pending']
        legacy=s.save(Shipment(customer='원래',shipping_company='jiwoo',items=[Item('원문','2박스+낱개3','미정')]))
        assert legacy.calculation is None and s.get(legacy.id).items[0].quantity=='2박스+낱개3'


def test_malformed_or_crossed_row_binding_fails_atomically(tmp_path):
    with closing(ShippingStore(tmp_path/'s.db')) as s:
        r,c,_,_=seed(s);saved=s.save(r);before=asdict(saved);hist=s.history(saved.id)
        for fault in ('duplicate','position','computed','version'):
            r=deepcopy(saved)
            if fault=='duplicate':r.calculation['lines'][1]['key']=r.calculation['lines'][0]['key']
            elif fault=='position':r.items.reverse()
            elif fault=='computed':r.calculation['lines'][0]['applied']['final']='1'
            else:r.calculation['version']=2
            with pytest.raises(ShippingError):s.save(r)
            assert asdict(s.get(saved.id))==before and s.history(saved.id)==hist
        s.connection.execute("CREATE TRIGGER fail_calc BEFORE UPDATE ON shipment_calculations BEGIN SELECT RAISE(ABORT,'synthetic'); END");s.connection.commit()
        saved.memo='실패';v=saved.version
        with pytest.raises(ShippingError):s.save(saved)
        assert saved.version==v and asdict(s.get(saved.id))==before and s.history(saved.id)==hist


def db9_fixture(path):
    with closing(ShippingStore(path)) as s:
        r=s.save(Shipment(customer='기존',shipping_company='jiwoo',items=[Item('원문','미정','')]))
        from conftest import remove_pallet_extension
        remove_pallet_extension(s.connection)
        s.connection.execute('DROP TABLE shipment_calculations');s.connection.execute('DROP TABLE shipment_calculation_meta')
        for row in s.connection.execute('SELECT id,before_json,after_json FROM history').fetchall():
            values=[]
            for raw in row[1:]:
                data=json.loads(raw) if raw else None
                if data is not None:data.pop('calculation',None)
                values.append(json.dumps(data,ensure_ascii=False) if data is not None else '')
            s.connection.execute('UPDATE history SET before_json=?,after_json=? WHERE id=?',(*values,row[0]))
        s.connection.execute('PRAGMA user_version=9');s.connection.commit()
    return r.id


def test_db9_explicit_migration_backup_and_failure_rollback(tmp_path,monkeypatch):
    path=tmp_path/'old.db';identifier=db9_fixture(path);original=path.read_bytes()
    with closing(sqlite3.connect(path)) as connection:original_dump=list(connection.iterdump())
    with pytest.raises(MigrationRequired):Database(path)
    assert path.read_bytes()==original
    original_create=calc.create_schema
    def fail(c):original_create(c);raise ShippingError('시험 전환 중단')
    monkeypatch.setattr(calc,'create_schema',fail)
    with pytest.raises(ShippingError,match='중단'):Database(path,upgrade=True)
    with closing(sqlite3.connect(path)) as c:
        assert c.execute('PRAGMA user_version').fetchone()[0]==9
        assert not c.execute("SELECT name FROM sqlite_master WHERE name='shipment_calculations'").fetchall()
    monkeypatch.setattr(calc,'create_schema',original_create)
    with Database(path,upgrade=True) as s:
        assert s.metadata().version==11 and s.get(identifier).calculation is None
        with closing(sqlite3.connect(s.migration_backup)) as connection:
            assert list(connection.iterdump())==original_dump
            assert connection.execute('PRAGMA user_version').fetchone()[0]==9
            assert connection.execute('PRAGMA integrity_check').fetchone()[0]=='ok'


def test_sqlite_backup_db10_restore_and_old_db9_restore(tmp_path):
    path=tmp_path/'s.db';old=tmp_path/'db9.sqlite3';old_id=db9_fixture(old);old_bytes=old.read_bytes()
    with closing(ShippingStore(path)) as s:
        r,c,_,_=seed(s);r=s.save(r);before=asdict(r);backup=s.backup(tmp_path/'db10.sqlite3')
        r.memo='変更';s.save(r);s.restore(backup)
        assert asdict(s.get(r.id))==before
        s.restore(old);assert s.get(old_id).calculation is None
        assert s.connection.execute('PRAGMA user_version').fetchone()[0]==11
        assert old.read_bytes()==old_bytes


def test_manual_plan_rechecks_changed_pallet_kind_and_size_after_confirmation(tmp_path):
    with closing(ShippingStore(tmp_path/'s.db')) as s:
        r,c,ps,_=seed(s);calc.set_plan(r.calculation,3,0,'기존 수기 준비');r=s.save(r)
        assert calc.plan_current(r.calculation,c['id']);previous=deepcopy(r.calculation['plan'])
        p=ps[0]
        s.catalog.save('products',{f:p[f] for f in PRODUCT_FIELDS}|dict(pallet_kind='합성 KPP',pallet_size='1000 × 1000'),identifier=p['id'],revision=p['revision'],state='ready')
        assert calc.plan_current(s.get(r.id).calculation,c['id']) # No background update from current master.
        line=r.calculation['lines'][0];calc.choose(line,calc.selected(s,p['id'],c['id']));calc.confirm(line,c['id'],calc.draft(line))
        r=s.save(r)
        assert calc.summary(r.calculation,c['id'])['pending']==0
        assert r.calculation['plan']==previous and not calc.plan_current(r.calculation,c['id'])
