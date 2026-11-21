from qa_company import selected_window
from qa_company import synthetic_company
from dataclasses import asdict
import hashlib
import pytest
from PySide6.QtCore import QDate,Qt,QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QDialog
from shipping_app import ShippingWindow
from shipping_store import Shipment,Item,ShippingError
from test_app import qapp,pump
from menu_verification import choose_action
from test_dispatch_calendar_ui import edit_plan,manual


DAY='2026-10-29'


@pytest.fixture
def window(qapp,tmp_path):
    result=selected_window(ShippingWindow(database_path=tmp_path/'synthetic.sqlite3',enable_tray=False))
    result.show();result.workspace.day.setDate(QDate.fromString(DAY,'yyyy-MM-dd'));qapp.processEvents()
    yield result
    if result.thread.isRunning():result.request_exit();pump(qapp,lambda:not result.thread.isRunning())
    qapp.processEvents()


def data(window):
    store=window.store
    recommended=store.save(synthetic_company(Shipment(customer='권장일 준비',loading_date='2026-10-30',loading_time='09:00')))
    manual_case=store.save(synthetic_company(Shipment(customer='직접 지정 준비',loading_date='2026-11-02',loading_time='15:00')))
    store.save_dispatch_plan(manual_case.id,DAY,'',shipment_version=manual_case.version)
    overlap=store.save(synthetic_company(Shipment(customer='날짜 겹침 준비',request_date=DAY,loading_date=DAY,loading_time='09:00',
        unloading_date=DAY,arrival_request='오전 중',items=[Item('합성A','2','개'),Item('합성B','3','개')])))
    store.save_dispatch_plan(overlap.id,DAY,'14:00',shipment_version=overlap.version)
    ordinary=store.save(synthetic_company(Shipment(customer='방문 일정만 해당',request_date=DAY,shipment_type='visit',visit_date=DAY)))
    other_manual=store.save(synthetic_company(Shipment(customer='다른 날 직접 지정',request_date=DAY,loading_date='2026-10-30',loading_time='09:00')))
    store.save_dispatch_plan(other_manual.id,'2026-11-04','15:20',shipment_version=other_manual.version)
    window.workspace.refresh()
    return recommended,manual_case,overlap,ordinary,other_manual


def shown(window):return {row['id'] for row in window.workspace.rows}


def test_default_off_and_filter_uses_effective_day_once_and_updates_visible_counts(window,qapp):
    rec,manual_case,overlap,ordinary,other=data(window);w=window.workspace
    assert not w.preparation_only.isChecked() and shown(window)=={overlap.id,ordinary.id} and w.total_card.value.text()=='2'
    choose_action(qapp,w.filter_button,w.preparation_only)
    assert w.preparation_only.isChecked() and shown(window)=={rec.id,manual_case.id,overlap.id}
    assert w.daily_list.count()==3 and w.total_card.value.text()=='3' and w.active_card.value.text()=='3'
    assert w.pending_card.value.text()=='2' and '배차 준비 건만 보기' in w.counts.text()
    assert next(row for row in w.rows if row['id']==overlap.id)['date_reasons']==('request','loading','unloading','dispatch')
    assert all(row['dispatch_on_date'] for row in w.rows)
    assert ordinary.id not in shown(window) and other.id not in shown(window)


def test_toggle_off_restores_ordinary_rows_and_keeps_visible_selection(window,qapp):
    rec,manual_case,overlap,ordinary,other=data(window);w=window.workspace
    w.selected_id=overlap.id;w.refresh();w.preparation_only.trigger()
    qapp.processEvents()
    assert w.current.id==overlap.id
    assert not w.detail.dispatch_edit.isVisible()
    w.detail.sections['dispatch'].toggle.click()
    assert w.detail.record.id==overlap.id and w.detail.dispatch_edit.isVisible()
    w.detail.show_section("tasks");qapp.processEvents()
    assert w.detail.task_page.isVisible()
    w.preparation_only.trigger()
    assert shown(window)=={overlap.id,ordinary.id} and w.current.id==overlap.id
    assert w.total_card.value.text()=='2' and ' · 배차 준비 건만 보기' not in w.counts.text()


def test_filter_keeps_selection_valid_when_current_ordinary_row_is_hidden(window,qapp):
    rec,manual_case,overlap,ordinary,other=data(window);w=window.workspace
    w.selected_id=ordinary.id;w.refresh();assert w.current.id==ordinary.id
    w.preparation_only.trigger()
    assert w.current.id in {rec.id,manual_case.id,overlap.id} and w.current.id==w.selected_id
    assert w.edit_button.isEnabled()


