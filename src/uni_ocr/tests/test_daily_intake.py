"""Intake first, daily work first, review later. All records and images are synthetic."""
from qa_company import synthetic_proofs
from qa_company import synthetic_company,selected_review
from copy import deepcopy
from dataclasses import asdict
import hashlib
import sqlite3
import pytest
from PySide6.QtCore import QDate,Qt
from PySide6.QtWidgets import QDialog
from request_classification import classify
from request_storage import RegistrationEvidence
from request_review import RequestReview
from shipping_store import Shipment,ShippingStore,ShippingError
from test_app import qapp,pump
from test_request_document import packet


@pytest.fixture
def window(qapp,tmp_path):
    from request_verification import window_for,close
    result=window_for(tmp_path);result.show();qapp.processEvents()
    yield result
    close(qapp,result)


def accept_packet(monkeypatch,source):
    import request_review
    class Recognized(QDialog):
        def __init__(self,inputs,parent):super().__init__(parent);self.packet=source;self.message=''
        def exec(self):return QDialog.DialogCode.Accepted
    monkeypatch.setattr(request_review,'RecognitionDialog',Recognized)


def intake(store,source):
    proposal=classify(source,store.dictionary_entries())
    return store.register_request(synthetic_company(proposal.record),RegistrationEvidence(source,proposal.evidence()),automatic=True)


def review(window,record):
    evidence=window.store.request_evidence(record.id)
    return selected_review(RequestReview(window.store,evidence['packet'],window,record=record,archive=evidence))


def test_main_is_daily_today_and_request_registration_is_auxiliary(window,qapp):
    w=window.workspace
    assert window.pages.currentIndex()==0 and w.mode=='day'
    assert w.day.date()==QDate.currentDate() and window.shipping_button.isChecked()
    assert w.request_button.isVisible() and w.new_action in w.request_button.menu().actions() and window.request_dialog is None
    w.previous.click();assert w.day.date()==QDate.currentDate().addDays(-1)
    w.next.click();assert w.day.date()==QDate.currentDate()


def test_import_automatically_prefills_all_pages_then_selects_daily_checklist_without_review(window,qapp,monkeypatch):
    source=packet(['거래처: 자동합성','수신인: 담당합성','상차일: 2026-11-02 09:30',
                   '하차일: 2026-11-03','도착요청시간: 오전 중','운송구분: 용차','특이사항: 주의 ★'])
    original=source;accept_packet(monkeypatch,source)
    import request_review
    monkeypatch.setattr(request_review,'RequestReview',lambda *a,**kw:pytest.fail('normal import must not block on review'))
    window.show_search();window.workspace.preparation_only.setChecked(True)
    window.import_requests(())
    w=window.workspace;record=w.current
    assert record.customer=='자동합성' and record.recipient=='담당합성' and record.loading_date=='2026-11-02'
    assert record.loading_time=='09:30' and record.unloading_date=='2026-11-03'
    assert record.arrival_request=='오전 중' and record.transport=='hired' and record.urgent and record.special=='주의 ★'
    assert record.request_date=='' and window.store.intake(record.id)['state']=='unreviewed'
    assert window.pages.currentIndex()==0 and w.mode=='day' and w.selected_id==record.id
    assert not w.preparation_only.isChecked() and w.daily_list.count()==1 and w.detail.record.id==record.id
    assert w.review_button.isEnabled() and '미검토' in w.detail.intake_label.text()
    assert window.store.request_evidence(record.id)['packet']==original
    assert len(w.detail.task_actions)==5 and all(t.state=='pending' for t in record.tasks)


@pytest.mark.parametrize('lines',[[],['읽을 수 없는 제목'],['수신인: 담당자','상차일: 11/02']])
def test_missing_customer_dates_and_items_still_intake_without_guessing(window,lines):
    source=packet(lines);record=intake(window.store,source);w=window.workspace
    window.reveal_intake(record)
    assert record.customer==record.request_date==record.unloading_date==''
    assert record.loading_date==('2026-11-02' if any('11/02' in line for line in lines) else '')
    proposed=window.store.request_evidence(record.id)['classification']
    assert proposed.get('year_estimates',{})==({'loading_date':'2026-11-07'} if record.loading_date else {})
    assert not record.items and record.transport=='unknown'
    assert w.current.id==record.id and w.total_card.value.text()=='1'
    # Confirmed schedules use the day view; otherwise registration reveals the
    # actual all-period inquiry without inventing a schedule from received_day.
    listing=w.daily_list if w.mode=='day' else w.search_list
    assert '거래처 미확인' in listing.item(0).text() and '요청서 미검토' in listing.item(0).text()
    assert w.mode==('day' if record.loading_date else 'search')
    assert window.store.request_evidence(record.id)['packet']==source
    assert window.store.intake(record.id)['received_day']==record.created_at[:10]


