import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QPalette
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QLineEdit, QVBoxLayout, QWidget
from uni_ui.pages import Page, PageSpec, PageMenu
from uni_ui.workspace import DARK, LIGHT, WorkspaceHome
from uni_ui.theme import DEFAULT_THEME


def test_tabs_preserve_singleton_and_real_mouse_switch(qapp):
    built = []
    def create(key):
        def factory():
            w = QLineEdit(); built.append(key); return Page(w)
        return factory
    menu = PageMenu([PageSpec('first', '첫 작업', create('first')), PageSpec('second', '다음 작업', create('second'))], navigation_mode='tabs')
    try:
        menu.resize(700, 400); menu.show(); menu.select('first')
        first = menu.page('first').widget; first.setText('미저장 원문'); first.setSelection(0, 3)
        QTest.mouseClick(menu.navigation, Qt.MouseButton.LeftButton, pos=menu.navigation.tabRect(1).center())
        assert menu.current_key == 'second'
        for _ in range(3): menu.select('first'); menu.select('second')
        menu.select('first')
        assert menu.page('first').widget is first and first.text() == '미저장 원문' and first.selectedText() == '미저장'
        assert built == ['first', 'second'] and not menu.navigation.tabsClosable()
    finally: menu.deleteLater()


def test_tab_veto_and_factory_failure_restore_selection_without_new_work(qapp):
    allow = [False]; attempts = []
    def failure(): attempts.append(1); raise RuntimeError('PRIVATE DOCUMENT')
    menu = PageMenu([PageSpec('safe', '현재', lambda: Page(QLineEdit(), lambda: allow[0])), PageSpec('bad', '다음', failure)], navigation_mode='tabs')
    try:
        menu.select('safe'); menu.page('safe').widget.setText('보호할 입력')
        menu.navigation.setCurrentIndex(1)
        assert menu.current_key == 'safe' and menu.navigation.currentIndex() == 0 and not attempts
        allow[0] = True; menu.navigation.setCurrentIndex(1)
        assert menu.navigation.currentIndex() == 0 and menu.current_key == 'safe' and len(attempts) == 1
        assert 'PRIVATE' not in menu.error.text() and menu.page('safe').widget.text() == '보호할 입력'
    finally: menu.deleteLater()


def test_workspace_theme_palette_is_opt_in_and_default_unchanged(qapp):
    app_before = QPalette(qapp.palette())
    w = QWidget()
    try:
        for theme in (DARK, LIGHT):
            w.setPalette(theme.palette()); w.setStyleSheet(theme.style())
            assert qapp.palette() == app_before
            assert w.palette().color(QPalette.ColorRole.Text).name() == theme.text.lower()
        assert DEFAULT_THEME.surface == 'white'
    finally: w.deleteLater()


def test_home_requests_existing_key_without_opening_modules(qapp):
    home = WorkspaceHome([PageSpec('ocr', 'UniOCR', lambda: None)])
    requested = []; home.requested.connect(requested.append)
    from PySide6.QtWidgets import QPushButton
    home.findChild(QPushButton).click()
    assert requested == ['ocr']
    home.deleteLater()


def test_invalid_navigation_mode_is_rejected(qapp):
    with pytest.raises(ValueError): PageMenu([], navigation_mode='unknown')
