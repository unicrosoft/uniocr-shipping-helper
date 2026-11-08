from qa_company import selected_window
from qa_company import synthetic_company,selected_review
from dataclasses import asdict
import time
import threading
import pytest
from PySide6.QtCore import Qt,QTimer,QDate,QPoint
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QDialog,QMessageBox
from shipping_app import ShippingWindow
from shipping_store import ShippingError,Shipment
from request_document import SourceInput,build_packet,png_bytes
from request_review import RequestReview,ArchiveViewer,RecognitionDialog
from core import selection_text
from test_request_document import packet,words
from test_app import qapp,pump
from test_capture_clipboard import assert_protected


@pytest.fixture
def window(qapp,tmp_path):
    result=selected_window(ShippingWindow(database_path=tmp_path/'synthetic.sqlite3',enable_tray=False))
    result.show();qapp.processEvents()
    yield result
    if result.thread.isRunning():result.request_exit();pump(qapp,lambda:not result.thread.isRunning())
    qapp.processEvents();qapp.clipboard().clear()


def test_review_selection_assignment_direct_edit_registration_and_protected_original_copy(window,qapp):
    source=packet(['거래처: 합성원문','수신인: 가상수신','상차일: 2026-10-28'])
    before=source
    review=selected_review(RequestReview(window.store,source,window))
    try:
        review.show();qapp.processEvents()
        customer=review.inputs['customer']
        assert customer.isVisible() and customer.mapTo(review,QPoint(0,0)).x()>review.width()//3
        assert review.save_button.mapTo(review,QPoint(0,0)).x()>review.width()//3
        assert review.inputs['customer'].text()=='합성원문'
        recipient=next(i for i,w in enumerate(review.evidence.view.words) if w.text=='가상수신')
        review.evidence.view.select([recipient])
        review.target.setCurrentIndex(review.target.findData('recipient'))
        review.assign_button.click()
        assert review.inputs['recipient'].text()=='가상수신'
        assert review.assignments[0]['word_indices']==[recipient]
        review.inputs['customer'].setText('직접 검수 수정')
        review.evidence.tabs.setCurrentIndex(1)
        review.evidence.text.selectAll()
        QTest.keyClick(review.evidence.text,Qt.Key.Key_C,Qt.KeyboardModifier.ControlModifier)
        pump(qapp,lambda:qapp.clipboard().text()==selection_text(source.sources[0].pages[0].words))
        assert_protected(qapp.clipboard().mimeData())
        review.save()
        assert review.saved is not None and source==before
        archive=window.store.request_evidence(review.saved.id)
        assert archive['reviewed']['customer']=='직접 검수 수정'
        assert archive['classification']['proposed']['customer']=='합성원문'
        assert archive['packet']==source and len(archive['assignments'])==1
    finally:review.done(QDialog.DialogCode.Rejected);review.deleteLater()


def test_cancelled_review_never_adds_schema_or_saves_proposal(window,qapp,monkeypatch):
    review=selected_review(RequestReview(window.store,packet(['거래처: 합성 원문']),window))
    try:
        review.show();review.inputs['customer'].setText('저장 안 함')
        monkeypatch.setattr(QMessageBox,'question',lambda *a:QMessageBox.StandardButton.Discard)
        review.reject()
        assert not review.isVisible() and window.store.list()==[]
        assert not window.store.connection.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='request_bundles'").fetchone()
        assert not list(window.store.path.parent.glob('before-request-archive-*'))
    finally:review.done(QDialog.DialogCode.Rejected);review.deleteLater()


def test_review_failure_stays_open_without_losing_edits_or_adding_record(window,qapp,monkeypatch):
    review=selected_review(RequestReview(window.store,packet(['거래처: 합성원문']),window))
    try:
        review.show();review.memo.setPlainText('실패해도 유지할 메모')
        monkeypatch.setattr(window.store,'register_request',lambda *a:(_ for _ in ()).throw(ShippingError('합성 저장 실패')))
        review.save()
        assert review.saved is None and review.isVisible() and review.save_button.isEnabled()
        assert review.error.text()=='합성 저장 실패' and review.memo.toPlainText()=='실패해도 유지할 메모'
        assert window.store.list()==[]
    finally:review.done(QDialog.DialogCode.Rejected);review.deleteLater()


