from shipping_store import SCHEMA_VERSION
from qa_company import synthetic_company
from dataclasses import asdict
import hashlib
import pytest
from shipping_store import ShippingStore,Shipment,ShippingError
from dispatch_plan import suggest,needs_review,summary,history_text
from request_storage import RegistrationEvidence
from request_classification import classify
from test_request_document import packet


@pytest.fixture
def store(tmp_path):
    result=ShippingStore(tmp_path/'synthetic.sqlite3')
    yield result
    result.close()


@pytest.mark.parametrize('clock',['00:00','09:30','11:59'])
def test_morning_loading_suggests_previous_calendar_day_at_1600(clock):
    record=Shipment(customer='합성 출고',loading_date='2026-10-29',loading_time=clock)
    before=asdict(record)
    result=suggest(record)
    assert (result.day,result.clock)==('2026-10-28','16:00')
    assert asdict(record)==before and record.status=='active' and all(t.state=='pending' for t in record.tasks)


@pytest.mark.parametrize('day,clock',[('2026-10-29','12:00'),('2026-10-29','18:20'),
    ('2026-10-29',''),('','09:00'),('2026-02-30','09:00'),('2026-10-29','오전 중')])
def test_unknown_or_afternoon_loading_is_never_guessed(day,clock):
    result=suggest(Shipment(customer='합성',loading_date=day,loading_time=clock))
    assert not result.day and not result.clock and result.reason


@pytest.mark.parametrize('day,expected',[('2026-11-01','2026-10-31'),('2027-01-01','2026-12-31'),
    ('2028-03-01','2028-02-29'),('2026-11-02','2026-11-01')])
def test_month_year_leap_and_weekend_boundaries_use_calendar_day_without_business_day_shift(day,expected):
    assert suggest(Shipment(customer='합성',loading_date=day,loading_time='08:00')).day==expected


@pytest.mark.parametrize('status',['completed','cancelled'])
def test_closed_records_have_no_new_suggestion_and_keep_their_own_status(status):
    record=Shipment(customer='합성',loading_date='2026-10-29',loading_time='08:00',status=status)
    before=asdict(record)
    assert not suggest(record).day and asdict(record)==before


@pytest.mark.parametrize('transport',['own','hired','unknown'])
def test_same_rule_for_own_and_hired_transport_without_urgent_or_unloading_inference(transport):
    record=Shipment(customer='합성',loading_date='2026-10-29',loading_time='08:00',transport=transport,urgent=True,
                    unloading_date='2026-11-05',arrival_request='오전 중')
    assert suggest(record).day=='2026-10-28'
    assert record.unloading_date=='2026-11-05' and record.urgent and record.arrival_request=='오전 중'


def test_minimum_date_does_not_underflow_or_guess():
    assert not suggest(Shipment(customer='합성',loading_date='0001-01-01',loading_time='08:00')).day


def test_viewing_recommendation_never_creates_schema_history_or_backup(store):
    record=store.save(synthetic_company(Shipment(customer='기존 출고',loading_date='2026-10-29',loading_time='09:00')))
    digest=hashlib.sha256(store.path.read_bytes()).digest()
    assert store.dispatch_plan(record.id) is None and store.dispatch_history(record.id)==[]
    assert '2026-10-28 16:00' in summary(record,None)
    assert store.save_dispatch_plan(record.id,'','',shipment_version=record.version) is None
    assert not list(store.path.parent.glob('before-dispatch-plan-*'))
    assert hashlib.sha256(store.path.read_bytes()).digest()==digest


def test_explicit_override_roundtrips_without_changing_shipping_checklist_or_original_history(store):
    record=store.save(synthetic_company(Shipment(customer='기존 출고',loading_date='2026-10-29',loading_time='09:00',transport='own')))
    before=asdict(record);old_history=store.history(record.id)
    plan=store.save_dispatch_plan(record.id,'2026-10-27','15:20',shipment_version=record.version)
    assert asdict(store.get(record.id))==before and store.history(record.id)==old_history
    assert (plan.day,plan.clock,plan.loading_date,plan.loading_time)==('2026-10-27','15:20','2026-10-29','09:00')
    assert len(list(store.path.parent.glob('before-dispatch-plan-*')))==1
    store.close();again=ShippingStore(store.path)
    try:
        assert again.dispatch_plan(record.id)==plan and asdict(again.get(record.id))==before
        assert '15:20' in history_text(again.dispatch_history(record.id))
        assert again.connection.execute('PRAGMA user_version').fetchone()[0]==SCHEMA_VERSION
    finally:again.close()