def test_date_navigation_retains_filter_and_empty_state_allows_return_to_all_cases(window,qapp):
    rec,manual_case,overlap,ordinary,other=data(window);w=window.workspace
    w.preparation_only.trigger();w.day.setDate(QDate(2026,10,30))
    assert w.preparation_only.isChecked() and not w.rows and w.total_card.value.text()=='0'
    assert w.current is None and not w.edit_button.isEnabled() and not w.source_button.isEnabled()
    assert '배차 준비할 출고가 없습니다' in w.empty_hint.text() and '해제' in w.empty_hint.text()
    w.preparation_only.trigger()
    assert shown(window)=={rec.id,other.id} and w.total_card.value.text()=='2'


def test_search_is_independent_and_returning_to_daily_retains_filter_and_date(window,qapp):
    rec,manual_case,overlap,ordinary,other=data(window);w=window.workspace
    w.preparation_only.trigger();window.search_button.click()
    assert w.preparation_only.isChecked() and not w.filter_button.isVisible() and len(w.rows)==5
    w.scope.setCurrentIndex(w.scope.findData('day'))
    assert len(w.rows)==5 and ordinary.id in shown(window)
    w.search.setText('방문 일정만');w.refresh_search();assert shown(window)=={ordinary.id}
    window.shipping_button.click()
    assert w.day.date()==QDate.fromString(DAY,'yyyy-MM-dd') and w.preparation_only.isChecked()
    assert shown(window)=={rec.id,manual_case.id,overlap.id}


def test_preparation_edit_and_reset_recompute_filter_even_when_request_date_still_matches(window,qapp):
    rec,manual_case,overlap,ordinary,other=data(window);w=window.workspace
    w.preparation_only.trigger();w.selected_id=overlap.id;w.refresh()
    edit_plan(window,lambda dialog:manual(dialog,day='2026-11-04'))
    assert overlap.id not in shown(window) and shown(window)=={rec.id,manual_case.id}
    assert '필터' in w.notice.text() or '밖으로 이동' in w.notice.text()
    w.preparation_only.trigger();assert overlap.id in shown(window)
    w.selected_id=overlap.id;w.refresh()
    edit_plan(window,lambda dialog:manual(dialog,day=DAY))
    w.preparation_only.trigger();assert shown(window)=={rec.id,manual_case.id,overlap.id}
    w.selected_id=manual_case.id;w.refresh()
    edit_plan(window,lambda dialog:dialog.mode.setCurrentIndex(dialog.mode.findData('suggested')))
    assert shown(window)=={rec.id,overlap.id} and w.total_card.value.text()=='2'


@pytest.mark.parametrize('status',['completed','cancelled'])
def test_explicit_closed_status_removes_case_without_changing_preparation_or_other_tasks(window,qapp,status):
    rec,manual_case,overlap,ordinary,other=data(window);w=window.workspace
    w.preparation_only.trigger()
    plan=window.store.dispatch_plan(overlap.id)
    overlap.status=status;overlap.cancel_reason='합성 취소' if status=='cancelled' else ''
    saved=window.store.save(synthetic_company(overlap));w.refresh()
    assert overlap.id not in shown(window) and window.store.dispatch_plan(overlap.id)==plan
    assert window.store.get(overlap.id)==saved and all(task.state=='pending' for task in saved.tasks)
    w.preparation_only.trigger();assert overlap.id in shown(window)


def test_filter_views_never_write_database_and_narrow_checkbox_is_usable(window,qapp):
    records=data(window);w=window.workspace
    before={record.id:asdict(window.store.get(record.id)) for record in records}
    digest=hashlib.sha256(window.store.path.read_bytes()).digest()
    window.resize(640,480);qapp.processEvents()
    assert window.width()==640 and window.height()==480
    assert w.filter_button.isVisible() and w.filter_button.geometry().right()<=w.filter_button.parentWidget().width()
    assert w.preparation_only in w.filter_button.menu().actions()
    w.preparation_only.trigger();w.day.setDate(QDate(2026,11,4));w.day.setDate(QDate.fromString(DAY,'yyyy-MM-dd'))
    window.search_button.click();window.shipping_button.click();w.preparation_only.trigger()
    assert {record.id:asdict(window.store.get(record.id)) for record in records}==before
    assert hashlib.sha256(window.store.path.read_bytes()).digest()==digest
    assert w.daily_list.horizontalScrollBar().maximum()==0 and w.detail.horizontalScrollBar().maximum()==0


