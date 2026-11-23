"""DB12 synthetic sales lifecycle, independent of Qt, apps and OCR engines."""
from contextlib import closing
from copy import deepcopy
from dataclasses import asdict
import hashlib,json,sqlite3,subprocess,sys,os
from pathlib import Path
import pytest
from uni_data.shipping_store import ShippingStore,ShippingError,Shipment,Item
from uni_data import shipment_calculation as calc
from uni_data.sales.schema import TABLE_ORDER,validate_data
from uni_data.sales.common import validate,fingerprint
from uni_data.reference_data import MASTER_FIELDS
from test_reference_data import save_master


def seed(s,*,quantity='65',price='14000',manual='900000',place=False):
    c=save_master(s,'customers',name='합성 판매 거래처',business_number='0000000000')
    r=Shipment(customer=c['name'],shipping_company='jiwoo',loading_date='2026-11-24',unloading_date='2026-11-25',items=[Item('합성 종이컵',quantity,'박스','6.5온스','품목 원문')],memo='보존할 출고 메모')
    r.reference=s.references.select(r,customer_id=c['id'])
    if price:
        l=calc.new_line(r.items[0]);calc.confirm(l,c['id'],dict(unit_price=price,manual_amount=manual,note='당시 수기 금액 확인',manual_confirm=True),customer={k:c[k]for k in calc.CUSTOMER})
        r.calculation=dict(version=1,lines=[l],plan=None)
    return s.save(r),c


def confirmed(s,r):
    v=s.sales.candidate(r.id);v['day']='2026-11-22';return s.sales.save(v,confirm=True)


def old11(path):
    with closing(ShippingStore(path))as s:
        r,c=seed(s)
        from uni_data.kpp_movement.schema import TABLE_ORDER as MOVEMENTS
        for t in reversed(MOVEMENTS):s.connection.execute('DROP TABLE '+t)
        for t in reversed(TABLE_ORDER):s.connection.execute('DROP TABLE '+t)
        s.connection.execute('PRAGMA user_version=11');s.connection.commit()
        return r,c


def test_candidate_and_full_lifecycle_reopen(tmp_path):
    path=tmp_path/'test.sqlite3'
    with closing(ShippingStore(path))as s:
        r,c=seed(s);before=asdict(s.get(r.id));v=s.sales.candidate(r.id)
        assert v['day']==''and v['parties']['place_id']==''and v['lines'][0]['unit_price']=='14000'
        draft=s.sales.save(v);assert draft['value']['state']=='draft'and s.sales.summary()['confirmed']==0
        v=draft['value'];v['day']='2026-11-22';sale=s.sales.save(v,identifier=draft['id'],revision=1,confirm=True)
        assert sale['value']['lines'][0]['calculated']=='910000'and sale['value']['lines'][0]['final']=='900000'
        assert s.sales.summary()['groups'][0]['amount']=='900000'and s.sales.summary()['boxes']==65
        assert asdict(s.get(r.id))==before and all(t.state=='pending'for t in s.get(r.id).tasks)
        expected=deepcopy(sale)
    with closing(ShippingStore(path))as s:assert s.sales.get(sale['id'])==expected and len(s.sales.history(sale['id']))==2


def test_explicit_date_missing_values_and_legacy_links(tmp_path):
    with closing(ShippingStore(tmp_path/'test.db'))as s:
        r,c=seed(s);v=s.sales.candidate(r.id)
        with pytest.raises(ShippingError,match='판매일'):s.sales.save(v,confirm=True)
        raw=s.save(Shipment(customer='연결 없는 기존 고객',shipping_company='jiwoo',items=[Item('원문 품목','1O','박스')]))
        v=s.sales.candidate(raw.id);v['day']='2026-11-22';draft=s.sales.save(v)
        with pytest.raises(ShippingError,match='연결|명시'):s.sales.save(draft['value'],identifier=draft['id'],revision=1,confirm=True)
        assert draft['value']['lines'][0]['quantity']=='1O'and draft['value']['lines'][0]['final']==''