def test_override_edit_reset_and_explicit_reconfirmation_preserve_all_prior_history(store):
    record=store.save(synthetic_company(Shipment(customer='합성',loading_date='2026-10-29',loading_time='09:00')))
    first=store.save_dispatch_plan(record.id,'2026-10-28','14:00',shipment_version=record.version)
    second=store.save_dispatch_plan(record.id,'2026-10-27','',revision=first.revision,shipment_version=record.version)
    assert second.revision==2 and second.created_at==first.created_at and second.clock==''
    clear=store.save_dispatch_plan(record.id,'','',revision=second.revision,shipment_version=record.version)
    assert clear.revision==3 and not clear.day and not needs_review(record,clear)
    assert len(store.dispatch_history(record.id))==3 and '14:00' in history_text(store.dispatch_history(record.id))
    assert '권장: 2026-10-28 16:00' in summary(record,clear) and '직접 지정:' not in summary(record,clear)


def test_schedule_change_marks_override_for_review_but_never_overwrites_it(store):
    record=store.save(synthetic_company(Shipment(customer='합성',loading_date='2026-10-29',loading_time='09:00')))
    plan=store.save_dispatch_plan(record.id,'2026-10-28','14:00',shipment_version=record.version)
    record.loading_date='2026-11-02';record.loading_time='10:00';changed=store.save(synthetic_company(record))
    assert needs_review(changed,store.dispatch_plan(record.id)) and store.dispatch_plan(record.id)==plan
    assert '2026-11-01 16:00' in summary(changed,plan) and '2026-10-28 14:00' in summary(changed,plan)
    confirmed=store.save_dispatch_plan(record.id,plan.day,plan.clock,revision=plan.revision,shipment_version=changed.version)
    assert not needs_review(changed,confirmed) and confirmed.day==plan.day and confirmed.clock==plan.clock
    assert confirmed.revision==2 and len(store.dispatch_history(record.id))==2


def test_stale_shipment_or_plan_edit_is_rejected_without_overwriting_newer_data(store):
    record=store.save(synthetic_company(Shipment(customer='합성',loading_date='2026-10-29',loading_time='09:00')))
    plan=store.save_dispatch_plan(record.id,'2026-10-28','14:00',shipment_version=record.version)
    record.memo='수정';new=store.save(synthetic_company(record))
    with pytest.raises(ShippingError):store.save_dispatch_plan(record.id,'2026-10-27','15:00',revision=plan.revision,shipment_version=record.version)
    next_plan=store.save_dispatch_plan(record.id,'2026-10-27','15:00',revision=plan.revision,shipment_version=new.version)
    with pytest.raises(ShippingError):store.save_dispatch_plan(record.id,'','',revision=plan.revision,shipment_version=new.version)
    assert store.dispatch_plan(record.id)==next_plan and len(store.dispatch_history(record.id))==2


@pytest.mark.parametrize('day,clock',[('','14:00'),('2026-02-30','14:00'),('2026-10-28','25:00')])
def test_invalid_manual_values_never_create_extension_or_backup(store,day,clock):
    record=store.save(synthetic_company(Shipment(customer='합성')))
    with pytest.raises(ShippingError):store.save_dispatch_plan(record.id,day,clock,shipment_version=record.version)
    assert store.dispatch_plan(record.id) is None and not list(store.path.parent.glob('before-dispatch-plan-*'))


def test_backup_failure_prevents_first_extension_and_preserves_existing_shipping(store,monkeypatch):
    record=store.save(synthetic_company(Shipment(customer='합성')))
    before=hashlib.sha256(store.path.read_bytes()).digest()
    monkeypatch.setattr(store,'backup',lambda *a:(_ for _ in ()).throw(ShippingError('합성 백업 실패')))
    with pytest.raises(ShippingError):store.save_dispatch_plan(record.id,'2026-10-28','16:00',shipment_version=record.version)
    assert hashlib.sha256(store.path.read_bytes()).digest()==before and store.dispatch_plan(record.id) is None


