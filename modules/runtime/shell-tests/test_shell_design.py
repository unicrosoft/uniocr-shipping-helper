from PySide6.QtCore import Qt
from PySide6.QtGui import QPalette
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QLineEdit, QVBoxLayout, QWidget
from workdori_app import WorkdoriWindow, Page, PageSpec
from uni_ui.window import WindowEvents

def make_window():
    built = []; allow = [True]
    def factory(key):
        def create():
            built.append(key); page = QWidget(); layout = QVBoxLayout(page)
            entry = QLineEdit('합성 미저장 입력'); layout.addWidget(entry)
            page.entry = entry; page.setStyleSheet('QLineEdit {font-size:14px;color:#112233;}')
            return Page(page, lambda: allow[0])
        return create
    w = WorkdoriWindow([PageSpec(key, title, factory(key)) for key, title in [('shipping','출고도우미'),('ocr','UniOCR'),('journal','업무일지'),('calendar','달력')]])
    return w, built, allow

def test_real_shell_only_connects_registered_pages_and_preserves_input(qapp):
    palette = QPalette(qapp.palette()); w, built, allow = make_window()
    try:
        w.resize(1920, 1009); w.show(); w.menu.select('home'); qapp.processEvents()
        assert w.menu.navigation_mode == 'sidebar' and built == []
        assert w.menu.sidebar_area.horizontalScrollBar().maximum() == 0
        assert [s.key for s in w.menu.specs] == ['home','shipping','ocr','journal','calendar']
        w.home.open_buttons['shipping'].click(); qapp.processEvents()
        entry = w.menu.page('shipping').widget.entry
        before = (entry.text(), entry.styleSheet(), entry.font().toString(), entry.palette())
        allow[0] = False; w.menu.navigation.setCurrentIndex(2)
        assert w.menu.current_key == 'shipping' and w.menu.navigation.currentIndex() == 1
        allow[0] = True
        for key in ('ocr','journal','calendar','home','shipping'): assert w.menu.select(key)
        assert built == ['shipping','ocr','journal','calendar']
        assert (entry.text(), entry.styleSheet(), entry.font().toString(), entry.palette()) == before
        assert qapp.palette() == palette and w.menu.page('shipping').widget.entry is entry
        assert '600' in w.menu.navigation.styleSheet() or w.menu.navigation.property('uniDesignRoot')
        QTest.keyClick(w, Qt.Key.Key_1, Qt.KeyboardModifier.ControlModifier)
        assert w.menu.current_key == 'home'
    finally: w.close(); w.deleteLater()

def test_theme_gate_keeps_existing_module_theme_separate_from_new_chrome(qapp):
    w, _, _ = make_window(); changed = []; w.theme_changed.connect(changed.append)
    try:
        w.show(); w.menu.select('home'); qapp.processEvents()
        home_style = w.home.styleSheet(); nav_style = w.menu.sidebar.styleSheet()
        assert w.workspace_theme.name == 'dark'
        w.theme_gate = lambda: False; w.theme_choice.setCurrentIndex(1)
        assert w.workspace_theme.name == 'dark' and w.theme_choice.currentIndex() == 0 and not changed
        w.theme_gate = lambda: True; w.theme_choice.setCurrentIndex(1)
        assert w.workspace_theme.name == 'light' and len(changed) == 1
        assert w.home.styleSheet() == home_style and w.menu.sidebar.styleSheet() == nav_style
        assert w.theme_choice.toolTip().find('기존 업무 화면') >= 0
    finally: w.close(); w.deleteLater()

def test_shell_minimum_window_and_close_veto(qapp):
    w, _, _ = make_window(); allow = [False]; calls = []
    def close(event):
        calls.append(1)
        event.accept() if allow[0] else event.ignore()
    w.events = WindowEvents(close=close)
    try:
        w.resize(640, 480); w.show(); w.menu.select('home'); qapp.processEvents()
        assert w.width() == 640 and w.height() == 480
        assert w.menu.sidebar.width() <= 264
        assert w.menu.sidebar_area.horizontalScrollBar().maximum() == 0
        assert w.menu.stack.width() > 0
        assert w.footer.geometry().bottom() < w.centralWidget().height()
        assert not w.close() and w.isVisible()
        allow[0] = True; assert w.close() and not w.isVisible() and len(calls) == 2
    finally: allow[0] = True; w.close(); w.deleteLater()