def test_failed_filter_query_reverts_checkbox_and_retains_previous_display_and_data(window,qapp,monkeypatch):
    records=data(window);w=window.workspace
    before=shown(window);original=window.store.list
    monkeypatch.setattr(window.store,'list',lambda **kwargs:(_ for _ in ()).throw(ShippingError('합성 조회 실패')))
    w.preparation_only.trigger()
    assert not w.preparation_only.isChecked() and shown(window)==before and w.total_card.value.text()=='2'
    assert '합성 조회 실패' in w.notice.text()
    monkeypatch.setattr(window.store,'list',original)
    w.preparation_only.trigger();assert w.preparation_only.isChecked() and len(w.rows)==3 and '합성 조회 실패' not in w.notice.text()


def test_manual_registration_hidden_by_filter_is_saved_and_explained(window,qapp):
    data(window);w=window.workspace;w.preparation_only.trigger()
    failures=[];timer=QTimer();timer.setInterval(5)
    def register():
        if w.editor is None:return
        timer.stop()
        try:
            w.editor.inputs['customer'].setText('필터 밖 수동 등록')
            w.editor.shipping_company.setCurrentIndex(w.editor.shipping_company.findData('jiwoo'))
            w.editor.save_button.click();assert w.editor.saved
        except Exception as exc:failures.append(exc);w.editor.done(QDialog.DialogCode.Rejected)
    timer.timeout.connect(register);timer.start()
    try:w.new_action.trigger()
    finally:timer.stop()
    if failures:raise failures[0]
    saved=next(row for row in window.store.list() if row['customer']=='필터 밖 수동 등록')
    assert saved['id'] not in shown(window) and len(w.rows)==3 and '필터 해제' in w.notice.text()
    w.preparation_only.trigger();assert saved['id'] not in shown(window) and len(w.rows)==2
    window.search_button.click();assert saved['id'] in shown(window) and len(w.rows)==6


def test_automatic_ocr_intake_reveals_saved_case_and_clears_hiding_filter(window,qapp,monkeypatch):
    from test_request_document import packet
    from request_review import RequestReview
    import request_review
    source=packet(['거래처: 필터 밖 OCR 등록',f'요청일: {DAY}'])
    class Recognized(QDialog):
        def __init__(self,inputs,parent):
            super().__init__(parent);self.packet=source;self.message=''
        def exec(self):return QDialog.DialogCode.Accepted
    monkeypatch.setattr(request_review,'RecognitionDialog',Recognized)
    data(window);w=window.workspace;w.preparation_only.trigger()
    failures=[];timer=QTimer();timer.setInterval(5)
    def register():
        dialog=window.request_dialog
        if not isinstance(dialog,RequestReview):return
        timer.stop()
        try:dialog.save_button.click();assert dialog.saved
        except Exception as exc:failures.append(exc);dialog.done(QDialog.DialogCode.Rejected)
    timer.timeout.connect(register);timer.start()
    try:window.import_requests(())
    finally:timer.stop()
    if failures:raise failures[0]
    saved=next(row for row in window.store.list() if row['customer']=='필터 밖 OCR 등록')
    # No confirmed schedule: reveal it in all-period inquiry, while retaining
    # the independent day-view preparation filter for a later return.
    assert w.mode=='search' and w.preparation_only.isChecked() and len(w.rows)==6 and saved['id'] in shown(window)
    assert w.current.id==saved['id'] and window.store.intake(saved['id'])['state']=='unreviewed'
    assert window.store.request_evidence(saved['id'])['packet']==source and '전체 출고' in w.notice.text()
    assert '필터를 해제' not in w.notice.text() and '필터는 유지' in w.notice.text()
    assert w.current.loading_date==w.current.unloading_date==''


def test_relaunch_starts_unfiltered_without_changing_saved_shipments(window,qapp,tmp_path):
    records=data(window);w=window.workspace;w.preparation_only.trigger()
    path=window.store.path;window.request_exit();pump(qapp,lambda:not window.thread.isRunning());qapp.processEvents()
    from hotkey_settings import HotkeySettings
    from startup_verification import isolated_startup
    other=selected_window(ShippingWindow(HotkeySettings(tmp_path/'preferences.ini'),database_path=path,enable_tray=False,startup_manager=isolated_startup()))
    try:
        other.show();other.workspace.day.setDate(QDate.fromString(DAY,'yyyy-MM-dd'));qapp.processEvents()
        assert not other.workspace.preparation_only.isChecked() and len(other.workspace.rows)==2
        assert all(other.store.get(record.id).customer==record.customer for record in records)
    finally:other.request_exit();pump(qapp,lambda:not other.thread.isRunning());qapp.processEvents()
