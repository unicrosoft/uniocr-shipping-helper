"""Real notebook storage and decisions with the opt-in common light design."""
import hashlib
import pytest
from PySide6.QtCore import Qt, QDate, QPoint, QRect, QTimer
from PySide6.QtGui import QFont, QPalette
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget
import _uni_ui_library
from uni_ui.design import Prompt, CalendarPopup
from uni_ui.design.theme import COLORS as C
from uni_ui.pages import Page, PageSpec
from uni_ui.workspace import THEMES
from workdori_app import WorkdoriWindow
from work_journal.page import JournalPage
from work_journal.store import JournalStore


@pytest.fixture
def common_page(tmp_path):
    app = QApplication.instance() or QApplication([])
    store = JournalStore(tmp_path/'synthetic-common.sqlite3')
    page = JournalPage(store)
    page.apply_workspace_theme(THEMES['dark'])
    page.apply_common_design()
    host = WorkdoriWindow((PageSpec('journal', '업무일지', lambda: Page(page)),
                           PageSpec('other', '시험용 빈 화면', lambda: Page(QWidget()))))
    host.theme_changed.connect(page.apply_workspace_theme)
    host.menu.select('journal');host.resize(1200,800);host.show();app.processEvents()
    yield app, host, page
    host.hide();host.deleteLater();app.processEvents();store.close()


def decide(app, call, choice):
    timer = QTimer();timer.setInterval(10)
    seen=[];errors=[]
    def tick():
        dialog=QApplication.activeModalWidget()
        if not isinstance(dialog, Prompt):return
        timer.stop();seen.append(dialog)
        try:
            assert list(dialog.buttons)==['confirm','cancel']
            assert dialog.buttons['cancel'].isDefault()
            assert dialog.title_label.font().pixelSize()==24
            assert dialog.message.font().pixelSize()==20
            from test_messages import contrast
            background=dialog.grab().toImage().pixelColor(10,10)
            foreground=dialog.message.palette().color(QPalette.ColorRole.WindowText)
            assert contrast(foreground,background)>=4.5
            assert background.name()==C['surface'].lower()
            assert foreground.name()==C['text'].lower()
            assert all(b.height()>=48 for b in dialog.buttons.values())
            if choice=='escape':QTest.keyClick(dialog,Qt.Key.Key_Escape)
            elif choice=='enter':QTest.keyClick(dialog,Qt.Key.Key_Return)
            elif choice=='close':dialog.findChild(QWidget,'closeDialog').click()
            else:QTest.mouseClick(dialog.buttons[choice],Qt.MouseButton.LeftButton)
        except Exception as exc:
            errors.append(exc);dialog.reject()
    timer.timeout.connect(tick);timer.start()
    # A watchdog is a test failure, never an implicit confirm/cancel success.
    watchdog=QTimer();watchdog.setSingleShot(True)
    def expired():
        errors.append(AssertionError('common confirmation did not open'))
        modal=QApplication.activeModalWidget()
        if modal is not None:modal.reject()
    watchdog.timeout.connect(expired);watchdog.start(3000)
    try:result=call()
    finally:timer.stop();watchdog.stop()
    assert seen and not errors,errors
    return result


def test_common_controls_keep_actual_calendar_format_fonts_and_app_palette(common_page):
    app,host,page=common_page;n=page.entries;palette=QPalette(app.palette());font=QFont(app.font())
    day=n.day.date();limits=(n.day.minimumDate(),n.day.maximumDate())
    page.tabs.setCurrentIndex(1);app.processEvents()
    assert page.property('commonJournalDesign') and isinstance(n.day.calendarWidget(),CalendarPopup)
    assert n.day.displayFormat()=='yyyy.MM.dd' and n.day.date()==day
    assert n.body.font().family()=='Pretendard' and n.body.font().pixelSize()==18
    assert n.day.font().pixelSize()==18
    assert n.day.lineEdit().contentsRect().width()>=n.day.lineEdit().fontMetrics().horizontalAdvance(n.day.text())+10
    assert min(page.todo.add_button.height(),n.save_button.height(),n.day.height())>=48
    page.apply_workspace_theme(THEMES['light']);page.apply_workspace_theme(THEMES['dark'])
    assert app.palette()==palette and app.font()==font
    assert (n.day.minimumDate(),n.day.maximumDate())==limits
    assert n.body.palette().color(QPalette.ColorRole.Text).name()==C['text']
    assert page.tabs.count()==2 and [page.tabs.tabText(i)for i in range(2)]==['할 일','업무일지']


