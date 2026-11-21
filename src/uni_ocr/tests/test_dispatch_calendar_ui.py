from qa_company import selected_window
from qa_company import synthetic_company
from dataclasses import asdict
import hashlib
import pytest
from PySide6.QtCore import QDate,QTime,QTimer,Qt
from PySide6.QtTest import QTest
from shipping_app import ShippingWindow
from shipping_store import Shipment,Item
from test_app import qapp,pump


@pytest.fixture
def window(qapp,tmp_path):
    result=selected_window(ShippingWindow(database_path=tmp_path/'synthetic.sqlite3',enable_tray=False))
    result.show();qapp.processEvents()
    result.workspace.day.setDate(QDate(2026,10,29))
    result.workspace.set_dashboard_filter('dispatch')
    yield result
    if result.thread.isRunning():result.request_exit();pump(qapp,lambda:not result.thread.isRunning())
    qapp.processEvents()


def morning(window,**kwargs):
    values={'customer':'배차 준비 합성 출고','loading_date':'2026-10-30','loading_time':'09:00'}
    values.update(kwargs)
    record=window.store.save(synthetic_company(Shipment(**values)));window.workspace.selected_id=record.id;window.workspace.refresh()
    return record


def edit_plan(window,callback):
    failures=[];timer=QTimer();timer.setInterval(5)
    def edit():
        dialog=window.workspace.dispatch_editor
        if dialog is None:return
        timer.stop()
        try:
            callback(dialog);dialog.save_button.click()
            assert dialog.saved,dialog.error.text()
        except Exception as exc:failures.append(exc);dialog.accept()
    timer.timeout.connect(edit);timer.start()
    try:window.workspace.detail.dispatch_edit.click()
    finally:timer.stop()
    if failures:raise failures[0]


def manual(dialog,day='2026-10-27',clock='14:30'):
    dialog.mode.setCurrentIndex(dialog.mode.findData('custom'))
    dialog.schedule.known.setChecked(True);dialog.schedule.day.setDate(QDate.fromString(day,'yyyy-MM-dd'))
    dialog.schedule.time_known.setChecked(bool(clock))
    if clock:dialog.schedule.time.setTime(QTime.fromString(clock,'HH:mm'))


def test_recommendation_only_case_is_visible_with_reason_and_unique_summary_count(window,qapp):
    record=morning(window,items=[Item('합성A','2','개'),Item('합성B','3','개')])
    w=window.workspace
    assert w.current.id==record.id and len(w.rows)==1
    assert w.total_card.value.text()=='1' and w.active_card.value.text()=='1' and w.pending_card.value.text()=='1'
    item=w.daily_list.item(0)
    assert '배차 준비 · 권장 시각 확인 필요' in item.text() and '이 날짜에 표시된 이유: 배차 준비' in item.toolTip()
    assert '2026-10-29 시각 확인 필요' in w.detail.dispatch_summary.text()
    assert window.store.dispatch_plan(record.id) is None


def test_all_four_matching_dates_do_not_duplicate_rows_or_counts(window,qapp):
    record=morning(window,request_date='2026-10-29',loading_date='2026-10-29',unloading_date='2026-10-29')
    window.store.save_dispatch_plan(record.id,'2026-10-29','',shipment_version=record.version);window.workspace.refresh()
    w=window.workspace
    assert len(w.rows)==w.daily_list.count()==1 and w.total_card.value.text()=='1'
    assert w.rows[0]['date_reasons']==('request','loading','unloading','dispatch')
    assert '직접 지정 시간 미정' in w.daily_list.item(0).text()
    assert '요청일 · 상차일 · 하차일 · 배차 준비' in w.daily_list.item(0).toolTip()


def test_gui_edit_moves_preparation_only_case_and_reset_returns_to_recommended_day(window,qapp):
    record=morning(window);w=window.workspace
    edit_plan(window,lambda dialog:manual(dialog))
    assert not w.rows and w.total_card.value.text()=='0' and '준비 필터에서 제외' in w.notice.text() and '2026-10-29' in w.notice.text()
    w.day.setDate(QDate(2026,10,27));assert w.current.id==record.id and '직접 지정 14:30' in w.daily_list.item(0).text()
    edit_plan(window,lambda dialog:dialog.mode.setCurrentIndex(dialog.mode.findData('suggested')))
    assert not w.rows and '준비 필터에서 제외' in w.notice.text() and '2026-10-27' in w.notice.text()
    w.day.setDate(QDate(2026,10,29));assert w.current.id==record.id and '권장 시각 확인 필요' in w.daily_list.item(0).text()
    assert len(window.store.dispatch_history(record.id))==2


