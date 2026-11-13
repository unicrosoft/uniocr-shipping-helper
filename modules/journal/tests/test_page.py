import pytest
from PySide6.QtCore import Qt,QDate
from PySide6.QtWidgets import QApplication
import _uni_ui_library
from uni_ui.workspace import THEMES
from work_journal.store import JournalStore
from work_journal.page import JournalPage


@pytest.fixture(scope='session')
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def page(tmp_path,qapp):
    store=JournalStore(tmp_path/'journal.sqlite3'); widget=JournalPage(store)
    widget.resize(900,650);widget.apply_workspace_theme(THEMES['dark']);widget.show();qapp.processEvents()
    yield widget
    widget.hide();widget.deleteLater();qapp.processEvents();store.close()


def test_todo_add_checkbox_edit_delete_only_selected(page,monkeypatch):
    t=page.todo
    assert not t.add_button.isEnabled()
    t.new_text.setText('합성 업무 A');t.add_button.click()
    t.new_text.setText('합성 업무 B');t.add_button.click()
    t.list.setCurrentRow(0);t.list.item(0).setCheckState(Qt.CheckState.Checked)
    assert page.store.todos()[0]['done']==1 and t.list.count()==2
    t.list.item(0).setCheckState(Qt.CheckState.Unchecked)
    t.edit_text.setText('합성 업무 A 수정');t.save_button.click()
    assert page.store.todos()[0]['text']=='합성 업무 A 수정' and page.store.todos()[0]['done']==0
    monkeypatch.setattr('work_journal.page.delete_confirm',lambda *_:False);t.delete()
    assert len(page.store.todos())==2
    monkeypatch.setattr('work_journal.page.delete_confirm',lambda *_:True);t.delete()
    assert [r['text'] for r in page.store.todos()]==['합성 업무 B']
    assert t.list.currentRow()==-1 and not t.edit_text.isEnabled()


def test_same_date_multiple_notes_past_lookup_edit_delete(page,monkeypatch):
    n=page.entries
    n.day.setDate(QDate(2020,2,29));n.body.setPlainText('첫 기록\n둘째 줄');n.save_button.click()
    n.new_button.click();n.body.setPlainText('별도 기록');n.save_button.click()
    assert len(page.store.entries('2020-02-29'))==2
    n.list.setCurrentRow(0);assert n.body.toPlainText()=='첫 기록\n둘째 줄'
    n.body.setPlainText('첫 기록 수정');n.save_button.click()
    n.day.setDate(QDate.currentDate());assert n.list.count()==0
    n.day.setDate(QDate(2020,2,29));assert n.list.count()==2
    n.list.setCurrentRow(1)
    monkeypatch.setattr('work_journal.page.delete_confirm',lambda *_:False);n.delete_button.click()
    assert len(page.store.entries('2020-02-29'))==2
    monkeypatch.setattr('work_journal.page.delete_confirm',lambda *_:True);n.delete_button.click()
    assert [r['text'] for r in page.store.entries('2020-02-29')]==['첫 기록 수정']


def test_draft_survives_internal_tabs_and_date_or_selection_cancel(page,monkeypatch):
    n=page.entries;initial=n.current_day
    n.body.setPlainText('미저장 기록');page.tabs.setCurrentIndex(0);page.tabs.setCurrentIndex(1)
    assert n.body.toPlainText()=='미저장 기록'
    monkeypatch.setattr('work_journal.page.discard_input',lambda *_:False)
    n.day.setDate(QDate(2020,1,1));n.new_button.click()
    assert n.current_day==initial and n.day.date().toString('yyyy-MM-dd')==initial and n.body.toPlainText()=='미저장 기록'
    assert not page.prepare_close()
    monkeypatch.setattr('work_journal.page.discard_input',lambda *_:True)
    assert page.prepare_close() and n.body.toPlainText()=='미저장 기록' # Exit permission does not erase a draft early.


def test_todo_edit_selection_cancel_keeps_original_editor(page,monkeypatch):
    t=page.todo
    for text in ('A','B'):t.new_text.setText(text);t.add()
    t.list.setCurrentRow(0);t.edit_text.setText('미저장 A')
    monkeypatch.setattr('work_journal.page.discard_input',lambda *_:False);t.list.setCurrentRow(1)
    assert t.list.currentRow()==0 and t.edit_text.text()=='미저장 A'
    assert [r['text'] for r in page.store.todos()]==['A','B']


def test_store_denial_keeps_add_edit_checkbox_note_and_delete_state(page,monkeypatch):
    t=page.todo;t.new_text.setText('유지');t.add();t.list.setCurrentRow(0)
    n=page.entries;n.body.setPlainText('기존 기록');n.save()
    page.store.connection.execute('PRAGMA query_only=ON')
    t.new_text.setText('실패 입력');t.add();assert t.new_text.text()=='실패 입력' and t.list.count()==1
    t.edit_text.setText('실패 수정');t.save();assert t.edit_text.text()=='실패 수정' and t.list.item(0).text()=='유지'
    t.list.item(0).setCheckState(Qt.CheckState.Checked)
    assert t.list.item(0).checkState()==Qt.CheckState.Unchecked
    n.body.setPlainText('실패 기록');n.save();assert n.body.toPlainText()=='실패 기록' and n.dirty()
    monkeypatch.setattr('work_journal.page.delete_confirm',lambda *_:True)
    t.delete();n.delete();assert t.list.count()==1 and n.list.count()==1
    assert '저장하지 못했습니다' in t.status.text() and '저장하지 못했습니다' in n.status.text()
    assert page.store.todos()[0]['text']=='유지' and page.store.entries(n.current_day)[0]['text']=='기존 기록'


