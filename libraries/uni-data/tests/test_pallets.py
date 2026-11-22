"""Synthetic DB11: actual ledger, immutable originals, failures and legacy restore."""
from contextlib import closing
from copy import deepcopy
from io import BytesIO
from pathlib import Path
import hashlib,json,sqlite3,subprocess,sys,os
import pytest
from PIL import Image
from uni_data.shipping_store import ShippingStore,ShippingError,Shipment,Item,_check_database
from uni_data.pallets.documents import AJ_FIELDS
from uni_data.proof_files import ProofFile
from test_reference_data import customer_place,save_master


def fixture(s):
    customer,place=customer_place(s)
    return s.pallets.create_account('jiwoo',customer['id'],place['id'],'KPP','1100×1100')


def original():
    out=BytesIO();Image.new('RGB',(40,30),'white').save(out,format='PNG');b=out.getvalue()
    return ProofFile('합성 전표.png','image/png',b,hashlib.sha256(b).hexdigest())


def aj():
    v=dict.fromkeys(AJ_FIELDS,'');v.update(number='합성 AJ 1',pallet_type='아주 1100',sent_day='2026-11-22',quantity='12',direction='출고',sender='합성 발송처',destination='합성 도착처')
    return v


def save(p,a,kind,day,n,**kwargs):return p.save_entry(a['id'],kind,day,str(n),**kwargs)


def test_lifecycle_exact_day_end_and_reopen(tmp_path):
    path=tmp_path/'test.sqlite3'
    with closing(ShippingStore(path)) as s:
        p=s.pallets;a=fixture(s)
        assert not p.project(a['id'])['confirmed']
        save(p,a,'opening','2026-11-01',10);save(p,a,'out','2026-11-02',5);save(p,a,'return','2026-11-03',3)
        assert p.project(a['id'])['balance']==12
        assert p.project(a['id'],on_day='2026-11-01')['balance']==10
        # No invented intraday ordering: end of day remains nonnegative.
        save(p,a,'return','2026-11-02',12)
        assert p.project(a['id'])['balance']==0
        assert p.project(a['id'],on_day='2026-10-31')['balance'] is None
    with closing(ShippingStore(path)) as s:assert s.pallets.project(a['id'])['balance']==0


def test_negative_backdate_and_reason_rollback(tmp_path):
    with closing(ShippingStore(tmp_path/'test.sqlite3')) as s:
        p=s.pallets;a=fixture(s);opening=save(p,a,'opening','2026-11-01',10)
        save(p,a,'out','2026-11-20',10)
        with pytest.raises(ShippingError,match='2026-11-02'):save(p,a,'return','2026-11-02',11)
        assert len(p.entries())==2
        with pytest.raises(ShippingError,match='사유'):save(p,a,'opening','2026-11-01',1,identifier=opening['id'],revision=1)
        with pytest.raises(ShippingError,match='기초'):save(p,a,'opening','2026-11-01',10,identifier=opening['id'],revision=1,cancel=True,why='합성 취소')
        assert p.entry(opening['id'])==opening
        assert len(p.history(opening['id']))==1


@pytest.mark.parametrize('n',['','1O','-1','2.5','12판','1+2'])
def test_unknown_quantities_not_guessed(tmp_path,n):
    with closing(ShippingStore(tmp_path/'test.sqlite3')) as s:
        p=s.pallets;a=fixture(s)
        with pytest.raises(ShippingError):save(p,a,'opening','2026-11-01',n)
        assert not p.entries()


def test_zero_opening_adjust_scope_and_stale_writes(tmp_path):
    with closing(ShippingStore(tmp_path/'test.sqlite3')) as s:
        p=s.pallets;a=fixture(s);e=save(p,a,'opening','2026-11-01',0)
        assert p.project(a['id'])['confirmed'] and p.project(a['id'])['balance']==0
        save(p,a,'adjust','2026-11-02',3,direction=1,why='실물 확인')
        with pytest.raises(ShippingError):save(p,a,'adjust','2026-11-03',4,direction=-1,why='실물 확인')
        e=save(p,a,'opening','2026-11-01',1,identifier=e['id'],revision=1,why='정정')
        with pytest.raises(ShippingError,match='정정'):save(p,a,'opening','2026-11-01',2,identifier=e['id'],revision=1,why='정정')
        assert len(p.history(e['id']))==2
        with pytest.raises(ShippingError,match='동일한'):p.create_account('jiwoo',a['customer_id'],a['place_id'],'KPP','1100×1100')
        other=p.create_account('hyundai',a['customer_id'],a['place_id'],'KPP','1100×1100')
        assert not p.project(other['id'])['confirmed']


def test_inactive_returns_only_and_corrections(tmp_path):
    with closing(ShippingStore(tmp_path/'test.sqlite3')) as s:
        p=s.pallets;a=fixture(s);save(p,a,'opening','2026-11-01',10)
        r=s.references.get('places',a['place_id']);s.references.save('places',{k:r[k] for k in ('customer_id','name','address','contact','phone','memo')},identifier=r['id'],revision=r['revision'],active=False)
        save(p,a,'return','2026-11-02',2)
        with pytest.raises(ShippingError,match='회수만'):save(p,a,'out','2026-11-02',2)
        with pytest.raises(ShippingError):p.create_account('jiwoo',a['customer_id'],a['place_id'],'KPP','다른 규격')
        assert '사용 중지' in p.account_health(a)