def test_loading_change_keeps_manual_calendar_day_and_shows_recheck_note(window,qapp):
    record=morning(window)
    plan=window.store.save_dispatch_plan(record.id,'2026-10-29','14:00',shipment_version=record.version)
    record.loading_date='2026-11-02';window.store.save(synthetic_company(record));window.workspace.refresh()
    w=window.workspace
    assert w.current.id==record.id and '일정 확인' in w.daily_list.item(0).text()
    assert '다시 확인' in w.detail.dispatch_summary.text() and window.store.dispatch_plan(record.id)==plan
    w.day.setDate(QDate(2026,11,1));assert not w.rows


def test_selected_day_search_uses_same_membership_and_preserves_day_round_trip(window,qapp):
    record=morning(window);w=window.workspace
    window.search_button.click();w.scope.setCurrentIndex(w.scope.findData('day'));w.refresh()
    assert len(w.rows)==1 and w.current.id==record.id and '배차 준비' in w.search_list.item(0).text()
    item=w.search_list.item(0)
    QTest.mouseClick(w.search_list.viewport(),Qt.MouseButton.LeftButton,pos=w.search_list.visualItemRect(item).center())
    assert w.detail_panel.isVisible() and '시각 확인 필요' in w.detail.dispatch_summary.text() and '16:00' not in w.detail.dispatch_summary.text()
    w.close_detail.click();assert not w.detail_panel.isVisible()
    w.scope.setCurrentIndex(w.scope.findData('all'));assert len(w.rows)==1
    window.shipping_button.click();assert w.day.date()==QDate(2026,10,29) and w.current.id==record.id


@pytest.mark.parametrize('status',['completed','cancelled'])
def test_closed_case_leaves_preparation_day_but_keeps_original_date_history(window,qapp,status):
    record=morning(window,request_date='2026-10-26')
    record.status=status;record.cancel_reason='합성 취소' if status=='cancelled' else ''
    closed=window.store.save(synthetic_company(record));window.workspace.refresh();w=window.workspace
    assert not w.rows and w.total_card.value.text()=='0'
    w.set_dashboard_filter('all');w.day.setDate(QDate(2026,10,26))
    assert not w.rows  # The request day alone is not a scheduled loading day.
    w.day.setDate(QDate(2026,10,30));assert w.current.id==record.id and w.total_card.value.text()=='1'
    assert w.active_card.value.text()=='0' and w.pending_card.value.text()=='0' and window.store.get(record.id)==closed


def test_narrow_card_keeps_preparation_details_and_viewing_dates_never_changes_record(window,qapp):
    record=morning(window);before=asdict(record);digest=hashlib.sha256(window.store.path.read_bytes()).digest()
    window.resize(640,480);qapp.processEvents();w=window.workspace
    item=w.daily_list.item(0);rect=w.daily_list.visualItemRect(item)
    assert rect.height()==68 and '배차 준비' in item.text() and '배차 준비' in item.toolTip()
    w.detail.sections['dispatch'].open()
    assert w.detail.dispatch_summary.text() and w.detail.dispatch_edit.isVisible()
    assert w.daily_list.horizontalScrollBar().maximum()==0 and w.detail.horizontalScrollBar().maximum()==0
    # The compact summary can now leave enough space for the whole card; otherwise it must scroll.
    assert rect.height()<=w.daily_list.viewport().height() or w.daily_list.verticalScrollBar().maximum()>0
    w.daily_list.verticalScrollBar().setValue(w.daily_list.verticalScrollBar().maximum());qapp.processEvents()
    assert w.daily_list.visualItemRect(item).bottom()<=w.daily_list.viewport().height()
    for day in (QDate(2026,10,30),QDate(2026,10,28),QDate(2026,10,29)):w.day.setDate(day)
    assert w.current.id==record.id and asdict(window.store.get(record.id))==before
    assert hashlib.sha256(window.store.path.read_bytes()).digest()==digest