@pytest.mark.parametrize('q',['','1O','2박스+낱개3','-1','1.5'])
def test_unclear_quantity_not_guessed(tmp_path,q):
    with closing(ShippingStore(tmp_path/'test.db'))as s:
        r,c=seed(s,quantity=q,price='');v=s.sales.candidate(r.id);v['day']='2026-11-22';v['lines'][0]['unit_price']='1'
        d=s.sales.save(v)
        with pytest.raises(ShippingError):s.sales.save(d['value'],identifier=d['id'],revision=1,confirm=True)
        assert s.sales.get(d['id'])==d


def test_zero_unknown_tax_and_exact_decimals(tmp_path):
    with closing(ShippingStore(tmp_path/'test.db'))as s:
        r,c=seed(s,quantity='0',price='0',manual='');sale=confirmed(s,r)
        assert sale['value']['lines'][0]['final']=='0'and s.sales.summary()['groups'][0]['tax']=='unknown'
        v=sale['value'];v['lines'][0].update(quantity='9'*45,unit_price='0.01',manual_amount='')
        d=s.sales.save(v,identifier=sale['id'],revision=1,confirm=True,why='명시 수량 대조')
        assert d['value']['lines'][0]['final']=='9'*43+'.99'


def test_current_prices_and_unrelated_changes_never_modify_sales(tmp_path):
    with closing(ShippingStore(tmp_path/'test.db'))as s:
        r,c=seed(s);sale=confirmed(s,r);first=deepcopy(sale);latest=s.get(r.id);latest.memo='관계없는 메모';latest.driver='기사 변경';s.save(latest)
        assert s.sales.health(sale['value'])==''and s.sales.get(sale['id'])==first
        latest=s.get(r.id);latest.items[0].quantity='70';latest.calculation['lines'][0]['item']=asdict(latest.items[0]);s.save(latest)
        assert '원출고 변경'in s.sales.health(sale['value'])and s.sales.summary()['groups'][0]['amount']=='900000'
        assert s.sales.get(sale['id'])==first


def test_new_confirmation_stale_source_and_manual_recheck(tmp_path):
    with closing(ShippingStore(tmp_path/'test.db'))as s:
        r,c=seed(s);v=s.sales.candidate(r.id);v['day']='2026-11-22'
        current=s.get(r.id);current.items[0].quantity='70';current.calculation['lines'][0]['item']=asdict(current.items[0]);s.save(current)
        with pytest.raises(ShippingError,match='원출고|근거'):s.sales.save(v,confirm=True)
        oldline=deepcopy(v['lines']);v=s.sales.recheck(v);assert v['lines']==oldline
        a=s.sales.save(v,confirm=True);assert a['value']['lines'][0]['quantity']=='65'and s.get(r.id).items[0].quantity=='70'


def test_duplicate_and_optimistic_revision_and_operation(tmp_path):
    with closing(ShippingStore(tmp_path/'test.db'))as s:
        r,c=seed(s);v=s.sales.candidate(r.id);v['day']='2026-11-22';op='a'*32
        a=s.sales.save(v,confirm=True,operation_id=op)
        with pytest.raises(ShippingError,match='이력'):s.sales.save(v,confirm=True)
        with pytest.raises(ShippingError,match='변경'):s.sales.save(a['value'],identifier=a['id'],revision=0,confirm=True,why='대조')
        with pytest.raises(ShippingError,match='이미 처리'):s.sales.save(a['value'],identifier=a['id'],revision=1,confirm=True,why='대조',operation_id=op)
        assert s.sales.get(a['id'])==a


