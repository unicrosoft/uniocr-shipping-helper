from PySide6.QtWidgets import QMessageBox
from shipping_store import Shipment
from inquiry_verification import exercise
from request_verification import window_for,close
from test_app import qapp
from PySide6.QtTest import QTest
import delivery_storage

def test_inquiry_full_native_workflow(qapp,tmp_path):
    window=window_for(tmp_path);checks=[]
    try:
        def check(value,title):assert value,title;checks.append(title)
        exercise(qapp,window,tmp_path,check)
        assert len(checks)>=30
    finally:close(qapp,window)

def test_delivery_confirmation_cancel_keeps_existing_data(qapp,tmp_path,monkeypatch):
    window=window_for(tmp_path)
    try:
        r=window.store.save(Shipment(customer='합성',shipping_company='jiwoo'))
        window.workspace.show_inquiry('all');window.show();qapp.processEvents()
        monkeypatch.setattr(QMessageBox,'question',lambda *a:QMessageBox.StandardButton.No)
        before=window.store.history(r.id)
        window.workspace.detail.delivery_button.click()
        assert delivery_storage.read(window.store,r.id)=={'completed_at':'','revision':0}
        assert window.store.history(r.id)==before
    finally:close(qapp,window)

def test_unreviewed_queue_clears_inquiry_filters_without_changing_daily_sort(qapp,tmp_path):
    window=window_for(tmp_path);w=window.workspace
    try:
        mode=w.sort_mode
        w.inquiry.company.setCurrentIndex(w.inquiry.company.findData('hyundai'))
        w.inquiry.kind.setCurrentIndex(w.inquiry.kind.findData('visit'))
        w.inquiry.view='confirmed';w.inquiry.page=5;w.show_unreviewed()
        assert w.inquiry.company.currentData()=='all' and w.inquiry.kind.currentData()=='all'
        assert w.inquiry.view=='all' and w.inquiry.page==0 and w.sort_mode==mode and w.unreviewed_only.isChecked()
        w.show_daily();assert w.sort_mode==mode and w.mode=='day'
    finally:close(qapp,window)

def test_pending_search_does_not_replace_selection_during_unsaved_edit(qapp,tmp_path):
    from shipping_ui import ShipmentEditor
    window=window_for(tmp_path);w=window.workspace
    try:
        r=window.store.save(Shipment(customer='합성 원래 선택',shipping_company='jiwoo'))
        w.show_inquiry('all');window.show();qapp.processEvents()
        editor=ShipmentEditor(window.store,r,w);w.editor=editor;editor.show()
        editor.inputs['customer'].setText('미저장 입력 유지')
        w.search.setText('조회 결과 없음');QTest.qWait(240)
        assert w.selected_id==r.id and editor.isVisible() and editor.inputs['customer'].text()=='미저장 입력 유지'
        assert window.store.get(r.id).customer=='합성 원래 선택'
        editor.done(0);w.editor=None;w.refresh_search()
        assert not w.rows and not w.selected_id
        editor.deleteLater()
    finally:
        w.editor=None;close(qapp,window)
