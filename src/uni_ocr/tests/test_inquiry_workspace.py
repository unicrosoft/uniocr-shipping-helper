"""Real query controls and editors on isolated synthetic storage."""
from dataclasses import asdict
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from shipping_store import Shipment
from request_verification import window_for, close
from test_app import qapp


def settle(app):
    app.processEvents(); QTest.qWait(50); app.processEvents()


def test_condition_dialog_preserves_query_results_widgets_and_storage(qapp, tmp_path):
    window = window_for(tmp_path); w = window.workspace
    try:
        records = [window.store.save(Shipment(customer=f'합성 조건 {i}', shipping_company='jiwoo')) for i in range(103)]
        before = {r.id: asdict(r) for r in records}
        w.show_inquiry('all'); window.show(); window.resize(960, 650); settle(qapp)
        assert w.inquiry.count == 103 and len(w.rows) == 100
        selected = w.selected_id; detail = w.detail; height = detail.viewport().height()
        changes = window.store.connection.total_changes
        w.inquiry.conditions_button.click(); settle(qapp)
        assert w.inquiry.active_dialog is QApplication.activeModalWidget()
        assert detail.viewport().height() == height
        assert w.inquiry.company.isVisible() and w.unreviewed_only.isVisible()
        w.inquiry.company.setCurrentIndex(w.inquiry.company.findData('hyundai')); settle(qapp)
        assert w.inquiry.count == 0 and not w.rows  # Immediate query while the condition dialog owns modality.
        assert w.notice.isVisible()  # Empty/hidden details must not swallow status or errors.
        w.inquiry.company.setCurrentIndex(w.inquiry.company.findData('jiwoo')); settle(qapp)
        assert w.inquiry.count == 103 and len(w.rows) == 100
        assert '(주)지우' in w.inquiry.summary.toolTip()
        control = w.inquiry.company; w.inquiry.dialog.reject(); settle(qapp)
        assert w.inquiry.active_dialog is None and control.currentData() == 'jiwoo'
        w.inquiry.conditions_button.click(); settle(qapp)
        assert w.inquiry.company is control
        w.inquiry.dialog.reject(); w.inquiry.next.click(); settle(qapp)
        assert w.inquiry.page == 1 and len(w.rows) == 3 and w.inquiry.count == 103
        assert w.detail is detail and window.store.connection.total_changes == changes
        assert {r.id: asdict(window.store.get(r.id)) for r in records} == before
        assert w.search_detail_actions.isVisible()
        assert not w.search_review_button.isEnabled()  # No original request was invented.
        w.notice.setText('합성 안내 · 원문과 자료는 유지됩니다.')
        assert w.search_notice.text() == w.notice.text() and w.search_notice.toolTip() == w.notice.text()
        w.collapse_search(); settle(qapp); assert w.notice.isVisible()
        w.show_daily(); settle(qapp)
        assert not w.search_detail_actions.isVisible()
    finally:
        if w.inquiry.active_dialog: w.inquiry.dialog.reject()
        close(qapp, window)


def test_status_combo_and_legacy_status_actions_have_identical_query_semantics(qapp, tmp_path):
    window = window_for(tmp_path); w = window.workspace
    try:
        window.store.save(Shipment(customer='합성 진행', shipping_company='jiwoo'))
        window.store.save(Shipment(customer='합성 완료', shipping_company='jiwoo', status='completed'))
        w.show_inquiry('all'); window.show(); settle(qapp)
        w.status_choice.setCurrentIndex(w.status_choice.findData('completed')); settle(qapp)
        assert w.status_value == 'completed' and [r['customer'] for r in w.rows] == ['합성 완료']
        w.filter_buttons[''].click(); settle(qapp)
        assert w.status_choice.currentData() == '' and w.inquiry.count == 2
        w.show_unreviewed(); settle(qapp)
        assert w.status_choice.currentData() == ''
    finally: close(qapp, window)


def test_condition_entry_and_pending_query_cannot_discard_unsaved_editor(qapp, tmp_path):
    from shipping_ui import ShipmentEditor
    window = window_for(tmp_path); w = window.workspace; editor = None
    try:
        record = window.store.save(Shipment(customer='합성 편집 보호', shipping_company='jiwoo'))
        w.show_inquiry('all'); window.show(); settle(qapp)
        editor = ShipmentEditor(window.store, record, w); w.editor = editor; editor.show()
        editor.memo.setPlainText('합성 미저장 메모')
        w.inquiry.open_conditions(); settle(qapp)
        assert w.inquiry.active_dialog is None
        w.search.setText('조회 결과 없음'); QTest.qWait(240)
        assert w.selected_id == record.id and editor.memo.toPlainText() == '합성 미저장 메모'
        assert window.store.get(record.id).memo == ''
        editor.done(0); w.editor = None; w.refresh_search(); settle(qapp)
        assert not w.rows and not w.selected_id
    finally:
        if editor is not None: editor.done(0); editor.deleteLater()
        w.editor = None; close(qapp, window)
