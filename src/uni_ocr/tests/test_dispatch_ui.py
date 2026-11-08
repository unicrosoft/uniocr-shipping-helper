from qa_company import selected_window
from qa_company import synthetic_company
from dataclasses import asdict
import pytest
from PySide6.QtCore import QDate,QTime,QTimer
from PySide6.QtWidgets import QDialog,QMessageBox
from shipping_store import Shipment,ShippingError
from shipping_app import ShippingWindow
from dispatch_ui import DispatchEditor
from dispatch_plan import needs_review
from test_app import qapp,pump


@pytest.fixture
def window(qapp,tmp_path):
    result=selected_window(ShippingWindow(database_path=tmp_path/'synthetic.sqlite3',enable_tray=False))
    result.show();qapp.processEvents()
    yield result
    if result.thread.isRunning():result.request_exit();pump(qapp,lambda:not result.thread.isRunning())
    qapp.processEvents()


def record(window):
    saved=window.store.save(synthetic_company(Shipment(customer='합성 배차',request_date=QDate.currentDate().toString('yyyy-MM-dd'),
        loading_date='2026-10-29',loading_time='09:00',transport='own')))
    window.workspace.selected_id=saved.id;window.workspace.refresh()
    return saved


def dispose(dialog):dialog.done(QDialog.DialogCode.Rejected);dialog.deleteLater()


def set_custom(dialog,day='2026-10-28',clock='14:30'):
    dialog.mode.setCurrentIndex(dialog.mode.findData('custom'))
    dialog.schedule.known.setChecked(True);dialog.schedule.day.setDate(QDate.fromString(day,'yyyy-MM-dd'))
    dialog.schedule.time_known.setChecked(bool(clock))
    if clock:dialog.schedule.time.setTime(QTime.fromString(clock,'HH:mm'))


def test_detail_displays_suggestion_and_opens_edit_then_saves_without_closing_work(window,qapp):
    saved=record(window);before=asdict(saved);observed=[]
    assert '2026-10-28 시각 확인 필요' in window.workspace.detail.dispatch_summary.text()
    timer=QTimer();timer.setInterval(5)
    def edit():
        dialog=window.workspace.dispatch_editor
        if dialog is not None:
            timer.stop();observed.append(dialog.recommendation.text());set_custom(dialog);dialog.save_button.click()
    timer.timeout.connect(edit);timer.start()
    try:window.workspace.detail.dispatch_edit.click()
    finally:timer.stop()
    assert observed and window.workspace.dispatch_editor is None
    plan=window.store.dispatch_plan(saved.id)
    assert (plan.day,plan.clock)==('2026-10-28','14:30')
    assert '14:30' in window.workspace.detail.dispatch_summary.text()
    assert '시각 확인 필요' in window.workspace.detail.dispatch_summary.text() and '16:00' not in window.workspace.detail.dispatch_summary.text()
    assert asdict(window.store.get(saved.id))==before
    assert '14:30' in window.workspace.history.toPlainText()


def test_cancelled_manual_override_keeps_old_data_and_no_plan_extension(window,qapp,monkeypatch):
    saved=record(window);dialog=DispatchEditor(window.store,saved,window)
    try:
        dialog.show();set_custom(dialog)
        monkeypatch.setattr(QMessageBox,'question',lambda *a:QMessageBox.StandardButton.Cancel)
        dialog.reject();assert dialog.isVisible()
        monkeypatch.setattr(QMessageBox,'question',lambda *a:QMessageBox.StandardButton.Discard)
        dialog.reject();assert not dialog.isVisible()
        assert window.store.dispatch_plan(saved.id) is None and not list(window.store.path.parent.glob('before-dispatch-plan-*'))
    finally:dispose(dialog)


def test_failed_save_retains_open_editor_values_and_original_plan(window,qapp,monkeypatch):
    saved=record(window);dialog=DispatchEditor(window.store,saved,window)
    try:
        dialog.show();set_custom(dialog)
        monkeypatch.setattr(window.store,'save_dispatch_plan',lambda *a,**k:(_ for _ in ()).throw(ShippingError('합성 저장 실패')))
        dialog.save()
        assert dialog.isVisible() and dialog.save_button.isEnabled() and not dialog.saved
        assert dialog.value()==('custom','2026-10-28','14:30') and dialog.error.text()=='합성 저장 실패'
        assert window.store.dispatch_plan(saved.id) is None
    finally:dispose(dialog)


