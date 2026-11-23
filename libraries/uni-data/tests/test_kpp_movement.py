"""Synthetic-only movement persistence, migration, immutable history and failures."""
from contextlib import closing
from copy import deepcopy
from uuid import uuid4
import json,sqlite3,subprocess,sys,os
from pathlib import Path
import pytest
from uni_data.shipping_store import ShippingStore,ShippingError
from uni_data.api import Database,MigrationRequired
from uni_data.kpp_movement.schema import validate_data,TABLE_ORDER
from test_reference_data import customer_place
from uni_data.reference_data import MASTER_FIELDS


def deactivate(s,kind,r):
    s.references.save(kind,{k:r[k] for k in MASTER_FIELDS[kind]},identifier=r['id'],revision=r['revision'],active=False)


def seed(s,**changes):
    c,p=customer_place(s)
    return dict(day='2026-11-23',kind='out',company_id='jiwoo',customer_id=c['id'],place_id=p['id'],pallet_kind='KPP',size='1100',quantity='2',memo='원문 그대로\n  메모 ' ,**changes)


def old12(s):
    for t in reversed(TABLE_ORDER):s.connection.execute('DROP TABLE '+t)
    s.connection.execute('PRAGMA user_version=12');s.connection.commit()


def test_independent_lifecycle_and_exact_quantity(tmp_path):
    path=tmp_path/'test.sqlite3'
    with closing(ShippingStore(path)) as s:
        v=seed(s);v['kind']='return';v['quantity']='9'*100
        a=s.movements.save(v);assert not s.pallets.accounts() and not s.pallets.entries()
        key=uuid4().hex;v['memo']='정정';b=s.movements.save(v,identifier=a['id'],revision=1,why='메모 정정',operation_id=key)
        assert s.movements.save(v,identifier=a['id'],revision=1,why='메모 정정',operation_id=key)==b
        with pytest.raises(ShippingError):s.movements.save(dict(v,quantity='1'),identifier=a['id'],revision=1,why='메모 정정',operation_id=key)
        with pytest.raises(ShippingError):s.movements.save(v,identifier=a['id'],revision=1,why='충돌')
        b=s.movements.save(v,identifier=a['id'],revision=2,why='기록 취소',cancel=True)
        assert len(s.movements.list())==1 and b['state']=='cancelled'
        validate_data(s.connection);snapshot=s.movements.history(a['id'])
        with pytest.raises(sqlite3.IntegrityError):s.connection.execute("UPDATE kpp_movement_revisions SET at='changed'")
        s.connection.rollback()
    with closing(ShippingStore(path)) as s:assert s.movements.get(a['id'])==b and s.movements.history(a['id'])==snapshot
    code='from uni_data.api import Database; import sys; d=Database(sys.argv[1]); assert len(d.movements.list())==1; assert d.movements.list()[0]["state"]=="cancelled";d.close()'
    libraries=Path(__file__).resolve().parents[2]
    subprocess.run([sys.executable,'-c',code,str(path)],check=True,env=dict(os.environ,PYTHONPATH=os.pathsep.join(str(libraries/n/'src') for n in ('uni-data','uniocr'))))


@pytest.mark.parametrize('field,value',[('day','2026-02-30'),('kind','opening'),('company_id',''),('customer_id',''),('place_id',''),('pallet_kind',''),('size',''),('quantity','0'),('quantity','-1'),('quantity','1+2'),('quantity','1O'),('quantity','1'*101)])
def test_invalid_never_writes(tmp_path,field,value):
    with closing(ShippingStore(tmp_path/'test.db')) as s:
        v=seed(s);v[field]=value
        with pytest.raises(ShippingError):s.movements.save(v)
        assert not s.movements.list() and not s.pallets.entries()


def test_inactive_return_evidence_and_no_capacity(tmp_path):
    with closing(ShippingStore(tmp_path/'test.db')) as s:
        v=seed(s);a=s.movements.save(v);c=s.references.get('customers',v['customer_id']);deactivate(s,'customers',c)
        with pytest.raises(ShippingError):s.movements.save(v)
        with pytest.raises(ShippingError):s.movements.save(dict(v,kind='return',size='other'))
        with pytest.raises(ShippingError):s.movements.save(dict(v,kind='return',day='2026-11-22'))
        b=s.movements.save(dict(v,kind='return',quantity='100'));assert b['value']['quantity']=='100'
        s.movements.save(a['value'],identifier=a['id'],revision=1,why='출고 취소',cancel=True)
        with pytest.raises(ShippingError):s.movements.save(dict(v,kind='return'))
        assert len(s.movements.list())==2