def test_concurrent_writes_revalidate_latest_balance(tmp_path):
    path=tmp_path/'test.sqlite3'
    with closing(ShippingStore(path)) as s,closing(ShippingStore(path)) as second:
        p=s.pallets;a=fixture(s);save(p,a,'opening','2026-11-01',10)
        save(p,a,'return','2026-11-02',7)
        with pytest.raises(ShippingError):save(second.pallets,a,'return','2026-11-02',7)
        assert p.project(a['id'])['balance']==3


def test_aj_draft_ready_confirm_actual_correction_and_original(tmp_path):
    with closing(ShippingStore(tmp_path/'test.sqlite3')) as s:
        p=s.pallets
        with pytest.raises(ShippingError):p.save_document({})
        d=p.save_document({},files=[original()]);assert d['state']=='draft'
        with pytest.raises(ShippingError):p.save_document(aj(),state='ready')
        d=p.save_document(aj(),state='ready',company_id='jiwoo',identifier=d['id'],revision=1,why='원문 확인')
        d=p.confirm_document(d['id'],d['revision'],'12')
        assert '기재 수량 검수 미확인' not in p.document_health(d)
        d=p.confirm_document(d['id'],d['revision'],'11',actual=True,effective_day='2026-11-22',note='실제 수량 확인')
        assert '검수 수량과 실제 이동 수량 다름' in p.document_health(d)
        v=aj();v['quantity']='13'
        d=p.save_document(v,state='ready',company_id='jiwoo',identifier=d['id'],revision=d['revision'],why='수량 정정')
        assert any('재확인' in w for w in p.document_health(d))
        assert d['review']['quantity']=='12' and d['actual']['quantity']=='11'
        f=p.files(d['id'])[0];assert p.original(d['id'],f['id']).data==original().data
        p.retire_file(d['id'],f['id'],f['revision'],why='교체 필요')
        assert p.original(d['id'],f['id']).data==original().data and not p.files(d['id'])
        retained=p.files(d['id'],include_retired=True)[0]
        p.restore_file(d['id'],retained['id'],retained['revision'],why='사용 해제 취소')
        assert p.files(d['id'])[0]['revision']==3
        d=p.cancel_document(d['id'],d['revision'],why='전표 취소');assert d['state']=='cancelled'
        assert not p.entries() and not s.list()
        assert len(p.history(d['id']))>=7
        with pytest.raises(sqlite3.Error):s.connection.execute('DELETE FROM pallet_aj_revisions')


def test_operation_retry_does_not_duplicate(tmp_path):
    with closing(ShippingStore(tmp_path/'test.sqlite3')) as s:
        p=s.pallets;a=fixture(s);op='1'*32
        save(p,a,'opening','2026-11-01',2,operation_id=op)
        with pytest.raises(ShippingError,match='이미'):save(p,a,'opening','2026-11-01',2,operation_id=op)
        d=p.save_document(aj(),operation_id=op)
        with pytest.raises(ShippingError,match='이미'):p.save_document(aj(),operation_id=op)
        assert len(p.documents())==1 and len(p.entries())==1


def test_db10_migration_backup_and_failed_ddl(tmp_path,monkeypatch):
    from conftest import remove_pallet_extension
    from uni_data import Database,MigrationRequired
    path=tmp_path/'old.sqlite3'
    with closing(ShippingStore(path)) as s:
        record=s.save(Shipment(customer='기존 합성',shipping_company='jiwoo',items=[Item('원문','1O','박스')]))
        remove_pallet_extension(s.connection);s.connection.execute('PRAGMA user_version=10');s.connection.commit()
        before='\n'.join(s.connection.iterdump())
    with pytest.raises(MigrationRequired):Database(path)
    from uni_data.pallets import schema
    real=schema.create_schema
    def fail(c):c.execute('CREATE TABLE partial_test(v TEXT)');raise ShippingError('합성 전환 실패')
    monkeypatch.setattr(schema,'create_schema',fail)
    with pytest.raises(ShippingError):Database(path,upgrade=True)
    with sqlite3.connect(path) as c:assert '\n'.join(c.iterdump())==before
    monkeypatch.setattr(schema,'create_schema',real)
    with Database(path,upgrade=True) as db:
        assert db.metadata().version==11 and db.get(record.id)==record
        with sqlite3.connect(db.migration_backup) as c:assert '\n'.join(c.iterdump())==before


