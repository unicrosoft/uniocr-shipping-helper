from qa_company import synthetic_proofs
from qa_company import selected_window
from qa_company import synthetic_company,selected_review
from copy import deepcopy
from dataclasses import asdict
import pytest
from PySide6.QtCore import Qt, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QDialog, QMessageBox

from shipping_store import Shipment, ShippingStore, ShippingError, Item
from shipping_app import ShippingWindow
from shipping_ui import ShipmentEditor
from shipping_verification import exercise
from test_app import qapp, pump


@pytest.mark.parametrize('part',('layout','roundtrip','close'))
def test_grouped_editor_workflow(qapp,tmp_path,part):
    from editor_verification import exercise as exercise_editor
    store=ShippingStore(tmp_path/'synthetic.sqlite3')
    checks=[]
    def check(value,label):
        assert value,label
        checks.append(label)
    try:
        exercise_editor(qapp,store,tmp_path,check,part)
        assert checks
    finally:store.close()


@pytest.mark.parametrize('text',('가'*32768,'가'*32766+'😀'),ids=('bmp-overflow','astral-overflow'))
def test_wide_input_never_silently_truncates_pasted_text(qapp,tmp_path,text):
    from shipment_editor_layout import ExpandedField
    store=ShippingStore(tmp_path/'synthetic.sqlite3')
    record=store.save(synthetic_company(Shipment(customer='합성 거래처',loading_place='원래 주소')))
    dialog=selected_review(ShipmentEditor(store,record))
    expanded=ExpandedField(dialog.inputs['loading_place'],'상차지',dialog)
    try:
        expanded.show();qapp.processEvents();expanded.edit.setPlainText(text);expanded.apply()
        assert expanded.isVisible() and expanded.edit.toPlainText()==text
        assert dialog.inputs['loading_place'].text()=='원래 주소'
        assert store.get(record.id).loading_place=='원래 주소'
        expanded.edit.setPlainText('가'*32765+'😀');expanded.apply()
        assert dialog.inputs['loading_place'].text()=='가'*32765+'😀'
    finally:
        expanded.done(QDialog.DialogCode.Rejected);dialog.done(QDialog.DialogCode.Rejected);store.close()


def close(window, qapp):
    window.request_exit()
    pump(qapp, lambda: not window.thread.isRunning())
    qapp.processEvents()


def test_full_shipping_workflow_and_ocr_interoperation(qapp, tmp_path):
    window = selected_window(ShippingWindow(database_path=tmp_path/'synthetic.sqlite3', enable_tray=False))
    checks = []
    try:
        def check(condition, label):
            assert condition, label
            checks.append(label)
        identifier, expected = exercise(tmp_path, qapp, window, check)
        assert len(checks) >= 56
        close(window, qapp)
        assert window.store.connection is None
        reopened = selected_window(ShippingWindow(database_path=tmp_path/'synthetic.sqlite3', enable_tray=False))
        try:
            assert asdict(reopened.store.get(identifier)) == expected
            assert len(reopened.store.history(identifier)) >= 6
        finally: close(reopened, qapp)
    finally:
        if window.thread.isRunning(): close(window, qapp)
        qapp.clipboard().clear()


def test_editor_save_failure_stays_open_without_modifying_previous_data(qapp, tmp_path, monkeypatch):
    store = ShippingStore(tmp_path/'synthetic.sqlite3')
    saved = store.save(synthetic_company(Shipment(customer='합성 거래처')))
    dialog = selected_review(ShipmentEditor(store, saved))
    try:
        dialog.show()
        dialog.inputs['customer'].clear()
        dialog.save()
        # Incomplete Save is now a separate working copy; the later simulated
        # business write error must still keep this window and old record safe.
        assert dialog.isVisible() and not dialog.saved and dialog.draft_session.current
        assert dialog.draft_session.current['payload']['values']['record']['customer']==''
        assert '임시 작성을 저장' in dialog.error.text()
        assert asdict(store.get(saved.id)) == asdict(saved)
        dialog.inputs['customer'].setText('변경 거래처')
        monkeypatch.setattr(store, 'save', lambda *args: (_ for _ in ()).throw(ShippingError('합성 저장 실패')))
        dialog.save()
        assert dialog.isVisible() and '합성 저장 실패' == dialog.error.text()
        assert asdict(store.get(saved.id)) == asdict(saved)
    finally:
        dialog.done(QDialog.DialogCode.Rejected)
        store.close()