def test_received_day_deduplicates_all_dates_and_does_not_change_dispatch_priority(window):
    day=QDate.currentDate().toString('yyyy-MM-dd')
    source=packet([f'요청일: {day}',f'상차일: {day} 09:00',f'하차일: {day}','거래처: 날짜합성'])
    record=intake(window.store,source)
    window.store.save_dispatch_plan(record.id,day,'',shipment_version=record.version)
    rows=window.store.list(on_date=day)
    assert len(rows)==1 and rows[0]['date_reasons']==('request','loading','unloading','dispatch','received')
    tomorrow=QDate.currentDate().addDays(1).toString('yyyy-MM-dd')
    window.store.save_dispatch_plan(record.id,tomorrow,'',revision=1,shipment_version=record.version)
    today=window.store.list(on_date=day)[0]
    assert not today['dispatch_on_date'] and 'received' in today['date_reasons']
    assert window.store.list(on_date=tomorrow)[0]['dispatch_on_date']


def test_unreviewed_checklist_then_review_only_changed_field_keeps_work_and_original(window,qapp):
    source=packet(['거래처: 합성원문','수신인: 가상담당','상차일: 2026-11-02'])
    record=intake(window.store,source);window.reveal_intake(record)
    archive=deepcopy(window.store.request_evidence(record.id))
    synthetic_proofs(window.store,record)
    task=record.tasks[-1];window.workspace.detail.task_toggles[task.id].click()
    latest=window.store.get(record.id);assert latest.tasks[-1].state=='done'
    dialog=review(window,latest)
    try:
        dialog.show();qapp.processEvents()
        assert dialog.inputs['customer'].text()=='합성원문'
        assert dialog.inputs['recipient'].text()=='가상담당' and dialog.loading.value()=='2026-11-02'
        assert dialog.transport.currentData()=='unknown' and dialog.unloading.value()==''
        dialog.inputs['recipient'].setText('수정 담당');dialog.save()
        saved=window.store.get(record.id)
        assert saved.recipient=='수정 담당' and saved.customer=='합성원문'
        assert saved.tasks[-1]==latest.tasks[-1] and saved.status=='active'
        metadata=window.store.intake(record.id)
        assert metadata['state']=='reviewed' and metadata['reviewed_at']
        assert window.store.request_evidence(record.id)==archive
        assert window.store.history(record.id)[0]['action']=='요청서 검토 완료'
    finally:dialog.done(QDialog.DialogCode.Rejected);dialog.deleteLater()


def test_review_cancel_leaves_registered_case_and_no_edit_still_marks_reviewed(window,qapp):
    record=intake(window.store,packet(['거래처: 취소합성']))
    before=asdict(record);dialog=review(window,record)
    try:
        dialog.show();dialog.reject()
        assert window.store.intake(record.id)['state']=='unreviewed' and asdict(window.store.get(record.id))==before
        dialog.save()
        assert window.store.intake(record.id)['state']=='reviewed'
        assert window.store.get(record.id).version==record.version+1
    finally:dialog.done(QDialog.DialogCode.Rejected);dialog.deleteLater()


def test_stale_review_cannot_overwrite_checklist_or_mark_completed(window):
    record=intake(window.store,packet(['거래처: 충돌합성']));dialog=review(window,record)
    try:
        latest=window.store.get(record.id);latest.tasks[0].state='done';window.store.save(synthetic_company(latest))
        dialog.inputs['recipient'].setText('오래된 수정');dialog.save()
        assert dialog.saved is None and '변경' in dialog.error.text()
        assert window.store.get(record.id).tasks[0].state=='done'
        assert window.store.intake(record.id)['state']=='unreviewed'
    finally:dialog.done(QDialog.DialogCode.Rejected);dialog.deleteLater()


