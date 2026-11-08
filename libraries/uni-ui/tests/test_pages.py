import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QWidget, QVBoxLayout, QLineEdit, QMainWindow
from PySide6.QtTest import QTest
from uni_ui.pages import Page, PageSpec, PageMenu


def factory(created, key, *, may_leave=lambda: True):
    def create():
        widget = QWidget()
        row = QVBoxLayout(widget)
        widget.entry = QLineEdit()
        row.addWidget(widget.entry)
        created.append(key)
        return Page(widget, may_leave)
    return create


def test_lazy_pages_and_unsaved_input_survive_return_and_keyboard(qapp):
    created = []
    menu = PageMenu([PageSpec('ocr', 'UniOCR', factory(created, 'ocr')),
                     PageSpec('shipping', '출고도우미', factory(created, 'shipping'))])
    try:
        assert not created and menu.page('ocr') is None
        menu.resize(800, 500)
        menu.show()
        assert menu.select('ocr')
        entry = menu.page('ocr').widget.entry
        entry.setText('원문 중 필요한 부분')
        entry.setSelection(5, 2)
        assert menu.select('shipping')
        menu.page('shipping').widget.entry.setText('미저장 입력')
        assert menu.select('ocr') and entry.text() == '원문 중 필요한 부분'
        assert entry.selectedText() == '필요'
        menu.navigation.setCurrentRow(1)
        assert menu.current_key == 'shipping'
        QTest.keyClick(menu.navigation, Qt.Key.Key_Up)
        assert menu.current_key == 'ocr'
        assert menu.page('shipping').widget.entry.text() == '미저장 입력'
        assert created == ['ocr', 'shipping']
    finally:
        menu.close()
        menu.deleteLater()


def test_leave_veto_keeps_page_inputs_and_does_not_construct_destination(qapp):
    created = []
    allowed = [False]
    menu = PageMenu([PageSpec('first', '편집', factory(created, 'first', may_leave=lambda: allowed[0])),
                     PageSpec('second', '다른 업무', factory(created, 'second'))])
    try:
        menu.select('first')
        menu.page('first').widget.entry.setText('지켜야 할 입력')
        menu.navigation.setCurrentRow(1)
        assert menu.current_key == 'first' and menu.navigation.currentRow() == 0
        assert created == ['first'] and menu.page('first').widget.entry.text() == '지켜야 할 입력'
        allowed[0] = True
        assert menu.select('second')
    finally:
        menu.deleteLater()


def test_failed_factory_is_retryable_without_discarding_current_page_or_error_text_leak(qapp):
    created, attempts, errors = [], [], []
    def unstable():
        attempts.append(1)
        if len(attempts) == 1:
            raise RuntimeError('PRIVATE DOCUMENT TEXT')
        return factory(created, 'retry')()
    menu = PageMenu([PageSpec('safe', '기존 업무', factory(created, 'safe')),
                     PageSpec('retry', '재시도 업무', unstable)])
    try:
        menu.page_failed.connect(lambda key, kind: errors.append((key, kind)))
        menu.select('safe')
        menu.page('safe').widget.entry.setText('저장 전')
        assert not menu.select('retry')
        assert menu.current_key == 'safe' and menu.navigation.currentRow() == 0
        assert menu.page('retry') is None and 'PRIVATE' not in menu.error.text()
        assert errors == [('retry', 'RuntimeError')]
        menu.retry.click()
        assert menu.current_key == 'retry' and menu.error.isHidden()
        assert menu.select('safe') and menu.page('safe').widget.entry.text() == '저장 전'
    finally:
        menu.deleteLater()


@pytest.mark.parametrize('bad', [None, object(), 'widget'])
def test_invalid_page_contract_does_not_replace_current(qapp, bad):
    menu = PageMenu([PageSpec('bad', '잘못된 연결', lambda: bad)])
    try:
        assert not menu.select('bad') and menu.current_key is None
        assert menu.stack.currentWidget() is menu.empty
    finally:
        menu.deleteLater()


def test_refuses_embedding_main_window_with_its_own_capture_and_shutdown_lifecycle(qapp):
    window = QMainWindow()
    menu = PageMenu([PageSpec('window', '창', lambda: Page(window))])
    try:
        assert not menu.select('window') and window.parent() is None
    finally:
        window.deleteLater()
        menu.deleteLater()


def test_rejects_duplicate_keys_and_widget_sharing(qapp):
    widget = QWidget()
    spec = PageSpec('same', '업무', lambda: Page(widget))
    with pytest.raises(ValueError):
        PageMenu([spec, spec])
    menu = PageMenu([spec, PageSpec('other', '다른 업무', lambda: Page(widget))])
    try:
        assert menu.select('same') and not menu.select('other')
        assert menu.current_key == 'same' and menu.page('same').widget is widget
    finally:
        menu.deleteLater()


@pytest.mark.parametrize('key', ['', '../outside', 'UPPER', '공백 있음'])
def test_invalid_keys_rejected(key):
    with pytest.raises(ValueError):
        PageSpec(key, '업무', lambda: None)


def test_empty_menu_and_unknown_destination_preserve_state(qapp):
    menu = PageMenu([])
    try:
        assert menu.current_key is None and '없습니다' in menu.empty.text()
        with pytest.raises(KeyError):
            menu.select('absent')
        assert menu.stack.currentWidget() is menu.empty
    finally:
        menu.deleteLater()


def test_guard_exception_does_not_discard_or_construct(qapp):
    created = []
    def blocked():
        raise ValueError('private input')
    menu = PageMenu([PageSpec('first', '편집', factory(created, 'first', may_leave=blocked)),
                     PageSpec('second', '다음', factory(created, 'second'))])
    try:
        menu.select('first')
        assert not menu.select('second') and created == ['first']
        assert menu.current_key == 'first' and 'private' not in menu.error.text()
    finally:
        menu.deleteLater()