def test_custom_date_is_required_but_time_can_remain_unknown(window,qapp):
    saved=record(window);dialog=DispatchEditor(window.store,saved,window)
    try:
        dialog.show();set_custom(dialog);dialog.schedule.known.setChecked(False);dialog.save()
        assert not dialog.saved and '날짜' in dialog.error.text()
        set_custom(dialog,clock='');dialog.save()
        assert dialog.saved and window.store.dispatch_plan(saved.id).clock==''
        reopened=DispatchEditor(window.store,saved,window)
        try:assert reopened.value()==('custom','2026-10-28','') and not reopened.schedule.time_known.isChecked()
        finally:dispose(reopened)
    finally:dispose(dialog)


def test_loading_schedule_change_keeps_override_and_explicit_save_acknowledges_new_context(window,qapp):
    saved=record(window)
    plan=window.store.save_dispatch_plan(saved.id,'2026-10-28','14:30',shipment_version=saved.version)
    saved.loading_date='2026-11-02';changed=window.store.save(synthetic_company(saved))
    window.workspace.refresh();text=window.workspace.detail.dispatch_summary.text()
    assert '2026-11-01 시각 확인 필요' in text and '2026-10-28 14:30' in text and '다시 확인' in text
    assert window.store.dispatch_plan(saved.id)==plan
    dialog=DispatchEditor(window.store,changed,window)
    try:
        assert dialog.changed.text() and dialog.value()==('custom','2026-10-28','14:30')
        dialog.save()
        assert not needs_review(changed,window.store.dispatch_plan(saved.id))
        assert window.store.dispatch_plan(saved.id).day==plan.day
    finally:dispose(dialog)


def test_reset_to_advisory_keeps_previous_manual_time_in_history(window,qapp):
    saved=record(window);window.store.save_dispatch_plan(saved.id,'2026-10-27','15:00',shipment_version=saved.version)
    dialog=DispatchEditor(window.store,saved,window)
    try:
        dialog.mode.setCurrentIndex(dialog.mode.findData('suggested'));dialog.save()
        plan=window.store.dispatch_plan(saved.id)
        assert not plan.day and len(window.store.dispatch_history(saved.id))==2
        window.workspace.refresh()
        assert '2026-10-28 시각 확인 필요' in window.workspace.detail.dispatch_summary.text()
        assert '15:00' in window.workspace.history.toPlainText()
    finally:dispose(dialog)


def test_cancelled_case_preserves_manual_plan_and_never_marks_checklist_done(window,qapp):
    saved=record(window);plan=window.store.save_dispatch_plan(saved.id,'2026-10-28','14:00',shipment_version=saved.version)
    saved.status='cancelled';saved.cancel_reason='합성 취소';cancelled=window.store.save(synthetic_company(saved))
    before=asdict(cancelled);window.workspace.refresh()
    assert window.store.dispatch_plan(saved.id)==plan and '14:00' in window.workspace.detail.dispatch_summary.text()
    assert '제안 없음' in window.workspace.detail.dispatch_summary.text() and asdict(window.store.get(saved.id))==before


def test_complete_exit_can_be_cancelled_to_keep_unsaved_dispatch_edit(window,qapp,monkeypatch):
    saved=record(window);dialog=DispatchEditor(window.store,saved,window)
    window.workspace.dispatch_editor=dialog
    try:
        dialog.show();set_custom(dialog)
        monkeypatch.setattr(QMessageBox,'question',lambda *a:QMessageBox.StandardButton.Cancel)
        window.request_exit()
        assert dialog.isVisible() and window.thread.isRunning() and not window.exit_requested
        assert dialog.value()==('custom','2026-10-28','14:30') and window.store.dispatch_plan(saved.id) is None
    finally:window.workspace.dispatch_editor=None;dispose(dialog)


def test_dispatch_detail_remains_scrollable_at_narrow_window_without_horizontal_clipping(window,qapp):
    saved=record(window);window.resize(640,480);qapp.processEvents()
    assert window.workspace.current.id==saved.id
    assert window.workspace.detail.horizontalScrollBar().maximum()==0
    assert not window.workspace.detail.dispatch_edit.isVisible()
    window.workspace.detail.sections['dispatch'].toggle.click()
    window.workspace.detail.ensureWidgetVisible(window.workspace.detail.dispatch_edit)
    qapp.processEvents()
    assert window.workspace.detail.dispatch_edit.isVisible()