def test_dirty_editor_cancel_can_resume_or_discard_and_never_autosaves(qapp, tmp_path, monkeypatch):
    store = ShippingStore(tmp_path/'synthetic.sqlite3')
    saved = store.save(synthetic_company(Shipment(customer='보존 거래처')))
    dialog = selected_review(ShipmentEditor(store, saved))
    try:
        dialog.show()
        dialog.memo.setPlainText('아직 저장하지 않은 메모')
        monkeypatch.setattr(QMessageBox, 'question', lambda *args: QMessageBox.StandardButton.Cancel)
        dialog.reject()
        assert dialog.isVisible()
        monkeypatch.setattr(QMessageBox, 'question', lambda *args: QMessageBox.StandardButton.Discard)
        dialog.reject()
        assert not dialog.isVisible() and dialog.result() == QDialog.DialogCode.Rejected
        assert asdict(store.get(saved.id)) == asdict(saved)
    finally:
        dialog.done(QDialog.DialogCode.Rejected)
        store.close()


def test_excluded_checklist_can_be_restored_in_editor(qapp, tmp_path):
    store = ShippingStore(tmp_path/'synthetic.sqlite3')
    original = store.save(synthetic_company(Shipment(customer='합성 거래처')))
    original.tasks[0].excluded = True
    synthetic_proofs(store,original)
    original.tasks[-1].state = 'done'
    saved = store.save(synthetic_company(original))
    dialog = selected_review(ShipmentEditor(store, saved))
    try:
        dialog.tasks.item(0, 2).setCheckState(Qt.CheckState.Unchecked)
        dialog.save()
        assert dialog.saved.tasks[0].excluded is False
        assert dialog.saved.tasks[-1].completed_at == saved.tasks[-1].completed_at
    finally:
        dialog.done(QDialog.DialogCode.Rejected)
        store.close()


def test_invalid_database_kept_and_ocr_still_accessible(qapp, tmp_path,monkeypatch):
    path = tmp_path/'damaged.sqlite3'
    path.write_bytes(b'preserve invalid database')
    window = selected_window(ShippingWindow(database_path=path, enable_tray=False))
    try:
        assert window.workspace is None and path.read_bytes() == b'preserve invalid database'
        messages=[]
        monkeypatch.setattr(QMessageBox,'information',lambda *args:messages.append(args[2]))
        window.storage_error_button.click()
        assert str(path) in messages[0] and path.read_bytes()==b'preserve invalid database'
        window.ocr_button.click()
        assert window.pages.currentWidget() is window.ocr_page
        assert window.capture_button.isEnabled()
        window.shipping_button.click()
        assert window.pages.currentWidget() is window.shipping_page
        assert window.storage_error_button.isVisibleTo(window.shipping_page)
        assert path.read_bytes() == b'preserve invalid database'
    finally: close(window, qapp)


def test_checklist_rows_never_overlap_at_compact_size(qapp, tmp_path):
    window = selected_window(ShippingWindow(database_path=tmp_path/'synthetic.sqlite3', enable_tray=False))
    try:
        day=window.workspace.day.date().toString('yyyy-MM-dd')
        saved = window.store.save(synthetic_company(Shipment(customer='합성 거래처', request_date=day,loading_date=day)))
        synthetic_proofs(window.store,saved)
        saved.tasks[-1].state = 'done'
        window.store.save(synthetic_company(saved))
        before=asdict(window.store.get(saved.id))
        window.workspace.refresh()
        window.workspace.show_section('tasks')
        window.resize(640, 480)
        window.show()
        qapp.processEvents()
        assert window.workspace.selected_id==saved.id
        assert window.workspace.detail.task_page.isVisible()
        layout = window.workspace.task_layout
        widgets = [layout.itemAt(i).widget() for i in range(layout.count()) if layout.itemAt(i).widget()]
        assert len(widgets)>=len(saved.tasks)  # No vacuous geometry pass on an empty task page.
        for left, right in zip(widgets, widgets[1:]):
            assert left.geometry().bottom() < right.geometry().top()
        for control in window.workspace.detail.task_menu_buttons.values():
            assert control.parentWidget().rect().contains(control.geometry())
        area = window.workspace.workbench.work_scroll
        assert area.isVisible()
        assert area.verticalScrollBar().maximum() > 0
        assert asdict(window.store.get(saved.id))==before
    finally: close(window, qapp)
