from qa_company import selected_window
from qa_company import selected_review
import pytest
from PySide6.QtCore import QTimer,Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QMessageBox,QDialog
from shipping_app import ShippingWindow
from shipping_store import ShippingError
from dictionary_ui import DictionaryEditor,DictionaryManager
from request_review import RequestReview,ArchiveViewer
from test_request_document import packet
from test_app import qapp,pump
from test_capture_clipboard import assert_protected


@pytest.fixture
def window(qapp,tmp_path):
    result=selected_window(ShippingWindow(database_path=tmp_path/'synthetic.sqlite3',enable_tray=False))
    result.show();qapp.processEvents()
    yield result
    if result.thread.isRunning():result.request_exit();pump(qapp,lambda:not result.thread.isRunning())
    qapp.processEvents();qapp.clipboard().clear()


def dispose(dialog):
    dialog.done(QDialog.DialogCode.Rejected);dialog.deleteLater()


def test_editor_requires_explicit_approval_and_cancel_does_not_create_dictionary(window,qapp,monkeypatch):
    editor=DictionaryEditor(window.store,window,kind='label',expression='고객사',target='customer')
    try:
        editor.show();qapp.processEvents()
        assert window.store.dictionary_entries()==()
        editor.expression.setText('고객 업체')
        monkeypatch.setattr(QMessageBox,'question',lambda *a:QMessageBox.StandardButton.Cancel)
        editor.reject();assert editor.isVisible()
        monkeypatch.setattr(QMessageBox,'question',lambda *a:QMessageBox.StandardButton.Discard)
        editor.reject();assert not editor.isVisible() and window.store.dictionary_entries()==()
    finally:dispose(editor)


def test_editor_approval_validation_failure_and_save_failure_retain_edit(window,qapp,monkeypatch):
    editor=DictionaryEditor(window.store,window,kind='customer',expression='가상A',target='가상A')
    try:
        editor.show();editor.approve_button.click()
        assert editor.isVisible() and '같습니다' in editor.error.text() and editor.saved is None
        editor.customer.setText('주식회사 가상A')
        original=window.store.approve_dictionary
        monkeypatch.setattr(window.store,'approve_dictionary',lambda *a,**k:(_ for _ in ()).throw(ShippingError('합성 저장 실패')))
        editor.approve_button.click()
        assert editor.error.text()=='합성 저장 실패' and editor.customer.text()=='주식회사 가상A'
        monkeypatch.setattr(window.store,'approve_dictionary',original)
        editor.approve_button.click()
        assert editor.saved and not editor.isVisible() and window.store.dictionary_entries()==(editor.saved,)
    finally:dispose(editor)


def test_manager_search_edit_delete_confirmation_and_restart_storage(window,qapp,monkeypatch):
    first=window.store.approve_dictionary('label','고객사','customer')
    window.store.approve_dictionary('customer','가상A','표준 가상A')
    manager=DictionaryManager(window.store,window)
    try:
        manager.show();qapp.processEvents()
        assert manager.table.topLevelItemCount()==2
        manager.search.setText('고객사');assert manager.table.topLevelItemCount()==1
        manager.table.setCurrentItem(manager.table.topLevelItem(0))
        timer=QTimer();timer.setInterval(5)
        def edit():
            if manager.editor is not None:
                timer.stop();manager.editor.expression.setText('발주 회사');manager.editor.approve_button.click()
        timer.timeout.connect(edit);timer.start()
        try:manager.edit_button.click()
        finally:timer.stop()
        assert window.store.dictionary_entries()[1].expression=='발주 회사'
        manager.search.clear()
        item=next(manager.table.topLevelItem(i) for i in range(manager.table.topLevelItemCount())
                  if manager.table.topLevelItem(i).data(0,Qt.ItemDataRole.UserRole).id==first.id)
        manager.table.setCurrentItem(item)
        monkeypatch.setattr(QMessageBox,'question',lambda *a:QMessageBox.StandardButton.No)
        manager.delete_button.click();assert len(window.store.dictionary_entries())==2
        monkeypatch.setattr(QMessageBox,'question',lambda *a:QMessageBox.StandardButton.Yes)
        manager.delete_button.click();assert len(window.store.dictionary_entries())==1
    finally:dispose(manager)