def test_bad_date_assignment_preserves_existing_input_and_ocr(window,qapp):
    review=selected_review(RequestReview(window.store,packet(['거래처: 합성원문','상차일: 2026-10-28','납품일: 10/29']),window))
    try:
        review.show()
        before=review.loading.value()
        review.evidence.view.select([next(i for i,w in enumerate(review.evidence.view.words) if w.text=='10/29')])
        review.target.setCurrentIndex(review.target.findData('loading_date'))
        review.assign_selection()
        assert review.loading.value()==before and '연도' in review.error.text()
        # The approved same-document year rule fills the separate unloading field.
        assert review.unloading.value()=='2026-10-29' and not review.assignments
    finally:review.done(QDialog.DialogCode.Rejected);review.deleteLater()


def test_readonly_archive_copies_initial_and_used_ocr_separately_after_shipping_edit(window,qapp):
    source=packet(['거래처: 합성원문'],original=['거래처: 처음원문 O1OI'])
    review=selected_review(RequestReview(window.store,source,window));review.save()
    saved=window.store.get(review.saved.id);saved.customer='이후 수정';window.store.save(synthetic_company(saved))
    archive=window.store.request_evidence(saved.id)
    viewer=ArchiveViewer(archive,window)
    try:
        viewer.show();qapp.processEvents()
        assert viewer.evidence.view.words==list(source.sources[0].pages[0].words)
        viewer.evidence.mode.setCurrentIndex(viewer.evidence.mode.findData(1))
        assert viewer.evidence.view.words==list(source.sources[0].pages[0].original_words)
        viewer.evidence.view.select([len(viewer.evidence.view.words)-1])
        viewer.evidence.copy_selection()
        pump(qapp,lambda:qapp.clipboard().text()=='O1OI')
        assert archive['reviewed']['customer']=='합성원문' and window.store.get(saved.id).customer=='이후 수정'
        assert_protected(qapp.clipboard().mimeData())
    finally:viewer.reject();viewer.deleteLater();review.deleteLater()


def test_async_recognition_cancel_does_not_open_review_or_write_database(window,qapp,tmp_path,monkeypatch):
    import request_document
    from PIL import Image
    path=tmp_path/'synthetic.png';Image.new('RGB',(300,200),'white').save(path)
    class Engine:
        def recognize(self,image):time.sleep(.1);return words(['거래처: 합성원문'])
    monkeypatch.setattr(request_document,'LocalOCR',Engine)
    timer=QTimer();timer.setInterval(5)
    def cancel():
        dialog=window.request_dialog
        if isinstance(dialog,RecognitionDialog):dialog.cancel()
    timer.timeout.connect(cancel);timer.start()
    try:window.import_requests((SourceInput(path=str(path)),))
    finally:timer.stop()
    assert window.request_dialog is None and not window.store.list()
    assert '취소' in window.workspace.notice.text()


def test_complete_exit_waits_for_request_worker_without_registering_partial_data(window,qapp,tmp_path,monkeypatch):
    import request_document
    from PIL import Image
    path=tmp_path/'synthetic.png';Image.new('RGB',(300,200),'white').save(path)
    started=threading.Event()
    class Engine:
        def recognize(self,image):started.set();time.sleep(.15);return words(['거래처: 합성원문'])
    monkeypatch.setattr(request_document,'LocalOCR',Engine)
    timer=QTimer();timer.setInterval(5)
    def quit_request():
        if isinstance(window.request_dialog,RecognitionDialog) and started.is_set():timer.stop();window.request_exit()
    timer.timeout.connect(quit_request);timer.start()
    try:window.import_requests((SourceInput(path=str(path)),))
    finally:timer.stop()
    pump(qapp,lambda:not window.thread.isRunning())
    qapp.processEvents()
    assert window.store.connection is None and window.request_dialog is None
    from shipping_store import ShippingStore
    reopened=ShippingStore(window.store.path)
    try:assert not reopened.list()
    finally:reopened.close()


def test_complete_exit_can_be_cancelled_when_review_has_unsaved_user_edits(window,qapp,monkeypatch):
    review=selected_review(RequestReview(window.store,packet(['거래처: 합성원문']),window))
    window.request_dialog=review
    try:
        review.show();review.memo.setPlainText('유지할 검수 메모')
        monkeypatch.setattr(QMessageBox,'question',lambda *a:QMessageBox.StandardButton.Cancel)
        window.request_exit()
        assert review.isVisible() and window.thread.isRunning() and not window.exit_requested
        assert review.memo.toPlainText()=='유지할 검수 메모' and not window.store.list()
    finally:
        window.request_dialog=None
        review.done(QDialog.DialogCode.Rejected);review.deleteLater()
