"""Character-range copying must preserve the OCR and the Windows opt-outs."""
import pytest
from PySide6.QtCore import Qt,QPoint,QTimer
from PySide6.QtGui import QImage,QTextCursor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication,QMenu
from app import MainWindow
from core import Word
from test_app import qapp,pump
from test_clipboard_image import close
from test_capture_clipboard import assert_protected


@pytest.fixture
def window(qapp):
    window=MainWindow();window.show();window.raise_();window.activateWindow()
    image=QImage(800,400,QImage.Format.Format_RGB888);image.fill(Qt.GlobalColor.white)
    window.view.set_page(image,[Word('합성번호 12O34 확인',((30,30),(650,30),(650,100),(30,100)),0,0,.99)])
    window.view.select([0]);qapp.processEvents()
    window.copy_text('기존 합성 클립보드')
    pump(qapp,lambda:qapp.clipboard().text()=='기존 합성 클립보드')
    yield window
    # Release this test's protected QMimeData before the offscreen QApplication
    # is destroyed. Assertions above still verify the real protected writer.
    qapp.clipboard().clear();qapp.processEvents()
    close(window,qapp)


def drag(editor,start,end):
    def point(offset):
        cursor=QTextCursor(editor.document());cursor.setPosition(offset)
        return editor.cursorRect(cursor).center()
    QTest.mousePress(editor.viewport(),Qt.MouseButton.LeftButton,pos=point(start))
    QTest.mouseMove(editor.viewport(),point(end),delay=30)
    QTest.mouseRelease(editor.viewport(),Qt.MouseButton.LeftButton,pos=point(end))


@pytest.mark.parametrize('reverse',[False,True])
def test_mouse_drag_copies_only_part_of_one_ocr_word(window,qapp,reverse):
    before=tuple(window.view.words);text=window.preview.toPlainText()
    a,b=text.index('12O34'),text.index('12O34')+5
    drag(window.preview,b if reverse else a,a if reverse else b)
    assert window.preview.textCursor().selectedText()=='12O34'
    QTest.keyClick(window.preview,Qt.Key.Key_C,Qt.KeyboardModifier.ControlModifier)
    pump(qapp,lambda:qapp.clipboard().text()=='12O34')
    assert_protected(qapp.clipboard().mimeData())
    assert tuple(window.view.words)==before and window.view.selected=={0}


def test_copy_button_uses_preview_fragment_after_focus_moves_to_button(window,qapp):
    drag(window.preview,5,10)
    QTest.mouseClick(window.copy_button,Qt.MouseButton.LeftButton)
    pump(qapp,lambda:qapp.clipboard().text()=='12O34')
    assert_protected(qapp.clipboard().mimeData())


def test_right_click_copy_uses_fragment_and_protected_writer(window,qapp):
    drag(window.preview,5,10);errors=[];seen=[]
    def choose():
        menu=QApplication.activePopupWidget()
        if not isinstance(menu,QMenu):errors.append('no context menu');return
        seen.append(True)
        action=next(a for a in menu.actions() if a.text()=='복사')
        menu.setActiveAction(action);QTest.keyClick(menu,Qt.Key.Key_Return)
    timer=QTimer();timer.setSingleShot(True);timer.timeout.connect(choose);timer.start(80)
    try:
        # Windows QTest right click does not synthesize WM_CONTEXTMENU.
        from PySide6.QtGui import QContextMenuEvent
        event=QContextMenuEvent(QContextMenuEvent.Reason.Mouse,QPoint(20,10),window.preview.mapToGlobal(QPoint(20,10)))
        QApplication.sendEvent(window.preview.viewport(),event)
    finally:timer.stop()
    assert seen and not errors
    pump(qapp,lambda:qapp.clipboard().text()=='12O34')
    assert_protected(qapp.clipboard().mimeData())


def test_multiline_keyboard_selection_preserves_plain_text_and_original(window,qapp):
    original='첫째 줄 12O34\n둘째 줄 S12B'
    window.view.set_page(QImage(800,400,QImage.Format.Format_RGB888),[
        Word(original,((10,10),(700,10),(700,150),(10,150)),0,0,.99)])
    window.view.select([0]);window.preview.setFocus()
    QTest.keyClick(window.preview,Qt.Key.Key_A,Qt.KeyboardModifier.ControlModifier)
    QTest.keyClick(window.preview,Qt.Key.Key_C,Qt.KeyboardModifier.ControlModifier)
    pump(qapp,lambda:qapp.clipboard().text()==original)
    assert_protected(qapp.clipboard().mimeData())
    QTest.keyClicks(window.preview,'overwrite');QTest.keyClick(window.preview,Qt.Key.Key_Delete)
    assert window.preview.isReadOnly() and window.preview.toPlainText()==original
    assert window.view.words[0].text==original


def test_original_image_double_click_and_ctrl_c_ignore_preview_fragment(window,qapp):
    original=window.view.selected_text();drag(window.preview,5,10)
    window.view.setFocus()
    QTest.keyClick(window.view,Qt.Key.Key_C,Qt.KeyboardModifier.ControlModifier)
    pump(qapp,lambda:qapp.clipboard().text()==original)
    position=window.view.mapFromScene(window.view.polygons[0].boundingRect().center())
    QTest.mouseDClick(window.view.viewport(),Qt.MouseButton.LeftButton,pos=position)
    pump(qapp,lambda:qapp.clipboard().text()==original)
    assert_protected(qapp.clipboard().mimeData())


def test_changed_selection_clears_old_fragment_and_empty_copy_keeps_clipboard(window,qapp):
    drag(window.preview,5,10)
    assert window.preview.textCursor().hasSelection()
    window.view.select([0])
    assert not window.preview.textCursor().hasSelection()
    QTest.mouseClick(window.copy_button,Qt.MouseButton.LeftButton)
    pump(qapp,lambda:qapp.clipboard().text()==window.view.selected_text())
    old=qapp.clipboard().text();window.view.select([])
    assert not window.copy_button.isEnabled() and not window.preview.toPlainText()
    QTest.keyClick(window.preview,Qt.Key.Key_C,Qt.KeyboardModifier.ControlModifier)
    assert qapp.clipboard().text()==old
