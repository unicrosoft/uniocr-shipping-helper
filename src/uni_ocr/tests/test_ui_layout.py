import pytest
from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest
from app import MainWindow
from core import Word
from test_app import qapp, pump


def displayed(window, qapp):
    image = QImage(1400, 650, QImage.Format.Format_RGB32)
    image.fill(0xffffffff)
    window.path = 'synthetic.pdf'
    window.page_count = 2
    window.page_spin.setRange(1, 2)
    window.documents.add_paths(['synthetic.pdf', 'other.png'])
    window.view.set_page(image, [Word('12s4', ((100,100),(300,100),(300,160),(100,160)), 0, 0)])
    window.update_controls()
    window.show()
    settle(window, qapp)


def settle(window, qapp):
    for _ in range(12):
        qapp.processEvents()
    assert not window.tool_panel.queued


def close(window, qapp):
    if window.numeric_dialog is not None:
        window.numeric_dialog.reject()
    window.request_exit()
    pump(qapp, lambda: not window.thread.isRunning())


@pytest.mark.parametrize('width,height', [(1120,820), (720,500), (600,420)])
def test_narrow_layout_long_filename_and_error_remain_usable(qapp, width, height):
    window = MainWindow()
    try:
        displayed(window, qapp)
        filename = '긴 파일명과 공백 '*80 + '.pdf'
        window.file_label.setText(filename)
        window.resize(width, height)
        window.status.setText('파일을 열지 못했습니다. 기존 작업은 유지됩니다. 위치와 접근 권한을 확인한 뒤 다시 시도해 주세요.')
        settle(window, qapp)
        assert window.width() == width and window.height() == height
        assert window.file_label.text() == window.file_label.toolTip() == filename
        assert window.view.viewport().width() >= 250
        assert window.view.viewport().height() >= 70
        for widget in [window.file_label, window.hint, window.preview, window.status, window.copy_button]:
            assert window.rect().contains(QRect(widget.mapTo(window, QPoint()), widget.size()))
        for item in window.tool_panel.flow.items:
            assert item.geometry().left() >= 0
            assert item.geometry().right() < window.tool_panel.content.width()
        if width <= 720:
            assert window.tool_panel.verticalScrollBar().maximum() > 0
            assert '스크롤' in window.hint.text()
    finally:
        close(window, qapp)


def test_tab_focus_reveals_scrolled_tools_and_mode_hint_survives_copy_notice(qapp):
    window = MainWindow()
    try:
        displayed(window, qapp)
        window.resize(600,420)
        settle(window, qapp)
        window.open_button.setFocus()
        seen = set()
        required = {window.open_button, window.capture_button, window.region_button,
                    window.numeric_button, window.rotate_button, window.review_toggle}
        for _ in range(80):
            focused = qapp.focusWidget()
            if focused in required:
                seen.add(focused)
                rect = QRect(focused.mapTo(window.tool_panel.viewport(), QPoint()), focused.size())
                assert window.tool_panel.viewport().rect().contains(rect)
            if seen == required:
                break
            QTest.keyClick(window, Qt.Key.Key_Tab)
            settle(window, qapp)
        assert seen == required
        window.tool_panel.ensureWidgetVisible(window.numeric_button)
        settle(window, qapp)
        QTest.mouseClick(window.numeric_button, Qt.MouseButton.LeftButton)
        assert '숫자 비교 모드' in window.hint.text()
        window.copy_text('notice')
        assert '숫자 비교 모드' in window.hint.text()
        QTest.keyClick(window, Qt.Key.Key_Escape)
        assert not window.numeric_compare_mode and '원본 선택 모드' in window.hint.text()
        window.tool_panel.ensureWidgetVisible(window.region_button)
        QTest.mouseClick(window.region_button, Qt.MouseButton.LeftButton)
        assert '영역 재인식 모드' in window.hint.text()
        window.leave_region_mode()
        assert '원본 선택 모드' in window.hint.text()
    finally:
        close(window, qapp)


def test_resize_and_numeric_candidate_copy_keep_raw_shortcuts_and_view_state(qapp):
    window = MainWindow()
    try:
        displayed(window, qapp)
        window.view.select([0])
        window.view.zoom(2)
        words, transform = tuple(window.view.words), window.view.transform()
        for width,height in [(600,420),(1120,820),(720,500)]:
            window.resize(width,height)
            settle(window, qapp)
            assert tuple(window.view.words) == words and window.view.transform() == transform
            assert window.view.selected == {0} and window.preview.toPlainText() == '12s4'
            QTest.keyClick(window, Qt.Key.Key_C, Qt.KeyboardModifier.ControlModifier)
            pump(qapp, lambda: qapp.clipboard().text() == '12s4')
        window.set_numeric_compare_mode(True)
        window.compare_numeric_region((90,90,310,170))
        QTest.mouseClick(window.numeric_copy_corrected, Qt.MouseButton.LeftButton)
        pump(qapp, lambda: qapp.clipboard().text() == '1254')
        QTest.keyClick(window.numeric_dialog, Qt.Key.Key_C, Qt.KeyboardModifier.ControlModifier)
        pump(qapp, lambda: qapp.clipboard().text() == '12s4')
        assert tuple(window.view.words) == words
        expected = {'Ctrl+O','Ctrl+C','Ctrl+V','Ctrl+0','Ctrl++','Ctrl+-','Esc'}
        assert {shortcut.key().toString() for shortcut in window.shortcuts} == expected
    finally:
        close(window, qapp)
