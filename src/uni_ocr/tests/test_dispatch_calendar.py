from qa_company import synthetic_proofs
from qa_company import synthetic_company
from dataclasses import asdict
import hashlib
import pytest
from shipping_store import Shipment,ShippingStore,ShippingError,Item
from dispatch_calendar import preparation_caption,reason_caption,query_for_day
from request_classification import classify
from request_storage import RegistrationEvidence
from test_request_document import packet


@pytest.fixture
def store(tmp_path):
    result=ShippingStore(tmp_path/'synthetic.sqlite3')
    yield result
    result.close()


def morning(store,**kwargs):
    values={'customer':'합성 오전 출고','loading_date':'2026-10-30','loading_time':'09:00'}
    values.update(kwargs)
    return store.save(synthetic_company(Shipment(**values)))


def ids(store,day,**kwargs):return [row['id'] for row in store.list(on_date=day,**kwargs)]


def test_recommended_day_includes_future_loading_without_writing_data_or_creating_plan(store):
    record=morning(store)
    before=hashlib.sha256(store.path.read_bytes()).digest()
    rows=store.list(on_date='2026-10-29')
    assert len(rows)==1 and rows[0]['id']==record.id and rows[0]['date_reasons']==('dispatch',)
    assert rows[0]['dispatch_origin']=='recommended' and rows[0]['dispatch_clock']=='16:00'
    assert '권장 16:00경' in preparation_caption(rows[0]) and reason_caption(rows[0])=='배차 준비'
    assert store.dispatch_plan(record.id) is None and store.dispatch_history(record.id)==[]
    assert not list(store.path.parent.glob('before-dispatch-plan-*')) and store.get(record.id)==record
    assert hashlib.sha256(store.path.read_bytes()).digest()==before


@pytest.mark.parametrize('clock',['','00:00','15:20'])
def test_explicit_manual_day_takes_priority_over_recommendation_with_optional_clock(store,clock):
    record=morning(store)
    store.save_dispatch_plan(record.id,'2026-10-27',clock,shipment_version=record.version)
    assert ids(store,'2026-10-29')==[]
    row=store.list(on_date='2026-10-27')[0]
    assert row['id']==record.id and row['dispatch_origin']=='manual' and row['dispatch_clock']==clock
    assert '직접 지정' in preparation_caption(row)
    assert ('시간 미정' in preparation_caption(row))==(clock=='')


def test_manual_does_not_hide_original_request_loading_or_unloading_dates(store):
    record=morning(store,request_date='2026-10-29',unloading_date='2026-10-31')
    store.save_dispatch_plan(record.id,'2026-10-27','14:00',shipment_version=record.version)
    for day in ('2026-10-27','2026-10-29','2026-10-30','2026-10-31'):assert ids(store,day)==[record.id]
    row=store.list(on_date='2026-10-29')[0]
    assert row['date_reasons']==('request',) and not row['dispatch_on_date'] and preparation_caption(row)==''


def test_all_four_dates_and_multiple_items_pages_still_count_one_shipment(store):
    source=packet(['거래처: 가상 합성'],extra=(['수신인: 가상 수신'],))
    draft=classify(source);draft.record.request_date=draft.record.loading_date=draft.record.unloading_date='2026-10-29'
    draft.record.loading_time='09:00';draft.record.items=[Item('합성A','2','개'),Item('합성B','3','상자')]
    record=store.register_request(synthetic_company(draft.record),RegistrationEvidence(source,draft.evidence()))
    store.save_dispatch_plan(record.id,'2026-10-29','14:00',shipment_version=record.version)
    rows=store.list(on_date='2026-10-29')
    assert len(rows)==1 and rows[0]['date_reasons']==('request','loading','unloading','dispatch')
    assert len(store.request_evidence(record.id)['packet'].sources)==2 and len(store.get(record.id).items)==2


def test_recommendation_overlap_with_request_and_unloading_is_not_double_counted(store):
    record=morning(store,request_date='2026-10-29',unloading_date='2026-10-29')
    row=store.list(on_date='2026-10-29')
    assert len(row)==1 and row[0]['id']==record.id and row[0]['date_reasons']==('request','unloading','dispatch')


def test_edit_reset_and_loading_change_move_membership_without_overwriting_manual_plan(store):
    record=morning(store)
    first=store.save_dispatch_plan(record.id,'2026-10-27','14:00',shipment_version=record.version)
    second=store.save_dispatch_plan(record.id,'2026-10-28','15:00',revision=first.revision,shipment_version=record.version)
    assert ids(store,'2026-10-27')==[] and ids(store,'2026-10-28')==[record.id]
    record.loading_date='2026-11-02';changed=store.save(synthetic_company(record))
    row=store.list(on_date='2026-10-28')[0]
    assert row['dispatch_needs_review'] and '일정 확인' in preparation_caption(row)
    assert store.dispatch_plan(record.id)==second and ids(store,'2026-11-01')==[]
    store.save_dispatch_plan(record.id,'','',revision=second.revision,shipment_version=changed.version)
    assert ids(store,'2026-10-28')==[] and ids(store,'2026-11-01')==[record.id]
    assert len(store.dispatch_history(record.id))==3


@pytest.mark.parametrize('status',['completed','cancelled'])
def test_closed_cases_are_not_reintroduced_as_preparation_but_keep_base_dates_and_plan(store,status):
    record=morning(store,request_date='2026-10-26')
    plan=store.save_dispatch_plan(record.id,'2026-10-27','14:00',shipment_version=record.version)
    record.status=status;record.cancel_reason='합성 취소' if status=='cancelled' else ''
    closed=store.save(synthetic_company(record))
    assert ids(store,'2026-10-27')==[] and ids(store,'2026-10-29')==[]
    assert ids(store,'2026-10-26')==[record.id] and ids(store,'2026-10-30')==[record.id]
    assert store.dispatch_plan(record.id)==plan and store.get(record.id)==closed