def test_legacy_outgoing_evidence_does_not_create_accounts(tmp_path):
    with closing(ShippingStore(tmp_path/'test.db')) as s:
        v=seed(s);a=s.pallets.create_account(v['company_id'],v['customer_id'],v['place_id'],'KPP','1100')
        s.pallets.save_entry(a['id'],'opening','2026-11-01','0');s.pallets.save_entry(a['id'],'out','2026-11-02','2')
        p=s.references.get('places',v['place_id']);deactivate(s,'places',p)
        saved=s.movements.save(dict(v,kind='return',quantity='100'));assert saved['state']=='active'
        assert len(s.pallets.accounts())==1 and len(s.pallets.entries())==2


def test_migration_requires_opt_in_backup_and_preserves_legacy(tmp_path,monkeypatch):
    path=tmp_path/'old.db'
    with closing(ShippingStore(path)) as s:
        seed(s);old12(s);before='\n'.join(s.connection.iterdump())
    with pytest.raises(MigrationRequired):ShippingStore(path)
    with pytest.raises(MigrationRequired):Database(path)
    with closing(sqlite3.connect(path)) as c:assert '\n'.join(c.iterdump())==before
    original=ShippingStore.backup
    monkeypatch.setattr(ShippingStore,'backup',lambda *a:(_ for _ in ()).throw(ShippingError('합성 백업 실패')))
    with pytest.raises(ShippingError,match='백업 실패'):ShippingStore(path,upgrade=True)
    with closing(sqlite3.connect(path)) as c:assert '\n'.join(c.iterdump())==before
    monkeypatch.setattr(ShippingStore,'backup',original)
    with Database(path,upgrade=True) as d:
        assert d.metadata().version==13 and not d.movements.list()
        with closing(sqlite3.connect(d.migration_backup)) as c:assert '\n'.join(c.iterdump())==before


def test_direct_backup_restore_old_preserve_and_corruption(tmp_path):
    path=tmp_path/'test.db';legacy=tmp_path/'old.db';snapshot=tmp_path/'snapshot.db'
    with closing(ShippingStore(legacy)) as s:old12(s)
    with closing(ShippingStore(path)) as s:
        v=seed(s);a=s.movements.save(v);s.backup(snapshot)
        b=s.movements.save(dict(v,memo='새 메모'),identifier=a['id'],revision=1,why='메모')
        s.restore(legacy);assert s.movements.get(a['id'])==b and '연결 확인 필요' in s.movements.health(b)
        s.restore(snapshot);assert s.movements.get(a['id'])==a
        # Damage the projected head while leaving retained history intact.
        s.connection.execute("UPDATE kpp_movement_records SET day='2026-11-20'");s.connection.commit()
        with pytest.raises(ShippingError):s.backup(tmp_path/'broken.db')
        assert not (tmp_path/'broken.db').exists()


def test_failed_migration_ddl_rolls_back_with_backup(tmp_path,monkeypatch):
    from uni_data.kpp_movement import schema
    path=tmp_path/'old.db'
    with closing(ShippingStore(path)) as s:old12(s);before='\n'.join(s.connection.iterdump())
    def fail(c):
        c.execute('CREATE TABLE partial_movement(value TEXT)');raise ShippingError('합성 전환 실패')
    monkeypatch.setattr(schema,'create_schema',fail)
    with pytest.raises(ShippingError,match='전환 실패'):ShippingStore(path,upgrade=True)
    with closing(sqlite3.connect(path)) as c:assert '\n'.join(c.iterdump())==before
    backups=list(tmp_path.glob('before-movement-v13-*.sqlite3'));assert len(backups)==1
    with closing(sqlite3.connect(backups[0])) as c:assert '\n'.join(c.iterdump())==before


def test_old_names_remain_and_missing_master_does_not_destroy_correction(tmp_path):
    from uni_data.reference_data import MASTER_FIELDS
    with closing(ShippingStore(tmp_path/'test.db')) as s:
        v=seed(s);a=s.movements.save(v);p=s.references.get('places',v['place_id'])
        values={k:p[k] for k in MASTER_FIELDS['places']};values['address']='합성 변경 주소'
        s.references.save('places',values,identifier=p['id'],revision=p['revision'])
        b=s.movements.save(dict(v,memo='당시 값 보존'),identifier=a['id'],revision=1,why='메모 정정')
        assert b['parties']==a['parties'] and '연결 확인 필요' in s.movements.health(b)
        validate_data(s.connection)
