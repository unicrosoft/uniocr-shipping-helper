"""The standalone preview transfer must respect shipping shortcuts and persistence."""
from qa_company import synthetic_company,selected_review
from dataclasses import asdict
from datetime import date
import hashlib
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QDialog
from core import Word
from shipping_store import Shipment,ShippingStore
from shipping_ui import ShipmentEditor
from test_app import qapp,pump
from test_request_review import window
from test_preview_copy import drag
from test_capture_clipboard import assert_protected


def prepare_ocr(window,qapp):
    QTest.mouseClick(window.ocr_button,Qt.MouseButton.LeftButton)
    image=QImage(800,400,QImage.Format.Format_RGB888);image.fill(Qt.GlobalColor.white)
    window.view.set_page(image,[Word('합성번호 12O34 확인',((30,30),(650,30),(650,100),(30,100)),0,0,.99)])
    window.view.select([0]);qapp.processEvents()
    drag(window.preview,5,10)
    assert window.preview.textCursor().selectedText()=='12O34'


def test_shipping_navigation_and_preview_copy_never_write_existing_record(window,qapp):
    old=window.store.save(synthetic_company(Shipment(customer='기존 합성 출고',request_date=date.today().isoformat(),memo='유지할 메모')))
    before=asdict(old);history=window.store.history(old.id)
    digest=hashlib.sha256(window.store.path.read_bytes()).hexdigest()
    prepare_ocr(window,qapp);window.copy_text('prior')
    QTest.keyClick(window.preview,Qt.Key.Key_C,Qt.KeyboardModifier.ControlModifier)
    pump(qapp,lambda:qapp.clipboard().text()=='12O34');assert_protected(qapp.clipboard().mimeData())
    QTest.mouseClick(window.shipping_button,Qt.MouseButton.LeftButton)
    assert window.pages.currentIndex()==0
    QTest.mouseClick(window.ocr_button,Qt.MouseButton.LeftButton)
    assert window.pages.currentIndex()==1 and window.view.words[0].text=='합성번호 12O34 확인'
    window.view.setFocus();QTest.keyClick(window.view,Qt.Key.Key_C,Qt.KeyboardModifier.ControlModifier)
    pump(qapp,lambda:qapp.clipboard().text()=='합성번호 12O34 확인')
    assert asdict(window.store.get(old.id))==before and window.store.history(old.id)==history
    assert hashlib.sha256(window.store.path.read_bytes()).hexdigest()==digest


def test_shipping_memo_keeps_its_own_copy_and_save_semantics(window,qapp):
    record=window.store.save(synthetic_company(Shipment(customer='합성 메모 출고',memo='수정 전 메모')))
    prepare_ocr(window,qapp)
    editor=selected_review(ShipmentEditor(window.store,record,window))
    try:
        editor.show();editor.tabs.setCurrentIndex(editor.tabs.count()-1);qapp.processEvents()
        editor.memo.setPlainText('사용자가 고친 출고 메모');editor.memo.setFocus();editor.memo.selectAll()
        window.copy_text('stale OCR copy')
        QTest.keyClick(editor.memo,Qt.Key.Key_C,Qt.KeyboardModifier.ControlModifier)
        pump(qapp,lambda:qapp.clipboard().text()=='사용자가 고친 출고 메모')
        assert window.view.words[0].text=='합성번호 12O34 확인'
        editor.save();assert editor.saved is not None
        assert window.store.get(record.id).memo=='사용자가 고친 출고 메모'
    finally:editor.done(QDialog.DialogCode.Rejected);editor.deleteLater()


def test_checklist_save_survives_partial_copy_navigation_and_database_reopen(window,qapp):
    record=window.store.save(synthetic_company(Shipment(customer='체크리스트 합성 출고',request_date=date.today().isoformat(),loading_date=date.today().isoformat())))
    window.workspace.refresh();qapp.processEvents()
    toggle=window.workspace.detail.task_toggles[record.tasks[0].id]
    QTest.mouseClick(toggle,Qt.MouseButton.LeftButton)
    saved=window.store.get(record.id);assert saved.tasks[0].state=='done' and saved.tasks[0].completed_at
    before=asdict(saved)
    prepare_ocr(window,qapp);QTest.mouseClick(window.copy_button,Qt.MouseButton.LeftButton)
    pump(qapp,lambda:qapp.clipboard().text()=='12O34')
    QTest.mouseClick(window.shipping_button,Qt.MouseButton.LeftButton)
    assert asdict(window.store.get(record.id))==before
    reopened=ShippingStore(window.store.path)
    try:assert asdict(reopened.get(record.id))==before
    finally:reopened.close()