def test_correction_cancel_reactivate_same_id_preserves_all_history(tmp_path):
    with closing(ShippingStore(tmp_path/'test.db'))as s:
        r,c=seed(s);before=asdict(r);a=confirmed(s,r);v=deepcopy(a['value']);v['lines'][0]['manual_amount']='950000'
        with pytest.raises(ShippingError,match='사유'):s.sales.save(v,identifier=a['id'],revision=1,confirm=True)
        b=s.sales.save(v,identifier=a['id'],revision=1,confirm=True,why='수기 금액 대조');cancel=s.sales.cancel(b['id'],2,'판매 기록 취소')
        v=deepcopy(cancel['value']);v['state']='draft'
        with pytest.raises(ShippingError,match='다시 검수'):s.sales.save(v,identifier=a['id'],revision=3,confirm=True,why='다시 확인')
        draft=s.sales.save(v,identifier=a['id'],revision=3,reopen=True,why='취소 후 재검수')
        with pytest.raises(ShippingError,match='대조'):s.sales.save(draft['value'],identifier=a['id'],revision=4,confirm=True,why='재확정')
        reviewed=s.sales.recheck(draft['value']);final=s.sales.save(reviewed,identifier=a['id'],revision=4,confirm=True,why='전체 품목 재확인')
        assert final['id']==a['id']and s.sales.summary()['confirmed']==1
        h=s.sales.history(a['id']);assert [r['action']for r in h]==['판매 확정','정정','취소','다시 검수','재확정']
        assert h[0]['value']==a['value']and h[1]['value']['lines'][0]['final']=='950000'
        assert asdict(s.get(r.id))==before


def test_inactive_master_blocks_new_not_historical_correction(tmp_path):
    with closing(ShippingStore(tmp_path/'test.db'))as s:
        r,c=seed(s);a=confirmed(s,r);s.references.save('customers',{k:c[k]for k in MASTER_FIELDS['customers']},identifier=c['id'],revision=c['revision'],active=False)
        v=deepcopy(a['value']);v['memo']='과거 확인 정정';b=s.sales.save(v,identifier=a['id'],revision=1,confirm=True,why='이전 기록 정정')
        cancelled=s.sales.cancel(a['id'],b['revision'],'취소');v=deepcopy(cancelled['value']);v['state']='draft';v=s.sales.recheck(v)
        with pytest.raises(ShippingError,match='사용 중'):s.sales.save(v,identifier=a['id'],revision=cancelled['revision'],reopen=True,confirm=True,why='재확정')
        r2=s.save(Shipment(customer=c['name'],shipping_company='jiwoo',items=[Item('두번째','1','박스')]))
        # A detached legacy draft remains storable; it cannot become a sale by name.
        d=s.sales.save(s.sales.candidate(r2.id));assert d['value']['state']=='draft'


def test_failures_rollback_and_immutable_revisions(tmp_path):
    with closing(ShippingStore(tmp_path/'test.db'))as s:
        r,c=seed(s);a=confirmed(s,r);s.connection.execute("CREATE TRIGGER fail_sales BEFORE INSERT ON sales_events BEGIN SELECT RAISE(ABORT,'synthetic'); END");s.connection.commit()
        with pytest.raises(ShippingError,match='저장하지'):s.sales.cancel(a['id'],1,'합성 취소')
        assert s.sales.get(a['id'])==a and len(s.sales.history(a['id']))==1
        for sql in ['UPDATE sales_revisions SET action=action','DELETE FROM sales_revisions','DELETE FROM sales_events']:
            with pytest.raises(sqlite3.DatabaseError):s.connection.execute(sql)
            s.connection.rollback()
        validate_data(s.connection)


def test_company_tax_subtotals_paging_and_search(tmp_path):
    with closing(ShippingStore(tmp_path/'test.db'))as s:
        r,c=seed(s);a=confirmed(s,r)
        r2=s.save(Shipment(customer=c['name'],shipping_company='hyundai',items=[Item('합성 상조용품','2','박스')]))
        r2.reference=s.references.select(r2,customer_id=c['id']);r2=s.save(r2)
        v=s.sales.candidate(r2.id);v['day']='2026-11-22';v['lines'][0].update(unit_price='100',tax='included');s.sales.save(v,confirm=True)
        totals=s.sales.summary(on_day='2026-11-22');assert totals['confirmed']==2 and len(totals['groups'])==2
        assert len(s.sales.listing(limit=1))==1 and len(s.sales.listing(limit=1,offset=1))==1
        assert len(s.sales.listing(query='상조용품'))==1 and not s.sales.listing(query='없는 품목')
        assert len(s.sales.listing(company_id='hyundai'))==1


