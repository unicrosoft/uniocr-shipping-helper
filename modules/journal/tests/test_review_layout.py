"""Approved notebook layout in real widgets, isolated SQLite files only."""
import pytest
from PySide6.QtCore import Qt, QPoint
from PySide6.QtTest import QTest
from PySide6.QtGui import QPalette
from PySide6.QtWidgets import QApplication
import _uni_ui_library
from uni_ui.pages import Page, PageSpec
from uni_ui.workspace import THEMES
from workdori_app import WorkdoriWindow
from work_journal.page import JournalPage
from work_journal.store import JournalStore


@pytest.fixture
def notebook(tmp_path):
    app=QApplication.instance() or QApplication([])
    store=JournalStore(tmp_path/'synthetic.sqlite3');page=JournalPage(store)
    host=WorkdoriWindow((PageSpec('journal','업무일지',lambda:Page(page)),))
    host.theme_changed.connect(page.apply_workspace_theme);page.apply_workspace_theme(THEMES['dark'])
    host.menu.select('journal');host.resize(1000,700);host.show();app.processEvents()
    yield app,host,page
    host.hide();host.deleteLater();app.processEvents();store.close()


def inside(host,widget):
    point=widget.mapTo(host,QPoint())
    return widget.isVisible() and point.x()>=0 and point.y()>=0 and point.x()+widget.width()<=host.width() and point.y()+widget.height()<=host.height()


def test_toolbar_groups_existing_date_and_new_without_losing_tab_drafts(notebook):
    app,host,page=notebook;n=page.entries
    assert page.tabs.cornerWidget(Qt.Corner.TopRightCorner) is n.date_controls
    assert not n.day.isVisible()
    page.todo.new_text.setText('할 일 입력 유지');page.tabs.setCurrentIndex(1);app.processEvents()
    assert inside(host,n.day) and inside(host,n.new_button)
    n.body.setPlainText('본문 입력 유지');page.tabs.setCurrentIndex(0);page.tabs.setCurrentIndex(1)
    assert page.todo.new_text.text()=='할 일 입력 유지' and n.body.toPlainText()=='본문 입력 유지'


@pytest.mark.parametrize('theme',['dark','light'])
@pytest.mark.parametrize('scene',['empty','many','dirty','failure'])
def test_minimum_host_keeps_left_list_body_and_bottom_actions(notebook,theme,scene):
    app,host,page=notebook;n=page.entries
    if scene!='empty':
        for i in range(32 if scene=='many' else 1):
            page.store.add_entry(n.current_day,f'긴 합성 기록 {i:02d}\n다음 줄 원문 보존\n'+'본문입니다. '*40)
        n.rows={r['id']:r for r in page.store.entries(n.current_day)};n.fill();n.list.setCurrentRow(0)
    page.tabs.setCurrentIndex(1)
    if scene in ('dirty','failure'):n.body.appendPlainText('미저장 입력')
    if scene=='failure':
        page.store.connection.execute('PRAGMA query_only=ON');n.save()
    host.theme_choice.setCurrentIndex(0 if theme=='dark' else 1);host.resize(640,480);app.processEvents()
    assert host.width()==640 and host.height()==480
    assert n.split.orientation()==Qt.Orientation.Horizontal
    assert n.list_panel.mapTo(host,QPoint()).x()<n.editor.mapTo(host,QPoint()).x()
    assert all(inside(host,w) for w in (n.day,n.new_button,n.save_button,n.delete_button,n.body))
    assert n.body.height()>=120
    assert n.save_button.parentWidget() is n.editor and n.status.parentWidget() is n.editor
    assert n.empty.isVisible()==(scene=='empty')
    assert n.save_button.isEnabled()==(scene in ('dirty','failure'))
    if scene=='many':assert n.list.count()==32 and n.list.verticalScrollBar().maximum()>0
    if scene=='failure':assert n.status.property('failed') and n.changed.text()=='저장 실패 · 입력 유지'
    assert n.changed.height()>=n.changed.fontMetrics().height() and not n.changed.wordWrap()


def test_failed_save_display_keeps_stored_text_and_input_until_explicit_retry(notebook):
    app,host,page=notebook;n=page.entries;page.tabs.setCurrentIndex(1)
    n.body.setPlainText('기존 원문\n둘째 줄');n.save();key=n.selected
    page.store.connection.execute('PRAGMA query_only=ON')
    n.body.setPlainText('아직 저장 못한 입력');n.save()
    for theme in (1,0):host.theme_choice.setCurrentIndex(theme);app.processEvents()
    assert n.status.property('failed') and n.changed.text()=='저장 실패 · 입력 유지'
    assert page.store.entries(n.current_day)[0]['text']=='기존 원문\n둘째 줄'
    assert n.body.toPlainText()=='아직 저장 못한 입력' and n.selected==key
    page.store.connection.execute('PRAGMA query_only=OFF');n.save_button.click()
    assert not n.status.property('failed') and not n.dirty() and n.selected==key
    assert page.store.entries(n.current_day)[0]['text']=='아직 저장 못한 입력'


def test_keyboard_order_follows_date_new_list_body_then_bottom_actions(notebook):
    app,host,page=notebook;n=page.entries;page.tabs.setCurrentIndex(1);app.processEvents()
    n.body.setPlainText('저장된 합성 기록');n.save()
    host.raise_();host.activateWindow();QTest.qWait(60)
    # QDateEdit retains its existing year/month/day Tab traversal.
    n.day.setFocus();n.day.setCurrentSection(n.day.Section.DaySection);QTest.keyClick(n.day,Qt.Key.Key_Tab)
    assert n.new_button.hasFocus(),repr(app.focusWidget())
    QTest.keyClick(n.new_button,Qt.Key.Key_Tab);assert n.list.hasFocus()
    QTest.keyClick(n.list,Qt.Key.Key_Tab);assert n.body.hasFocus()


@pytest.mark.parametrize('theme',['dark','light'])
def test_state_label_has_readable_rendered_contrast(notebook,theme):
    from test_messages import contrast
    app,host,page=notebook;n=page.entries;page.tabs.setCurrentIndex(1)
    host.theme_choice.setCurrentIndex(0 if theme=='dark' else 1)
    n.body.setPlainText('미저장 합성 입력');app.processEvents()
    background=n.changed.grab().toImage().pixelColor(6,6)
    foreground=n.changed.palette().color(QPalette.ColorRole.WindowText)
    assert contrast(foreground,background)>=4.5,(foreground.name(),background.name())