def test_old_restore_retains_pallet_original_and_history(tmp_path):
    from conftest import remove_pallet_extension
    path=tmp_path/'current.sqlite3';old=tmp_path/'old10.sqlite3'
    with closing(ShippingStore(old)) as s:
        remove_pallet_extension(s.connection);s.connection.execute('PRAGMA user_version=10');s.connection.commit()
    old_hash=hashlib.sha256(old.read_bytes()).hexdigest()
    with closing(ShippingStore(path)) as s:
        p=s.pallets;a=fixture(s);save(p,a,'opening','2026-11-01',10)
        d=p.save_document(aj(),state='ready',company_id='jiwoo',files=[original()]);history=p.history(d['id']);f=p.files(d['id'])[0]
        recovery=s.restore(old);assert recovery.is_file()
        assert s.pallets.document(d['id'])==d and s.pallets.history(d['id'])==history
        assert s.pallets.original(d['id'],f['id']).data==original().data
        assert s.pallets.project(a['id'])['balance']==10
        assert '연결 확인' in s.pallets.account_health(a)
    assert hashlib.sha256(old.read_bytes()).hexdigest()==old_hash


def test_new_backup_restore_hash_and_fresh_process(tmp_path):
    path=tmp_path/'current.sqlite3';backup=tmp_path/'saved.sqlite3'
    with closing(ShippingStore(path)) as s:
        p=s.pallets;a=fixture(s);save(p,a,'opening','2026-11-01',3)
        d=p.save_document(aj(),files=[original()]);s.backup(backup)
        save(p,a,'out','2026-11-02',2)
        recovery=s.restore(backup);assert s.pallets.project(a['id'])['balance']==3
        with closing(ShippingStore(recovery)) as before:assert before.pallets.project(a['id'])['balance']==5
    code='from uni_data.shipping_store import ShippingStore;from pathlib import Path;s=ShippingStore(Path(__import__("sys").argv[1]));assert s.pallets.project("'+a['id']+' ".strip())["balance"]==3;assert len(s.pallets.documents())==1;s.close()'
    subprocess.run([sys.executable,'-c',code,str(path)],check=True,env=os.environ.copy())


def test_cancelling_an_outbound_revalidates_later_returns(tmp_path):
    with closing(ShippingStore(tmp_path/'test.sqlite3')) as s:
        p=s.pallets;a=fixture(s);save(p,a,'opening','2026-11-01',0)
        out=save(p,a,'out','2026-11-02',5);ret=save(p,a,'return','2026-11-03',5)
        with pytest.raises(ShippingError,match='2026-11-03'):
            save(p,a,'out',out['day'],out['quantity'],identifier=out['id'],revision=1,cancel=True,why='취소 검증')
        assert p.entry(out['id'])==out
        save(p,a,'return',ret['day'],ret['quantity'],identifier=ret['id'],revision=1,cancel=True,why='잘못된 회수 취소')
        save(p,a,'out',out['day'],out['quantity'],identifier=out['id'],revision=1,cancel=True,why='잘못된 출고 취소')
        assert p.project(a['id'])['balance']==0
        assert len(p.entries())==3 and len(p.history(out['id']))==2


def test_attachment_validation_failure_rolls_back_everything(tmp_path):
    from dataclasses import replace
    with closing(ShippingStore(tmp_path/'test.sqlite3')) as s:
        p=s.pallets;bad=replace(original(),name='../outside.png')
        with pytest.raises(ShippingError):p.save_document(aj(),files=[bad])
        assert not p.documents() and not s.connection.execute('SELECT 1 FROM pallet_owners').fetchone()
        assert not s.connection.execute('SELECT 1 FROM pallet_events').fetchone()


def test_same_amount_is_not_an_automatic_merge_and_large_integer_exact(tmp_path):
    with closing(ShippingStore(tmp_path/'test.sqlite3')) as s:
        p=s.pallets;a=fixture(s);n=10**40
        save(p,a,'opening','2026-11-01',n)
        save(p,a,'out','2026-11-02',2);save(p,a,'out','2026-11-02',2)
        assert p.project(a['id'])['balance']==n+4 and len(p.entries())==3
        d=p.save_document(aj(),company_id='jiwoo');assert p.duplicate_documents(aj(),'jiwoo')==[d['id']]
        second=p.save_document(aj(),company_id='jiwoo');assert len(p.documents())==2


def test_confirmation_cannot_silently_use_changed_file_basis(tmp_path):
    with closing(ShippingStore(tmp_path/'test.sqlite3')) as s:
        p=s.pallets;d=p.save_document(aj(),company_id='jiwoo',state='ready',files=[original()]);basis=p.document_basis(d)
        f=p.files(d['id'])[0];p.retire_file(d['id'],f['id'],f['revision'],why='다른 창의 원본 교체')
        with pytest.raises(ShippingError,match='확인 중 원본'):p.confirm_document(d['id'],d['revision'],'12',expected_basis=basis)
        assert p.document(d['id'])['review'] is None


def test_equal_confirmed_integer_formats_do_not_report_quantity_difference(tmp_path):
    with closing(ShippingStore(tmp_path/'test.sqlite3')) as s:
        p=s.pallets;d=p.save_document(aj(),company_id='jiwoo',state='ready')
        d=p.confirm_document(d['id'],d['revision'],'12')
        d=p.confirm_document(d['id'],d['revision'],'0012',actual=True,effective_day='2026-11-22',note='확인한 수량')
        assert '검수 수량과 실제 이동 수량 다름' not in p.document_health(d)
        assert d['actual']['quantity']=='0012'