def test_db11_upgrade_backup_and_no_automatic_sales(tmp_path):
    from uni_data import Database,MigrationRequired
    path=tmp_path/'old.sqlite3';r,c=old11(path);oldhash=hashlib.sha256(path.read_bytes()).hexdigest()
    with pytest.raises(MigrationRequired):Database(path)
    assert hashlib.sha256(path.read_bytes()).hexdigest()==oldhash
    with Database(path,upgrade=True)as db:
        assert db.metadata().version==13 and db.sales.summary()['rows']==0
        assert db.get(r.id)==r and db.migration_backup.is_file()
        with sqlite3.connect(db.migration_backup)as old:assert old.execute('PRAGMA user_version').fetchone()[0]==11


def test_reopen_independent_process_and_closed_service(tmp_path):
    path=tmp_path/'test.db';s=ShippingStore(path);r,c=seed(s);sale=confirmed(s,r);service=s.sales;s.close()
    with pytest.raises(ShippingError,match='닫혀'):service.get(sale['id'])
    code="from uni_data import Database;import sys;d=Database(sys.argv[1]);assert d.sales.get(sys.argv[2])['value']['lines'][0]['final']=='900000';d.close()"
    subprocess.run([sys.executable,'-c',code,str(path),sale['id']],check=True,env=dict(os.environ,PYTHONPATH=os.environ['PYTHONPATH']))


def test_source_item_count_cannot_be_partially_confirmed(tmp_path):
    with closing(ShippingStore(tmp_path/'test.db'))as s:
        r,c=seed(s);v=s.sales.candidate(r.id);v['lines']=[]
        with pytest.raises(ShippingError,match='올바르지'):s.sales.save(v)
        assert s.sales.summary()['rows']==0


def test_stale_reactivation_after_recheck_cannot_confirm(tmp_path):
    with closing(ShippingStore(tmp_path/'test.db'))as s:
        r,c=seed(s);a=confirmed(s,r);a=s.sales.cancel(a['id'],1,'취소 후 대조');v=s.sales.recheck(a['value']);v['state']='draft'
        current=s.get(r.id);current.loading_date='2026-11-26';s.save(current)
        with pytest.raises(ShippingError,match='변경'):s.sales.save(v,identifier=a['id'],revision=2,reopen=True,confirm=True,why='재확정')
        assert s.sales.get(a['id'])['value']['state']=='cancelled'


def test_day_correction_moves_only_current_summary_not_old_history(tmp_path):
    with closing(ShippingStore(tmp_path/'test.db'))as s:
        r,c=seed(s);a=confirmed(s,r);v=deepcopy(a['value']);v['day']='2026-11-21'
        b=s.sales.save(v,identifier=a['id'],revision=1,confirm=True,why='판매일 대조')
        assert s.sales.summary(on_day='2026-11-22')['confirmed']==0 and s.sales.summary(on_day='2026-11-21')['confirmed']==1
        assert s.sales.history(a['id'])[0]['value']['day']=='2026-11-22'and b['value']['first_confirmed_at']==a['value']['first_confirmed_at']


def test_forged_party_snapshot_and_unsupported_fields_rejected(tmp_path):
    with closing(ShippingStore(tmp_path/'test.db'))as s:
        r,c=seed(s);v=s.sales.candidate(r.id);v['parties']['customer_name']='다른 표시명'
        with pytest.raises(ShippingError,match='선택 근거'):s.sales.save(v)
        v=s.sales.candidate(r.id);v['unexpected']='field'
        with pytest.raises(ShippingError,match='올바르지'):s.sales.save(v)


