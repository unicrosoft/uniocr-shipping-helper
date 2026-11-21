"""Native menu interaction for opt-in synthetic UI verification only."""
from PySide6.QtCore import Qt,QTimer,QPoint,QRect
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QToolButton,QDialog
import time


def drive_editor(application,workspace,action,fill,*,timeout_ms=5000):
    """Wait for the actual modal, including time spent inside its parent menu."""
    failures=[];handled=[]
    timer=QTimer();timer.setInterval(20)
    watchdog=QTimer();watchdog.setSingleShot(True)
    def edit():
        dialog=workspace.editor
        if dialog is None or not dialog.isVisible():return
        timer.stop();handled.append(True)
        try:
            if not dialog.record.version:
                dialog.shipping_company.setCurrentIndex(dialog.shipping_company.findData('jiwoo'))
            fill(dialog)
            QTest.mouseClick(dialog.save_button,Qt.MouseButton.LeftButton)
            assert dialog.result()==QDialog.DialogCode.Accepted,'form did not save: '+dialog.error.text()
        except Exception as exc:
            failures.append(exc);dialog.done(QDialog.DialogCode.Rejected)
    def expired():
        failures.append(AssertionError('editor did not complete within verification timeout'))
        if workspace.editor is not None:workspace.editor.done(QDialog.DialogCode.Rejected)
        popup=application.activePopupWidget()
        if popup is not None:popup.close()
    timer.timeout.connect(edit);watchdog.timeout.connect(expired)
    timer.start();watchdog.start(timeout_ms)
    try:
        if callable(action):action()
        else:
            workspace.detail.ensureWidgetVisible(action);application.processEvents()
            QTest.mouseClick(action,Qt.MouseButton.LeftButton)
        while not handled and not failures:QTest.qWait(10)
    finally:timer.stop();watchdog.stop()
    if failures:raise failures[0]
    assert handled,'native action did not open editor'
    application.processEvents()


def choose_action(application,button,action,*,timeout_ms=5000):
    window=button.window();window.raise_();window.activateWindow();application.processEvents()
    assert button.isVisible() and button.isEnabled(),'menu button is not available to the user'
    assert QTest.qWaitForWindowExposed(window,timeout_ms),'menu window was not exposed within verification timeout'
    errors=[];selected=[]
    def triggered(*_):selected.append(True)
    action.triggered.connect(triggered)
    timer=QTimer();timer.setInterval(20)
    watchdog=QTimer();watchdog.setSingleShot(True)
    def select():
        menu=button.menu()
        if not menu.isVisible():return
        timer.stop()
        try:
            assert action in menu.actions() and action.isEnabled()
            menu.setActiveAction(action)
            QTest.keyClick(menu,Qt.Key.Key_Return)
        except Exception as exc:
            errors.append(exc);menu.close()
    def expired():
        if selected:return
        errors.append(AssertionError('native menu did not complete within verification timeout'))
        menu=button.menu()
        if menu.isVisible():menu.close()
    timer.timeout.connect(select);watchdog.timeout.connect(expired)
    position=QPoint(button.width()-5,button.height()//2) if button.popupMode()==QToolButton.ToolButtonPopupMode.MenuButtonPopup else button.rect().center()
    try:
        QTest.mouseMove(button,position)
        timer.start();watchdog.start(timeout_ms)
        QTest.mouseClick(button,Qt.MouseButton.LeftButton,pos=position)
        while not selected and not errors:QTest.qWait(10)
        if errors:raise errors[0]
        assert selected,'native menu action did not run'
        application.processEvents()
    finally:
        timer.stop();watchdog.stop()
        try:action.triggered.disconnect(triggered)
        except RuntimeError:pass  # Updating the detail panel can delete the old menu.


def click_review(application,workspace):
    workspace.detail.extra_section.open();application.processEvents()
    workspace.detail.ensureWidgetVisible(workspace.review_button);application.processEvents()
    assert workspace.review_button.isVisible()
    assert workspace.detail.viewport().rect().intersects(QRect(workspace.review_button.mapTo(workspace.detail.viewport(),QPoint()),workspace.review_button.size()))
    QTest.mouseClick(workspace.review_button,Qt.MouseButton.LeftButton)


def click_dispatch(application,workspace):
    workspace.detail.show_section('dispatch');QTest.qWait(50)
    workspace.detail.ensureWidgetVisible(workspace.detail.dispatch_edit);application.processEvents()
    QTest.qWait(20)
    assert workspace.detail.dispatch_edit.isVisible()
    assert workspace.detail.viewport().rect().contains(workspace.detail.dispatch_edit.mapTo(workspace.detail.viewport(),workspace.detail.dispatch_edit.rect().center())),'dispatch edit is outside scroll viewport'
    QTest.mouseClick(workspace.detail.dispatch_edit,Qt.MouseButton.LeftButton)

def choose_task_confirmation(application,workspace,action,*,accept=True,answer=None,observe=None):
    """Drive the actual completion-reopen modal; require cancel as its safe default."""
    errors=[];handled=[]
    timer=QTimer();timer.setInterval(20)
    watchdog=QTimer();watchdog.setSingleShot(True)
    def choose():
        dialog=getattr(workspace,'task_confirmation',None)
        if dialog is None or not dialog.isVisible():return
        handled.append(True);timer.stop()
        try:
            assert dialog.objectName()=='taskReopenConfirmation'
            assert dialog.defaultButton().text()=='취소'
            if observe is not None:observe(dialog)
            if answer=='escape':QTest.keyClick(dialog,Qt.Key.Key_Escape)
            elif answer=='enter':QTest.keyClick(dialog,Qt.Key.Key_Return)
            elif answer=='close':dialog.close()
            elif answer=='exit':workspace.window().request_exit()
            else:
                button=next(b for b in dialog.buttons() if b.text()==('완료 해제' if accept else '취소'))
                QTest.mouseClick(button,Qt.MouseButton.LeftButton)
        except Exception as exc:errors.append(exc);dialog.reject()
    def expired():
        errors.append(AssertionError('completion reopen confirmation did not finish'))
        dialog=getattr(workspace,'task_confirmation',None)
        if dialog is not None:dialog.reject()
        popup=application.activePopupWidget()
        if popup is not None:popup.close()
    timer.timeout.connect(choose);watchdog.timeout.connect(expired)
    timer.start();watchdog.start(5000)
    try:
        action()
        while not handled and not errors:QTest.qWait(10)
    finally:timer.stop();watchdog.stop()
    if errors:raise errors[0]
    assert handled,'completion reopen confirmation was not shown'
    application.processEvents()
