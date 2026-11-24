from shipping_store import SCHEMA_VERSION
from copy import deepcopy
from dataclasses import asdict, replace
import json
import pytest
from test_jl_dispatch import store, record, draft, task
from shipping_store import ShippingStore, ShippingError
from jl_dispatch import text, Confirmation, copy_issues
import jl_storage as legacy
from uni_data import jl_review as review, jl_fares as fares


def prepared(store):
    r = record(store)
    d = draft(r)
    r, revision = legacy.save_draft(store, r, d, 0)
    return r, d, revision


def test_manual_save_restart_and_backup_keep_generated_and_schema8(store, tmp_path):
    r, d, revision = prepared(store)
    manual = replace(d, body=d.body+'\n기사님 연락 부탁드립니다.')
    rr = review.save(store, r, manual, 0, manual=True, source={'kind':'manual'})
    assert legacy.read(store, r.id)[0] == d
    backup = store.backup(tmp_path/'copy.sqlite3')
    review.save(store,r,replace(manual,body=manual.body+'\n백업 후 변경'),rr,manual=True)
    store.restore(backup)
    assert review.read(store,r.id)[0]['manual']['body']==manual.body
    for path in (store.path, backup):
        reopened = ShippingStore(path)
        state, saved_rr = review.read(reopened, r.id)
        assert state['manual']['body'] == manual.body and saved_rr == rr
        assert reopened.connection.execute('PRAGMA user_version').fetchone()[0] ==SCHEMA_VERSION
        assert legacy.read(reopened, r.id)[0] == d
        reopened.close()


def test_manual_save_does_not_approve_and_nonrequest_changes_are_ignored(store):
    r, d, revision = prepared(store)
    rr = review.save(store, r, d, 0, manual=True)
    assert review.read(store, r.id)[0]['review_basis'] is None
    rr = review.save(store, r, d, rr, confirm=True)
    basis = review.read(store, r.id)[0]['review_basis']
    r.memo = '합성 메모'; r = store.save(r)
    assert not review.changes(basis, review.basis(r, d))
    r.items[0].quantity = '48'; r = store.save(r)
    assert review.changes(basis, review.basis(r, d))
    rr = review.save(store, r, d, rr, manual=True)
    assert review.read(store, r.id)[0]['review_basis'] == basis


def test_only_explicit_reconfirm_resolves_changes_and_does_not_complete_task(store):
    r, d, revision = prepared(store)
    rr = review.save(store, r, d, 0, manual=True)
    rr = review.save(store, r, d, rr, confirm=True)
    r.loading_time = '13:00'; r = store.save(r)
    updated = replace(d, loading_time='13:00', body=d.body.replace('11:00','13:00'))
    with pytest.raises(ShippingError, match='먼저 저장'):
        review.save(store, r, updated, rr, confirm=True)
    rr = review.save(store, r, updated, rr, manual=True)
    rr = review.save(store, r, updated, rr, confirm=True)
    assert not review.changes(review.read(store, r.id)[0]['review_basis'], review.basis(r, updated))
    assert task(store.get(r.id)).state == 'pending'


def test_stale_manual_version_and_corrupt_contract_do_not_overwrite(store):
    r, d, revision = prepared(store)
    rr = review.save(store, r, d, 0, manual=True)
    before = list(store.connection.iterdump())
    with pytest.raises(ShippingError): review.save(store, r, replace(d, body='다른 본문'), 0, manual=True)
    assert list(store.connection.iterdump()) == before
    store.connection.execute('UPDATE jl_events SET after_json=? WHERE id=?', ('{"contract":99}',rr))
    with pytest.raises(ShippingError): review.read(store, r.id)


def test_numeric_substring_and_delivery_omission_are_not_passed_as_equal(store):
    r, d, revision = prepared(store)
    assert copy_issues(replace(d,body=d.body.replace('40box','140box')),r.shipping_company,r.dispatch_method)
    alias = replace(d, body=d.body.replace('40box','40박스'))
    assert not review.body_report(alias)[0]
    assert review.body_report(replace(d,body=d.body.replace('40box','140box')))[0]
    d.delivery='오전 중 도착';d.body=text(d,r.shipping_company)
    assert copy_issues(replace(d,body=d.body.replace(d.delivery,'')),r.shipping_company,r.dispatch_method)
    assert review.body_report(replace(d,body=d.body.replace(d.delivery,'')))[1]
    assert review.body_report(replace(d,boxes='4+',body=d.body))[1]


def test_manual_copy_preserves_generated_is_idempotent_and_checks_latest_data(store):
    r,d,revision=prepared(store)
    manual=replace(d,body=d.body.replace('40box','40박스')+'\n직접 입력한 문구')
    warnings,token=review.preflight(store,r,manual,revision,0)
    assert warnings
    copied,rr=review.copied(store,r,manual,revision,0,verified=token)
    assert legacy.read(store,r.id)[0]==d
    assert task(copied).state=='done'
    before=legacy.history(store,r.id);timestamp=task(copied).completed_at
    _,same=review.copied(store,copied,manual,revision,rr,verified=token)
    assert same==rr and legacy.history(store,r.id)==before
    assert task(store.get(r.id)).completed_at==timestamp
    copied.loading_place='충북 음성군 다른로 20';copied=store.save(copied)
    with pytest.raises(ShippingError): review.copied(store,copied,manual,revision,rr,verified=token)