@pytest.mark.parametrize('clock',['','12:00','18:30'])
def test_unknown_and_afternoon_loading_have_no_guessed_preparation_day_but_accept_manual(store,clock):
    record=morning(store,loading_time=clock)
    assert ids(store,'2026-10-29')==[]
    store.save_dispatch_plan(record.id,'2026-10-29','11:00',shipment_version=record.version)
    assert ids(store,'2026-10-29')==[record.id]


@pytest.mark.parametrize('day,next_day',[('2026-12-31','2027-01-01'),('2028-02-29','2028-03-01'),('2026-11-01','2026-11-02')])
def test_candidate_boundaries_match_existing_calendar_day_rule(day,next_day,store):
    record=morning(store,loading_date=next_day)
    assert ids(store,day)==[record.id]


def test_unrelated_maximum_and_invalid_dates_do_not_pull_unknown_records(store):
    record=store.save(synthetic_company(Shipment(customer='모두 미정')))
    for day in ('9999-12-31','not-a-date',"x' OR 1=1 --"):
        assert ids(store,day)==[]
    assert [r['id'] for r in store.list(undated=True)]==[record.id]


def test_status_text_filters_and_existing_unknown_scope_are_preserved(store):
    manual=store.save(synthetic_company(Shipment(customer='가상 100%_상사',memo='검색할 합성 메모')))
    store.save_dispatch_plan(manual.id,'2026-10-29','',shipment_version=manual.version)
    urgent=morning(store,customer='다른 합성 출고',urgent=True)
    assert ids(store,'2026-10-29')==[urgent.id,manual.id]
    assert ids(store,'2026-10-29',query='100%_')==[manual.id]
    assert ids(store,'2026-10-29',query='합성 메모',status='active')==[manual.id]
    assert ids(store,'2026-10-29',status='completed')==[]
    assert [r['id'] for r in store.list(undated=True)]==[manual.id]
    assert len(store.list())==2 and all('dispatch_on_date' not in row for row in store.list())


def test_past_preparation_and_completed_tasks_do_not_automatically_close_active_case(store):
    record=morning(store)
    synthetic_proofs(store,record,receipt=True)
    for task in record.tasks:task.state='done'
    record=store.save(synthetic_company(record))
    store.save_dispatch_plan(record.id,'2020-01-01','16:00',shipment_version=record.version)
    before=asdict(store.get(record.id));history=store.history(record.id)
    assert ids(store,'2020-01-01')==[record.id]
    assert asdict(store.get(record.id))==before and store.history(record.id)==history and record.status=='active'


def test_restart_and_backup_restore_preserve_originals_dictionary_and_date_membership(store):
    rule=store.approve_dictionary('customer','가상A','표준 가상A')
    source=packet(['거래처: 가상A','상차일: 2026-10-30','상차시간: 09:00'])
    draft=classify(source,store.dictionary_entries());record=store.register_request(synthetic_company(draft.record),RegistrationEvidence(source,draft.evidence()))
    plan=store.save_dispatch_plan(record.id,'2026-10-27','14:00',shipment_version=record.version)
    archive=store.request_evidence(record.id)
    backup=store.backup(store.path.parent/'complete.sqlite3')
    store.close();again=ShippingStore(store.path)
    try:
        assert ids(again,'2026-10-27')==[record.id] and ids(again,'2026-10-29')==[]
        again.save_dispatch_plan(record.id,'','',revision=plan.revision,shipment_version=record.version)
        assert ids(again,'2026-10-29')==[record.id]
        again.restore(backup)
        assert ids(again,'2026-10-27')==[record.id] and again.request_evidence(record.id)==archive and again.dictionary_entries()==(rule,)
    finally:again.close()


def test_date_query_uses_bounded_batch_reads_and_existing_date_indexes(store):
    for index in range(25):morning(store,customer=f'합성{index}')
    last=morning(store);store.save_dispatch_plan(last.id,'2026-10-29','14:00',shipment_version=last.version)
    trace=[];store.connection.set_trace_callback(trace.append)
    try:rows=store.list(on_date='2026-10-29')
    finally:store.connection.set_trace_callback(None)
    assert len(rows)==26
    selects=[sql for sql in trace if sql.lstrip().upper().startswith('SELECT')]
    assert len(selects)<=3 and not any('SELECT * FROM dispatch_plans WHERE shipment_id=' in sql for sql in selects)
    query=query_for_day(store.connection,'2026-10-29')
    plan=store.connection.execute('EXPLAIN QUERY PLAN SELECT s.id FROM shipments s'+query.join+' WHERE '+query.clause,query.values).fetchall()
    explanation=' '.join(row[3] for row in plan)
    assert all(index in explanation for index in ('request_day','loading_day','unloading_day'))


def test_invalid_persisted_plan_cannot_silently_place_case_on_wrong_day(store):
    record=morning(store);store.save_dispatch_plan(record.id,'2026-10-27','14:00',shipment_version=record.version)
    store.connection.execute("UPDATE dispatch_plans SET clock='broken' WHERE shipment_id=?",(record.id,));store.connection.commit()
    before=hashlib.sha256(store.path.read_bytes()).digest()
    with pytest.raises(ShippingError):store.list(on_date='2026-10-27')
    assert hashlib.sha256(store.path.read_bytes()).digest()==before