def test_quantity_and_manual_amount_change_preserves_previous_math(tmp_path):
    with closing(ShippingStore(tmp_path/'test.db'))as s:
        r,c=seed(s);a=confirmed(s,r);v=deepcopy(a['value']);v['lines'][0]['quantity']='70'
        b=s.sales.save(v,identifier=a['id'],revision=1,confirm=True,why='실제 판매 수량 직접 검수')
        assert b['value']['lines'][0]['calculated']=='980000'and b['value']['lines'][0]['final']=='900000'
        assert s.sales.history(a['id'])[0]['value']['lines'][0]['calculated']=='910000'and s.get(r.id).items[0].quantity=='65'


def test_source_missing_after_legacy_restore_is_warning_not_data_loss(tmp_path):
    with closing(ShippingStore(tmp_path/'test.db'))as s:
        r,c=seed(s);a=confirmed(s,r);s.set_trashed(r.id,r.version,True)
        assert '연결 확인'in s.sales.health(a['value'])and s.sales.get(a['id'])==a
        assert s.sales.summary()['confirmed']==1


def test_current_catalog_price_change_never_reprices_historical_sales(tmp_path):
    from test_shipment_calculation import seed as linked_seed,change_price
    with closing(ShippingStore(tmp_path/'test.db'))as s:
        r,c,products,prices=linked_seed(s);r=s.save(r);a=confirmed(s,r);history=s.sales.history(a['id']);totals=s.sales.summary()
        change_price(s,prices[0],'99999.99')
        assert s.sales.get(a['id'])==a and s.sales.history(a['id'])==history and s.sales.summary()==totals
        assert s.sales.health(a['value'])==''


def test_hundred_row_pages_do_not_limit_global_summary_and_source_candidates(tmp_path):
    with closing(ShippingStore(tmp_path/'test.db'))as s:
        r,c=seed(s);initial=s.get(r.id)
        with s._transaction():
            for n in range(103):
                from uuid import uuid4
                current=deepcopy(initial);current.id=uuid4().hex;current.version=0;current.customer='합성 '+str(n)
                for t in current.tasks:t.id=uuid4().hex
                current=s.save(current)
                v=s.sales.candidate(current.id);v['day']='2026-11-22';s.sales.save(v,confirm=True)
        first=s.sales.listing();rest=s.sales.listing(offset=100)
        assert len(first)==100 and len(rest)==3 and len({r['id']for r in first+rest})==103
        assert s.sales.summary()['confirmed']==103 and s.sales.summary()['groups'][0]['amount']=='92700000'
        assert len(s.sales.candidates())==100 and len(s.sales.candidates(offset=100))==4


def test_other_connection_revision_race_never_loses_history(tmp_path):
    path=tmp_path/'test.db'
    with closing(ShippingStore(path))as s:
        r,c=seed(s);a=confirmed(s,r)
        with closing(ShippingStore(path))as second:
            stale=second.sales.get(a['id']);v=deepcopy(a['value']);v['memo']='다른 창 정정'
            changed=s.sales.save(v,identifier=a['id'],revision=1,confirm=True,why='먼저 확인')
            with pytest.raises(ShippingError,match='다른 창'):second.sales.save(stale['value'],identifier=a['id'],revision=1,confirm=True,why='오래된 창')
            assert second.sales.get(a['id'])==changed and len(second.sales.history(a['id']))==2


def test_missing_immutable_event_is_detected_by_backup_validation(tmp_path):
    with closing(ShippingStore(tmp_path/'test.db'))as s:
        r,c=seed(s);confirmed(s,r);s.connection.execute('DROP TRIGGER sales_events_delete');s.connection.execute('DELETE FROM sales_events')
        s.connection.execute("CREATE TRIGGER sales_events_delete BEFORE DELETE ON sales_events BEGIN SELECT RAISE(ABORT,'sales history immutable'); END");s.connection.commit()
        with pytest.raises(ShippingError,match='조작 이력'):validate_data(s.connection)