def test_todos_real_click_keyboard_edit_complete_delete_and_reopen(common_page):
    app,host,page=common_page;t=page.todo
    for text in ('합성 업무 A','합성 업무 B'):
        t.new_text.setText(text);QTest.keyClick(t.new_text,Qt.Key.Key_Return)
    t.list.setCurrentRow(0);t.list.setFocus();QTest.keyClick(t.list,Qt.Key.Key_F2);app.processEvents()
    assert t.inline.isVisible()
    t.edit_text.setText('  합성 업무 A 수정  ');QTest.mouseClick(t.save_button,Qt.MouseButton.LeftButton)
    item=t.list.item(0)
    # Space uses the existing item-view checkbox event and immediate DB write.
    t.list.setFocus();QTest.keyClick(t.list,Qt.Key.Key_Space)
    assert store_rows(page)[0]['done']==1 and item.checkState()==Qt.CheckState.Checked
    QTest.keyClick(t.list,Qt.Key.Key_Space);assert store_rows(page)[0]['done']==0
    rect=t.delegate.action_rects(t.list.visualItemRect(t.list.item(1)))[1]
    decide(app,lambda:QTest.mouseClick(t.list.viewport(),Qt.MouseButton.LeftButton,pos=rect.center()),'cancel')
    assert len(store_rows(page))==2
    decide(app,lambda:QTest.mouseClick(t.list.viewport(),Qt.MouseButton.LeftButton,pos=rect.center()),'confirm')
    assert [r['text']for r in store_rows(page)]==['  합성 업무 A 수정  ']
    reopened=JournalStore(page.store.path)
    try:assert reopened.todos()==store_rows(page)
    finally:reopened.close()


def store_rows(page):return page.store.todos()


@pytest.mark.parametrize('choice',['cancel','escape','close','enter'])
def test_safe_unsaved_actions_keep_note_date_selection_and_raw_store(common_page,choice):
    app,host,page=common_page;n=page.entries;page.tabs.setCurrentIndex(1)
    n.body.setPlainText('기존 원문\n공백  보존');n.save();key=n.selected;day=n.current_day
    before=page.store.connection.serialize();n.body.appendPlainText('미저장 원문')
    decide(app,lambda:n.day.setDate(n.day.date().addDays(-1)),choice)
    assert n.current_day==day and n.day.date().toString('yyyy-MM-dd')==day
    assert n.selected==key and n.body.toPlainText().endswith('미저장 원문')
    assert page.store.connection.serialize()==before
    assert host.menu.select('other') and host.menu.select('journal')
    assert n.body.toPlainText().endswith('미저장 원문')


def test_explicit_discard_and_delete_keep_existing_two_decisions(common_page):
    app,host,page=common_page;n=page.entries;page.tabs.setCurrentIndex(1)
    n.body.setPlainText('저장 기록');n.save();n.body.appendPlainText('버릴 입력')
    decide(app,n.new,'confirm');assert not n.dirty() and n.selected is None
    assert page.store.entries(n.current_day)[0]['text']=='저장 기록'
    n.list.setCurrentRow(0)
    decide(app,n.delete,'cancel');assert n.list.count()==1
    decide(app,n.delete,'confirm');assert not page.store.entries(n.current_day)


def test_real_save_denial_keeps_note_todo_checkbox_and_delete_until_retry(common_page):
    app,host,page=common_page;t=page.todo;n=page.entries
    t.new_text.setText('기존 할 일');t.add();t.list.setCurrentRow(0)
    page.tabs.setCurrentIndex(1);n.body.setPlainText('원문 기록');n.save();key=n.selected
    before=page.store.connection.serialize();page.store.connection.execute('PRAGMA query_only=ON')
    n.body.setPlainText('저장 실패 입력');n.save_button.click()
    t.new_text.setText('추가 실패 입력');t.add();t.edit_text.setText('수정 실패 입력');t.save()
    t.list.item(0).setCheckState(Qt.CheckState.Checked)
    decide(app,n.delete,'confirm')
    assert n.selected==key and n.dirty() and n.status.property('failed')
    assert n.body.toPlainText()=='저장 실패 입력' and t.new_text.text()=='추가 실패 입력'
    assert t.edit_text.text()=='수정 실패 입력' and t.list.item(0).checkState()==Qt.CheckState.Unchecked
    assert page.store.connection.serialize()==before
    page.store.connection.execute('PRAGMA query_only=OFF');n.save_button.click()
    assert not n.dirty() and page.store.entries(n.current_day)[0]['text']=='저장 실패 입력'


