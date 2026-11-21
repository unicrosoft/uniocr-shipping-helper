"""The shell owns navigation only; feature widgets are intentionally unstyled."""
from PySide6.QtCore import Qt
from PySide6.QtGui import QPalette
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QLineEdit, QPushButton, QStyle, QStyleOptionButton
from uni_ui.pages import Page, PageSpec, PageMenu


def test_sidebar_switch_veto_retry_and_single_instance(qapp):
    allow = [False]; fail = [True]; built = []
    def first():
        built.append('first'); return Page(QLineEdit('미저장 입력'), lambda: allow[0])
    def second():
        if fail[0]: raise RuntimeError('PRIVATE DOCUMENT')
        built.append('second'); return Page(QLineEdit())
    menu = PageMenu([PageSpec('first', '첫 업무', first), PageSpec('second', '다음 업무', second)], navigation_mode='sidebar')
    try:
        menu.resize(1100, 680); menu.show(); qapp.processEvents()
        assert menu.select('first')
        source = menu.page('first').widget; source.setSelection(0, 3)
        before_font = source.font().toString(); before_style = source.styleSheet()
        QTest.mouseClick(menu.navigation.button(1), Qt.MouseButton.LeftButton)
        assert menu.current_key == 'first' and menu.navigation.currentIndex() == 0
        assert source.text() == '미저장 입력' and built == ['first']
        allow[0] = True
        menu.navigation.setCurrentIndex(1)
        assert menu.current_key == 'first' and menu.retry.isVisible()
        assert 'PRIVATE' not in menu.error.text()
        fail[0] = False; menu.retry.click()
        assert menu.current_key == 'second' and not menu.retry.isVisible()
        for _ in range(3): menu.select('first'); menu.select('second')
        menu.select('first')
        assert built == ['first', 'second'] and menu.page('first').widget is source
        assert source.selectedText() == '미저장'
        assert source.font().toString() == before_font and source.styleSheet() == before_style
        assert menu.navigation.button(0).isChecked() and not menu.navigation.button(1).isChecked()
    finally: menu.close(); menu.deleteLater()


def test_sidebar_keyboard_and_stable_selection_geometry(qapp):
    menu = PageMenu([PageSpec(str(k), str(k), lambda: Page(QLineEdit())) for k in ('first', 'second', 'third')], navigation_mode='sidebar')
    try:
        menu.resize(1000, 600); menu.show(); menu.select('first'); qapp.processEvents()
        assert menu.navigation.isVisible()
        rectangles = [menu.navigation.button(i).geometry() for i in range(3)]
        def content_rect(control):
            option = QStyleOptionButton(); control.initStyleOption(option)
            return control.style().subElementRect(QStyle.SubElement.SE_PushButtonContents, option, control)
        content_before = content_rect(menu.navigation.button(1))
        menu.navigation.button(0).setFocus()
        QTest.keyClick(menu.navigation.button(0), Qt.Key.Key_Down)
        assert menu.current_key == 'second'
        assert content_rect(menu.navigation.button(1)) == content_before
        QTest.keyClick(menu.navigation.button(1), Qt.Key.Key_End)
        assert menu.current_key == 'third'
        assert rectangles == [menu.navigation.button(i).geometry() for i in range(3)]
        assert all(r.height() >= 48 for r in rectangles)
        assert menu.sidebar_area.horizontalScrollBar().maximum() == 0
    finally: menu.close(); menu.deleteLater()


def test_design_home_only_requests_registered_keys_and_keeps_app_defaults(qapp):
    from uni_ui.design.workspace import DesignHome
    before = QPalette(qapp.palette()); app_font = qapp.font().toString(); built = []
    home = DesignHome([PageSpec('shipping', '출고도우미', lambda: built.append(1)), PageSpec('ocr', 'UniOCR', lambda: built.append(2))])
    requested = []; home.requested.connect(requested.append)
    try:
        home.resize(1400, 800); home.show(); qapp.processEvents()
        assert home.columns == 2
        buttons = home.findChildren(QPushButton)
        assert len(buttons) == 2
        buttons[0].click(); buttons[1].click()
        assert requested == ['shipping', 'ocr'] and built == []
        home.resize(370, 800); qapp.processEvents()
        assert home.columns == 1
        assert all(button.height() >= 48 for button in buttons)
        assert qapp.palette() == before and qapp.font().toString() == app_font
    finally: home.close(); home.deleteLater()

def test_compact_menu_click_veto_drafts_and_wide_return(qapp):
    allow=[False];built=[]
    def make(key):
        built.append(key);return Page(QLineEdit('합성 입력 '+key),lambda:allow[0])
    menu=PageMenu([PageSpec('first','첫 업무',lambda:make('first')),PageSpec('second','다음 업무',lambda:make('second'))],navigation_mode='sidebar')
    try:
        menu.resize(640,480);menu.show();menu.select('first');qapp.processEvents()
        assert menu.compact_button.isVisible() and not menu.sidebar_area.isVisible()
        source=menu.page('first').widget;source.setText('미저장 입력 보존')
        def click(key):
            QTest.mouseClick(menu.compact_button,Qt.MouseButton.LeftButton);qapp.processEvents()
            assert menu.compact_menu.isVisible()
            QTest.mouseClick(menu.compact_menu,Qt.MouseButton.LeftButton,pos=menu.compact_menu.actionGeometry(menu.compact_actions[key]).center());qapp.processEvents()
        click('second');assert menu.current_key=='first' and built==['first']
        assert menu.compact_actions['first'].isChecked() and not menu.compact_actions['second'].isChecked()
        allow[0]=True;click('second');click('first')
        assert menu.page('first').widget is source and source.text()=='미저장 입력 보존' and built==['first','second']
        menu.resize(1920,1009);qapp.processEvents()
        assert menu.sidebar_area.isVisible() and not menu.compact_button.isVisible()
        assert menu.current_key=='first' and menu.navigation.button(0).isChecked()
    finally:menu.close();menu.deleteLater()

def test_compact_menu_escape_does_not_change_page(qapp):
    menu=PageMenu([PageSpec('first','첫 업무',lambda:Page(QLineEdit()))],navigation_mode='sidebar')
    try:
        menu.resize(640,480);menu.show();menu.select('first');qapp.processEvents()
        QTest.mouseClick(menu.compact_button,Qt.MouseButton.LeftButton);qapp.processEvents()
        QTest.keyClick(menu.compact_menu,Qt.Key.Key_Escape);qapp.processEvents()
        assert menu.current_key=='first' and not menu.compact_menu.isVisible()
        assert menu.stack.width()==menu.width()-menu.compact_bar.width()
    finally:menu.close();menu.deleteLater()