def test_manual_copy_failure_is_atomic(store):
    r,d,revision=prepared(store);_,token=review.preflight(store,r,d,revision,0)
    store.connection.execute("CREATE TRIGGER fail_review BEFORE INSERT ON jl_events WHEN NEW.action='제이엘 수기 요청문 복사' BEGIN SELECT RAISE(ABORT,'synthetic'); END")
    before=list(store.connection.iterdump())
    with pytest.raises(ShippingError):review.copied(store,r,d,revision,0,verified=token)
    assert list(store.connection.iterdump())==before and task(store.get(r.id)).state=='pending'


def test_editing_previously_confirmed_manual_text_requires_fresh_review(store):
    r,d,revision=prepared(store)
    rr=review.save(store,r,d,0,manual=True)
    rr=review.save(store,r,d,rr,confirm=True)
    modified=replace(d,body=d.body+'\n하차 후 담당자에게 연락해 주세요.')
    rr=review.save(store,r,modified,rr,manual=True)
    warnings,_=review.preflight(store,r,modified,revision,rr)
    assert any('수기 문구 변경' in warning for warning in warnings)


def confirmed(store, *, fare='150000', vehicle='5톤 윙', customer=None, unloading=None, loading=None, payment='착불'):
    r=record(store)
    if customer:r.customer=customer
    if unloading:r.unloading_place=unloading
    if loading:r.loading_place=loading
    r=store.save(r);d=draft(r,vehicle=vehicle,payment=payment)
    r,_=legacy.copied(store,r,d,0)
    revision=legacy.save_confirmation(store,r,Confirmation('가상 기사',vehicle,'010-0000-0000',fare,payment),0)
    return r,d,revision


def test_fare_exact_prioritizes_three_conditions_and_never_mutates(store):
    a,_,_=confirmed(store)
    b,_,_=confirmed(store,vehicle='3.5톤 윙바디')
    c,_,_=confirmed(store,loading='충북 음성군 다른로 7',payment='선불')
    current=record(store);d=draft(current)
    before=list(store.connection.iterdump());rows=fares.candidates(store,current,d)
    assert {row['id'] for row in rows}=={a.id,c.id}
    assert all(row['kind']=='exact' for row in rows)
    assert next(row for row in rows if row['id']==c.id)['condition']['payment']=='선불'
    assert list(store.connection.iterdump())==before and d.payment=='착불'


def test_fare_fallback_two_matches_no_inferred_vehicle_aliases_or_amounts(store):
    a,_,_=confirmed(store,vehicle='3.5톤 윙바디')
    current=record(store);d=draft(current)
    rows=fares.candidates(store,current,d)
    assert len(rows)==1 and rows[0]['kind']=='similar' and rows[0]['fare']==150000
    assert 'vehicle' not in rows[0]['matches']
    assert fares.candidates(store,current,replace(d,customer='다른 거래처',unloading_place='다른 주소'))==[]


def test_history_uses_saved_conditions_after_later_shipment_and_phone_changes(store):
    old,d,revision=confirmed(store)
    old.unloading_place='나중에 수정한 주소';old=store.save(old)
    value,_=legacy.read(store,old.id,confirmation=True)
    legacy.save_confirmation(store,old,replace(value,phone='010-2222-3333'),revision)
    current=record(store);rows=fares.candidates(store,current,draft(current))
    row=next(row for row in rows if row['id']==old.id)
    assert row['condition']['unloading_place']==d.unloading_place and row['kind']=='exact'
    assert row['fare_at']!=row['last_saved_at']


def test_unknown_conditions_are_not_backfilled_from_current_record(store):
    old,d,revision=confirmed(store)
    store.connection.execute('DELETE FROM jl_events WHERE shipment_id=?',(old.id,))
    store.connection.execute('DELETE FROM history WHERE shipment_id=?',(old.id,))
    current=record(store);rows=fares.candidates(store,current,draft(current))
    assert rows[0]['kind']=='unknown' and rows[0]['condition'] is None
    assert rows[0]['fare_at']==''


def test_fare_source_snapshot_survives_independent_save_and_restore(store,tmp_path):
    old,_,_=confirmed(store)
    current,d,revision=prepared(store)
    entry=fares.candidates(store,current,d)[0]
    source={**entry,'match_kind':entry['kind'],'kind':'history'}
    rr=review.save(store,current,d,0,source=source)
    backup=store.backup(tmp_path/'fare-backup.sqlite3')
    reopened=ShippingStore(backup)
    assert review.read(reopened,current.id)[0]['fare_source']==source
    assert legacy.read(reopened,current.id)[0].reference_fare==d.reference_fare
    reopened.close()


def test_current_shipment_and_corrupted_fares_are_excluded(store):
    old,d,revision=confirmed(store)
    assert fares.candidates(store,old,d)==[]
    current=record(store)
    store.connection.execute('UPDATE jl_confirmations SET confirmed_fare_won=1 WHERE shipment_id=?',(old.id,))
    assert fares.candidates(store,current,draft(current))==[]


def test_item_format_keeps_each_name_spec_quantity_unit_and_note(store):
    r=record(store);r.items[0].specification='6.5온스';r.items[0].note='파손 주의'
    assert review.format_items(r,notes=True)=='종이컵 · 6.5온스 · 40 박스 · 파손 주의'