@pytest.mark.parametrize('size',[(1920,1080),(640,480)])
@pytest.mark.parametrize('scene',['empty','many','failure'])
def test_common_layout_fixed_actions_independent_scroll_and_full_source(common_page,size,scene):
    app,host,page=common_page;n=page.entries;page.tabs.setCurrentIndex(1)
    if scene!='empty':
        for i in range(32):page.store.add_entry(n.current_day,f'  합성 긴 제목 {i}  \n'+'본문 '*300)
        n.rows={r['id']:r for r in page.store.entries(n.current_day)};n.fill();n.list.setCurrentRow(0)
    if scene=='failure':
        page.store.connection.execute('PRAGMA query_only=ON');n.body.appendPlainText('미저장 입력');n.save()
    host.resize(*size);app.processEvents()
    if size==(1920,1080) and app.platformName()=='windows':
        # Native window decorations/taskbar are outside the client layout.
        # Validate the maximized real client instead of demanding a 1080px
        # client on a 1080px monitor. Offscreen retains the exact-size contract.
        host.showMaximized();app.processEvents()
        area=host.screen().availableGeometry()
        assert host.isMaximized() and host.width()==area.width()
        assert 0<host.height()<=area.height()
    else:
        assert (host.width(),host.height())==size
    for w in (n.day,n.new_button,n.body,n.save_button,n.delete_button,n.changed):
        rect=QRect(w.mapTo(host,QPoint()),w.size())
        assert w.isVisible() and host.rect().contains(rect),(w.accessibleName(),rect,host.rect())
    assert n.split.orientation()==Qt.Orientation.Horizontal
    assert n.day.lineEdit().contentsRect().width()>=n.day.lineEdit().fontMetrics().horizontalAdvance(n.day.text())+10
    assert n.body.height()>=120
    if scene!='empty':
        assert n.list.verticalScrollBar().maximum()>0
        assert n.list.item(0).text().startswith('  합성 긴 제목 0  \n')
        old=n.body.toPlainText();n.list.verticalScrollBar().setValue(n.list.verticalScrollBar().maximum())
        assert n.body.toPlainText()==old


def test_theme_reapply_keeps_widgets_drafts_failure_scroll_and_no_store_writes(common_page):
    app,host,page=common_page;n=page.entries;page.tabs.setCurrentIndex(1)
    for i in range(32):page.store.add_entry(n.current_day,f'합성 {i}\n'+'본문 '*100)
    n.rows={r['id']:r for r in page.store.entries(n.current_day)};n.fill();n.list.setCurrentRow(0)
    app.processEvents();n.list.verticalScrollBar().setValue(150)
    n.body.appendPlainText('미저장');page.store.connection.execute('PRAGMA query_only=ON');n.save()
    identity=(n.body,n.list,page.todo.new_text);raw=n.body.toPlainText();before=page.store.connection.serialize();position=n.list.verticalScrollBar().value()
    for theme in ('light','dark','light'):page.apply_workspace_theme(THEMES[theme]);app.processEvents()
    assert (n.body,n.list,page.todo.new_text)==identity and n.body.toPlainText()==raw
    assert n.save_failed and n.list.verticalScrollBar().value()==position
    assert page.store.connection.serialize()==before


def test_selected_rows_have_stable_geometry_and_blue_border_without_data_mutation(common_page):
    app,host,page=common_page;n=page.entries;page.tabs.setCurrentIndex(1)
    for i in range(2):page.store.add_entry(n.current_day,f'합성 {i}\n미리보기')
    n.rows={r['id']:r for r in page.store.entries(n.current_day)};n.fill();app.processEvents()
    before=hashlib.sha256(page.store.connection.serialize()).hexdigest()
    rects=[n.list.visualItemRect(n.list.item(i))for i in range(2)]
    n.list.setCurrentRow(0);app.processEvents()
    assert rects==[n.list.visualItemRect(n.list.item(i))for i in range(2)]
    image=n.list.viewport().grab().toImage();rect=rects[0]
    assert any(image.pixelColor(x,rect.top()+1).name()==C['blue'].lower()for x in range(rect.left()+4,min(rect.right(),image.width()-1)))
    assert hashlib.sha256(page.store.connection.serialize()).hexdigest()==before


def test_exit_confirmation_and_keyboard_order_preserve_pending_inputs(common_page):
    app,host,page=common_page;n=page.entries;page.tabs.setCurrentIndex(1)
    n.body.setPlainText('종료 전 보호');page.todo.new_text.setText('새 할 일 입력')
    assert decide(app,page.prepare_close,'cancel') is False
    assert n.body.toPlainText()=='종료 전 보호' and page.todo.new_text.text()=='새 할 일 입력'
    assert decide(app,page.prepare_close,'confirm') is True
    # Exit permission alone does not erase pending input before actual exit.
    assert n.body.toPlainText()=='종료 전 보호'
    host.raise_();host.activateWindow();QTest.qWait(30)
    n.day.setFocus();n.day.setCurrentSection(n.day.Section.DaySection)
    QTest.keyClick(n.day,Qt.Key.Key_Tab);assert n.new_button.hasFocus()
    n.body.clear();n.body.setPlainText('기록');n.save()
    n.new_button.setFocus();QTest.keyClick(n.new_button,Qt.Key.Key_Tab);assert n.list.hasFocus()
    QTest.keyClick(n.list,Qt.Key.Key_Tab);assert n.body.hasFocus()