@pytest.mark.parametrize('theme',['dark','light'])
def test_theme_resize_retains_controls_and_draft(page,qapp,theme):
    from PySide6.QtGui import QPalette
    page.entries.body.setPlainText('긴 합성 기록\n'*50)
    page.apply_workspace_theme(THEMES[theme]);page.resize(610,430);page.tabs.setCurrentIndex(1);qapp.processEvents()
    assert page.entries.body.toPlainText()=='긴 합성 기록\n'*50
    assert page.entries.save_button.isVisible() and not page.entries.save_button.visibleRegion().isEmpty()
    assert page.entries.body.palette().color(QPalette.ColorRole.Text).name().lower()==THEMES[theme].text.lower()
    assert page.entries.body.palette().color(QPalette.ColorRole.Base).name().lower()==THEMES[theme].surface.lower()
    edit=page.entries.day.lineEdit()
    assert edit.contentsRect().width() >= edit.fontMetrics().horizontalAdvance(page.entries.day.date().toString('yyyy.MM.dd'))+10


def test_inline_row_actions_keyboard_cancel_resize_and_save(page,qapp,monkeypatch):
    from PySide6.QtTest import QTest
    t=page.todo
    for value in ('할 일 A','할 일 B'):t.new_text.setText(value);t.add()
    t.list.setCurrentRow(0);t.list.setFocus();QTest.keyClick(t.list,Qt.Key.Key_F2);qapp.processEvents()
    assert t.inline.isVisible() and t.edit_text.hasFocus()
    t.edit_text.setText('저장 전 변경');page.resize(640,480);qapp.processEvents()
    assert t.inline.geometry().intersects(t.list.viewport().rect()) and not t.save_button.visibleRegion().isEmpty()
    monkeypatch.setattr('work_journal.page.discard_input',lambda *_:False)
    t.cancel_button.click();assert t.editing and t.dirty()
    t.row_action(1,'edit');assert t.selected==t.list.item(0).data(Qt.ItemDataRole.UserRole) and t.edit_text.text()=='저장 전 변경'
    monkeypatch.setattr('work_journal.page.discard_input',lambda *_:True)
    t.cancel_button.click();assert not t.editing and not t.inline.isVisible() and t.edit_text.text()=='할 일 A'
    t.row_action(0,'edit');t.edit_text.setText('실제 변경');t.save_button.click()
    assert not t.inline.isVisible() and [r['text'] for r in page.store.todos()]==['실제 변경','할 일 B']
    monkeypatch.setattr('work_journal.page.delete_confirm',lambda *_:True)
    QTest.keyClick(t.list,Qt.Key.Key_Delete)
    assert [r['text'] for r in page.store.todos()]==['할 일 B']


def test_record_preview_and_dirty_indicator_do_not_modify_saved_text(page,qapp):
    n=page.entries;page.tabs.setCurrentIndex(1)
    raw='  첫 줄  \n둘째 줄\n세 번째 줄 보존\n'
    n.body.setPlainText(raw);assert n.changed.text()=='저장하지 않은 변경'
    n.save_button.click();assert n.changed.text()=='변경 없음'
    assert n.list.item(0).text()==raw and n.list.item(0).toolTip()==raw
    assert page.store.entries(n.current_day)[0]['text']==raw
    page.resize(1100,740);qapp.processEvents()
    assert n.split.orientation()==Qt.Orientation.Horizontal
    widths=n.split.sizes();assert .24<widths[0]/sum(widths)<.34
    page.resize(640,480);qapp.processEvents()
    # Approved 0.2.17 keeps the list on the left even at 640px.
    assert n.split.orientation()==Qt.Orientation.Horizontal and n.list.height()>=76
    assert not n.save_button.visibleRegion().isEmpty()
    n.new();n.body.setPlainText('두 번째 기록\n목록 미리보기');n.save()
    qapp.processEvents()
    first=n.list.visualItemRect(n.list.item(0));second=n.list.visualItemRect(n.list.item(1))
    assert first.left()==second.left() and first.bottom()<second.top()
    assert n.list.viewport().rect().contains(first) and n.list.viewport().rect().contains(second)
    assert first.width()>=n.list.viewport().width()*.45


def test_clicking_another_rows_action_asks_once_and_keeps_draft(page,qapp,monkeypatch):
    from PySide6.QtTest import QTest
    t=page.todo
    for value in ('업무 A','업무 B'):t.new_text.setText(value);t.add()
    t.row_action(0,'edit');t.edit_text.setText('A 미저장')
    prompts=[]
    monkeypatch.setattr('work_journal.page.discard_input',lambda *_:prompts.append('asked') or False)
    qapp.processEvents()
    for action_index in (0,1):
        rect=t.delegate.action_rects(t.list.visualItemRect(t.list.item(1)))[action_index]
        QTest.mouseClick(t.list.viewport(),Qt.MouseButton.LeftButton,pos=rect.center())
        assert t.list.currentRow()==0 and t.editing and t.edit_text.text()=='A 미저장'
    assert prompts==['asked','asked']
    assert [r['text'] for r in page.store.todos()]==['업무 A','업무 B']