def test_first_plan_save_and_ddl_roll_back_on_failure(store,monkeypatch):
    import dispatch_plan
    record=store.save(synthetic_company(Shipment(customer='합성')))
    create=dispatch_plan.create_extension
    def fail(connection):create(connection);raise ShippingError('합성 저장 실패')
    monkeypatch.setattr(dispatch_plan,'create_extension',fail)
    with pytest.raises(ShippingError):store.save_dispatch_plan(record.id,'2026-10-28','16:00',shipment_version=record.version)
    assert store.dispatch_plan(record.id) is None and store.dispatch_history(record.id)==[]
    assert not store.connection.execute("SELECT name FROM sqlite_master WHERE name='dispatch_plan_meta'").fetchone()


def test_invalid_stored_loading_context_cannot_be_copied_into_new_plan(store):
    record=store.save(synthetic_company(Shipment(customer='합성')))
    store.connection.execute("UPDATE shipments SET loading_time='09:00' WHERE id=?",(record.id,));store.connection.commit()
    with pytest.raises(ShippingError):store.save_dispatch_plan(record.id,'2026-10-28','16:00',shipment_version=record.version)
    assert store.dispatch_plan(record.id) is None and not list(store.path.parent.glob('before-dispatch-plan-*'))


def test_loading_change_during_first_backup_blocks_stale_plan_save(store,monkeypatch):
    record=store.save(synthetic_company(Shipment(customer='합성',loading_date='2026-10-29',loading_time='09:00')))
    backup=store.backup
    def changed_during_backup(path):
        result=backup(path)
        store.connection.execute("UPDATE shipments SET loading_date='2026-11-01' WHERE id=?",(record.id,));store.connection.commit()
        return result
    monkeypatch.setattr(store,'backup',changed_during_backup)
    with pytest.raises(ShippingError):store.save_dispatch_plan(record.id,'2026-10-28','16:00',shipment_version=record.version)
    assert store.dispatch_plan(record.id) is None and store.get(record.id).loading_date=='2026-11-01'


def test_backup_restore_and_old_backup_include_plan_and_retained_before_restore_recovery(store):
    record=store.save(synthetic_company(Shipment(customer='합성')))
    old=store.backup(store.path.parent/'old.sqlite3')
    plan=store.save_dispatch_plan(record.id,'2026-10-28','16:00',shipment_version=record.version)
    complete=store.backup(store.path.parent/'complete.sqlite3')
    store.save_dispatch_plan(record.id,'','',revision=plan.revision,shipment_version=record.version)
    store.restore(complete);assert store.dispatch_plan(record.id)==plan
    recovery=store.restore(old);assert store.dispatch_plan(record.id) is None
    previous=ShippingStore(recovery)
    try:assert previous.dispatch_plan(record.id)==plan
    finally:previous.close()


def test_existing_request_dictionary_ocr_and_review_snapshots_are_unchanged_by_plan(store):
    rule=store.approve_dictionary('customer','가상A(주)','주식회사 가상A')
    source=packet(['거래처: 가상A(주)','상차일: 2026-10-29','상차시간: 09:00'])
    draft=classify(source,store.dictionary_entries())
    record=store.register_request(synthetic_company(draft.record),RegistrationEvidence(source,draft.evidence()))
    archive=store.request_evidence(record.id)
    store.save_dispatch_plan(record.id,'2026-10-28','15:00',shipment_version=record.version)
    assert store.dictionary_entries()==(rule,) and store.request_evidence(record.id)==archive
    assert store.get(record.id)==record


@pytest.mark.parametrize('mode',['future','partial','bad-data'])
def test_invalid_plan_storage_is_not_reset_or_silently_used(store,mode):
    record=store.save(synthetic_company(Shipment(customer='합성')))
    store.save_dispatch_plan(record.id,'2026-10-28','16:00',shipment_version=record.version)
    if mode=='future':store.connection.execute('UPDATE dispatch_plan_meta SET version=99')
    elif mode=='partial':store.connection.execute('DROP TABLE dispatch_plan_history')
    else:store.connection.execute("UPDATE dispatch_plans SET clock='not-a-time'")
    store.connection.commit();before=hashlib.sha256(store.path.read_bytes()).digest()
    if mode=='bad-data':
        with pytest.raises(ShippingError):store.dispatch_plan(record.id)
    else:
        store.close()
        with pytest.raises(ShippingError):ShippingStore(store.path)
    assert hashlib.sha256(store.path.read_bytes()).digest()==before