def test_review_can_approve_selection_without_replacing_current_edits_and_next_review_uses_dictionary(window,qapp):
    source=packet(['고객사: 가상A','특이사항: LOCAL123 O1OI'])
    review=selected_review(RequestReview(window.store,source,window))
    try:
        review.show();review.inputs['customer'].setText('주식회사 가상A');review.memo.setPlainText('현재 검수 유지')
        raw_before=tuple(review.evidence.view.words)
        review.evidence.view.select([next(i for i,w in enumerate(raw_before) if w.text=='고객사:')])
        timer=QTimer();timer.setInterval(5)
        def approve_label():
            editor=review.dictionary_dialog
            if isinstance(editor,DictionaryEditor):
                timer.stop();editor.expression.setText('고객사');editor.approve_button.click()
        timer.timeout.connect(approve_label);timer.start()
        try:review.dictionary_label_button.click()
        finally:timer.stop()
        assert review.inputs['customer'].text()=='주식회사 가상A' and review.memo.toPlainText()=='현재 검수 유지'
        assert review.classification.record.customer=='' and tuple(review.evidence.view.words)==raw_before
        window.store.approve_dictionary('customer','가상A','주식회사 가상A')
        next_review=selected_review(RequestReview(window.store,source,window))
        try:
            next_review.show();qapp.processEvents()
            assert next_review.inputs['customer'].text()=='주식회사 가상A'
            assert len(next_review.classification.dictionary)==2
            next_review.evidence.tabs.setCurrentIndex(1);next_review.evidence.text.selectAll()
            QTest.keyClick(next_review.evidence.text,Qt.Key.Key_C,Qt.KeyboardModifier.ControlModifier)
            pump(qapp,lambda:qapp.clipboard().text()=='고객사: 가상A\n특이사항: LOCAL123 O1OI')
            assert_protected(qapp.clipboard().mimeData())
            next_review.save();assert next_review.saved
            archive=window.store.request_evidence(next_review.saved.id)
            for rule in window.store.dictionary_entries():window.store.delete_dictionary(rule.id,rule.revision)
            viewer=ArchiveViewer(archive,window)
            try:
                text=viewer.dictionary_text.toPlainText()
                assert '고객사' in text and '주식회사 가상A' in text
                assert archive['packet']==source and archive['reviewed']['customer']=='주식회사 가상A'
            finally:dispose(viewer)
        finally:dispose(next_review)
    finally:dispose(review)


def test_review_customer_registration_prefills_raw_value_and_reviewed_standard_name(window,qapp):
    review=selected_review(RequestReview(window.store,packet(['거래처: 가상A(주)']),window))
    try:
        review.show();review.inputs['customer'].setText('주식회사 가상A')
        observed=[];timer=QTimer();timer.setInterval(5)
        def approve():
            editor=review.dictionary_dialog
            if isinstance(editor,DictionaryEditor):
                timer.stop();observed.append(editor.values());editor.approve_button.click()
        timer.timeout.connect(approve);timer.start()
        try:review.dictionary_customer_button.click()
        finally:timer.stop()
        assert observed==[('customer','가상A(주)','주식회사 가상A')]
        assert len(window.store.dictionary_entries())==1 and not window.store.list()
        assert review.classification.record.customer=='가상A(주)'
    finally:dispose(review)


def test_main_dictionary_button_and_cancelled_full_exit_preserve_unsaved_editor(window,qapp,monkeypatch):
    observed=[];timer=QTimer();timer.setInterval(5)
    def opened():
        if window.dictionary_dialog is not None:
            timer.stop();observed.append(True);window.dictionary_dialog.accept()
    timer.timeout.connect(opened);timer.start()
    try:window.workspace.dictionary_action.trigger()
    finally:timer.stop()
    assert observed and window.dictionary_dialog is None
    manager=DictionaryManager(window.store,window);editor=DictionaryEditor(window.store,manager)
    window.dictionary_dialog=manager;manager.editor=editor
    try:
        manager.show();editor.show();editor.expression.setText('편집 유지')
        monkeypatch.setattr(QMessageBox,'question',lambda *a:QMessageBox.StandardButton.Cancel)
        window.request_exit()
        assert editor.isVisible() and manager.isVisible() and window.thread.isRunning() and not window.exit_requested
        assert editor.expression.text()=='편집 유지' and window.store.dictionary_entries()==()
    finally:
        window.dictionary_dialog=None;manager.editor=None;dispose(editor);dispose(manager)
