from PySide6.QtGui import QImage
from PySide6.QtWidgets import QMainWindow
from core import Word
from ocr_page import OCRPage


class Commands:
    current_page = 2

    def __init__(self):
        self.calls = []

    def __getattr__(self, name):
        # Test port, not an application instance. Every action is observable.
        return lambda *args, **kwargs: self.calls.append((name, args))


def test_actual_page_constructs_without_app_window_and_routes_actions(qapp):
    commands = Commands()
    page = OCRPage(commands)
    try:
        assert not isinstance(page, QMainWindow)
        page.previous.click()
        page.next.click()
        page.retry.click()
        page.enhance_button.click()
        page.capture_button.click()
        page.settings_button.click()
        assert ('go', (1,)) in commands.calls and ('go', (3,)) in commands.calls
        assert ('start', (None, 2)) in commands.calls
        assert any(name == 'begin_capture' for name, _ in commands.calls)
        assert any(name == 'open_settings' for name, _ in commands.calls)
        assert page.preview.isReadOnly() and page.document_splitter.count() == 2
    finally:
        page.deleteLater()


def test_actual_view_keeps_original_words_coordinates_and_selection(qapp):
    commands = Commands()
    page = OCRPage(commands)
    try:
        image = QImage(300, 180, QImage.Format.Format_RGB888)
        image.fill(0xffffff)
        words = [Word('1O', ((10, 10), (70, 10), (70, 40), (10, 40)), 0, 0, .9)]
        page.view.set_page(image, words)
        page.view.select([0])
        page.view.copy_requested.emit(page.view.selected_text())
        assert ('copy_text', ('1O',)) in commands.calls
        assert page.view.words == words and page.view.selected_text() == '1O'
        assert page.view.polygons[0].boundingRect().left() == 10
        page.hide()
        page.show()
        assert page.view.selected == {0} and page.view.words == words
    finally:
        page.deleteLater()