def test_first_backup_failure_or_mid_intake_failure_has_no_partial_case_or_schema(window,monkeypatch):
    source=packet(['거래처: 실패합성']);before=hashlib.sha256(window.store.path.read_bytes()).digest()
    with monkeypatch.context() as patch:
        patch.setattr(window.store,'backup',lambda p:(_ for _ in ()).throw(ShippingError('합성 백업 실패')))
        with pytest.raises(ShippingError):intake(window.store,source)
    assert window.store.list()==[] and hashlib.sha256(window.store.path.read_bytes()).digest()==before
    import request_intake
    original=request_intake.append
    def fail(connection,record):original(connection,record);raise sqlite3.OperationalError('synthetic failure')
    monkeypatch.setattr(request_intake,'append',fail)
    with pytest.raises(ShippingError):intake(window.store,source)
    assert window.store.list()==[]
    assert not window.store.connection.execute("SELECT name FROM sqlite_master WHERE name IN ('request_intakes','request_bundles')").fetchall()


def test_backups_old_records_and_new_process_store_restore_review_state(window,tmp_path):
    old=window.store.save(synthetic_company(Shipment(customer='이전 수동 건')));old_before=asdict(old)
    record=intake(window.store,packet(['수신인: 날짜미정']))
    path=window.store.path;backup=tmp_path/'saved.sqlite3';window.store.backup(backup)
    assert asdict(window.store.get(old.id))==old_before
    with_store=ShippingStore(path)
    try:
        assert with_store.intake(record.id)['state']=='unreviewed'
        assert with_store.get(record.id).customer==''
        assert with_store.list(on_date=record.created_at[:10])[0]['id']==record.id
        with_store.review_request(with_store.get(record.id))
    finally:with_store.close()
    assert window.store.intake(record.id)['state']=='reviewed'
    window.store.restore(backup)
    assert window.store.intake(record.id)['state']=='unreviewed' and asdict(window.store.get(old.id))==old_before


def test_old_manual_records_and_read_queries_do_not_create_intake_schema(window):
    record=window.store.save(synthetic_company(Shipment(customer='기존 수동')))
    before=hashlib.sha256(window.store.path.read_bytes()).digest()
    assert window.store.intake(record.id) is None
    window.store.list();window.store.list(on_date=QDate.currentDate().toString('yyyy-MM-dd'))
    assert hashlib.sha256(window.store.path.read_bytes()).digest()==before
    with pytest.raises(ShippingError):window.store.save(synthetic_company(Shipment()))


def test_review_metadata_future_version_is_rejected_without_repair(window):
    intake(window.store,packet(['거래처: 버전합성']))
    window.store.connection.execute('UPDATE request_intake_meta SET version=9');window.store.connection.commit()
    with pytest.raises(ShippingError):window.store.list()


def test_unreviewed_queue_finds_earlier_undated_intake_and_review_count_updates(window,monkeypatch):
    import shipping_store
    with monkeypatch.context() as patch:
        patch.setattr(shipping_store,'timestamp',lambda:'2020-01-02T09:00:00+09:00')
        record=intake(window.store,packet(['수신인: 과거 합성']))
    window.workspace.refresh();w=window.workspace
    assert not w.rows and '1건' in w.intake_queue_button.text()
    w.intake_queue_button.click()
    assert w.mode=='search' and w.unreviewed_only.isChecked() and w.current.id==record.id
    assert w.scope.currentData()=='all' and w.total_card.value.text()=='1'
    window.store.review_request(window.store.get(record.id));w.refresh()
    assert not w.rows and '0건' in w.intake_queue_button.text()
    w.unreviewed_only.click();assert w.current.id==record.id


def test_review_failure_rolls_back_fields_checklist_and_review_metadata(window,monkeypatch):
    import request_intake
    record=intake(window.store,packet(['거래처: 원자합성']));before=asdict(record)
    original=request_intake.mark_reviewed
    def fail(connection,record,assignments):
        original(connection,record,assignments);raise sqlite3.OperationalError('synthetic review rollback')
    monkeypatch.setattr(request_intake,'mark_reviewed',fail)
    changed=deepcopy(record);changed.recipient='저장되면 안 됨';changed.tasks[0].state='done'
    with pytest.raises(ShippingError):window.store.review_request(changed)
    assert asdict(window.store.get(record.id))==before and window.store.intake(record.id)['state']=='unreviewed'


def test_daily_query_batches_metadata_and_keeps_indexed_received_day(window):
    for _ in range(12):intake(window.store,packet(['거래처: 조회합성']))
    trace=[];window.store.connection.set_trace_callback(trace.append)
    try:rows=window.store.list(on_date=QDate.currentDate().toString('yyyy-MM-dd'))
    finally:window.store.connection.set_trace_callback(None)
    selects=[sql for sql in trace if sql.lstrip().upper().startswith('SELECT')]
    assert len(rows)==12 and len(selects)<=3
    assert not any('SELECT * FROM request_intakes WHERE shipment_id=' in sql for sql in selects)
