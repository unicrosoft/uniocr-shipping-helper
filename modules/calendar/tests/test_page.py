from dataclasses import replace
import pytest
from PySide6.QtCore import Qt,QDate,QTimer,QPoint,QRect
from PySide6.QtTest import QTest
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QApplication,QDialog,QWidget
import _uni_ui_library
from uni_ui.workspace import THEMES
from work_calendar.rules import Event,CalendarError
from work_calendar.store import CalendarStore
from work_calendar.page import CalendarPage
from work_calendar.editor import EventEditor


@pytest.fixture(scope='session')
def qapp():
    app=QApplication.instance() or QApplication([]);app.setQuitOnLastWindowClosed(False);return app


@pytest.fixture
def page(qapp,tmp_path):
    store=CalendarStore(tmp_path/'synthetic-calendar.sqlite3');page=CalendarPage(store)
    page.resize(1200,800);page.date.setDate(QDate(2026,11,15));page.show();qapp.processEvents()
    yield page
    if page.editor is not None:page.editor.done(0)
    page.hide();page.deleteLater();qapp.processEvents();store.close()


def settle(qapp):
    for _ in range(3):qapp.processEvents();QTest.qWait(15)


def test_month_week_day_and_navigation_do_not_write(page,qapp):
    page.store.add(Event('월간 확인','2026-01-15','원문 <b>그대로</b>',kind='monthly'));page.refresh()
    writes=page.store.connection.total_changes
    assert page.month_list.count()==1 and page.month.rowCount()==6 and page.month.columnCount()==7
    page.mode.setCurrentIndex(1);settle(qapp)
    assert len(page.week.columns)==7
    assert [b.property('date').dayOfWeek() for b in page.week.headings]==list(range(1,8))
    assert [b.property('date').toString('yyyy-MM-dd') for b in page.week.headings]==['2026-11-09','2026-11-10','2026-11-11','2026-11-12','2026-11-13','2026-11-14','2026-11-15']
    page.next.click();assert page.date.date()==QDate(2026,11,22)
    page.previous.click();page.mode.setCurrentIndex(2);assert page.day_list.count()==1
    page.day_list.setCurrentRow(0);assert '원문 <b>그대로</b>' in page.details.toPlainText()
    page.next.click();assert page.day_list.count()==0
    page.mode.setCurrentIndex(0);page.next.click();assert page.date.date()==QDate(2026,12,16)
    page.today.click();assert page.date.date()==QDate.currentDate()
    assert page.store.connection.total_changes==writes


def test_register_via_actual_button_and_move_to_saved_date(page,qapp):
    failures=[]
    def fill():
        editor=QApplication.activeModalWidget()
        try:
            assert isinstance(editor,EventEditor)
            editor.title.setText('새 일정');editor.date.setDate(QDate(2026,12,31));editor.details.setPlainText('원문\n내용')
            editor.save_button.click()
        except Exception as exc:
            failures.append(exc)
            if editor:editor.done(0)
    QTimer.singleShot(80,fill);page.new_button.click();settle(qapp)
    assert not failures and page.editor is None
    assert page.date.date()==QDate(2026,12,31) and page.month_list.count()==1
    assert page.selected.event.details=='원문\n내용'


def test_editor_missing_title_failure_keeps_input_and_dirty_close_protection(page,qapp,monkeypatch):
    editor=EventEditor(page.store,'2026-11-15',page)
    assert not editor.save_button.isEnabled()
    editor.title.setText('  ');assert not editor.save_button.isEnabled()
    editor.title.setText('작성 중');editor.details.setPlainText('저장 전 내용')
    def fail(*_):raise CalendarError('합성 저장 실패 · 입력 유지')
    monkeypatch.setattr(page.store,'add',fail);editor.save()
    assert not editor.saved and editor.title.text()=='작성 중' and '실패' in editor.status.text()
    monkeypatch.setattr('work_calendar.editor.ask',lambda *_:False);editor.show();editor.reject()
    assert editor.isVisible() and editor.details.toPlainText()=='저장 전 내용'
    monkeypatch.setattr('work_calendar.editor.ask',lambda *_:True);editor.reject();assert not editor.isVisible()
    editor.deleteLater()


def test_editor_recurring_anchor_and_selected_forward_scope(page,qapp):
    page.store.add(Event('31일','2026-01-31','원문',kind='bimonthly'))
    row=page.store.occurrences('2026-03-31','2026-03-31')[0]
    editor=EventEditor(page.store,row.date,page,item=row)
    assert editor.date.date()==QDate(2026,1,31)
    editor.title.setText('수정');editor.save()
    assert editor.result()==QDialog.DialogCode.Accepted
    assert page.store.occurrences('2026-05-31','2026-05-31')[0].event.title=='수정'
    assert page.store.occurrences('2026-01-31','2026-01-31')[0].event.title=='31일'
    assert page.store.occurrences('2026-03-31','2026-03-31')[0].event.anchor=='2026-01-31'
    editor.deleteLater()


def test_completion_immediate_and_reopen_each_occurrence(page,qapp):
    page.store.add(Event('15일','2026-01-15',kind='monthly'));page.mode.setCurrentIndex(2);page.refresh()
    page.day_list.item(0).setCheckState(Qt.CheckState.Checked);settle(qapp)
    assert page.store.occurrences('2026-11-15','2026-11-15')[0].done
    page.date.setDate(QDate(2026,12,15));assert not page.store.occurrences('2026-12-15','2026-12-15')[0].done
    page.date.setDate(QDate(2026,11,15));page.day_list.item(0).setCheckState(Qt.CheckState.Unchecked)
    assert not page.store.occurrences('2026-11-15','2026-11-15')[0].done


def test_completion_failure_restores_checkbox_and_reports_failure(page,qapp,monkeypatch):
    page.store.add(Event('일정','2026-11-15'));page.mode.setCurrentIndex(2);page.refresh()
    def fail(*_):raise CalendarError('합성 저장 실패')
    monkeypatch.setattr(page.store,'set_done',fail);page.day_list.item(0).setCheckState(Qt.CheckState.Checked);settle(qapp)
    assert page.day_list.item(0).checkState()==Qt.CheckState.Unchecked
    assert not page.store.occurrences('2026-11-15','2026-11-15')[0].done and '실패' in page.status.text()


def test_delete_cancel_then_following_only_and_completed_history(page,qapp,monkeypatch):
    page.store.add(Event('반복','2026-01-15',kind='monthly'));page.mode.setCurrentIndex(2);page.refresh();page.day_list.setCurrentRow(0)
    monkeypatch.setattr('work_calendar.page.ask',lambda *_:False);page.delete_button.click();assert page.day_list.count()==1
    monkeypatch.setattr('work_calendar.page.ask',lambda *_:True);page.delete_button.click();assert page.day_list.count()==0
    assert page.store.occurrences('2026-10-15','2026-10-15')
    assert not page.store.occurrences('2026-12-15','2026-12-15')


def test_week_keeps_seven_columns_and_independent_day_scroll(page,qapp):
    for index in range(24):page.store.add(Event('많은 일정 '+str(index),'2026-11-09',kind='daily'))
    page.resize(640,480);page.mode.setCurrentIndex(1);settle(qapp)
    assert page.week.content.width()>=7*166 and page.week.horizontalScrollBar().maximum()>0
    assert len({column.parentWidget().x() for column in page.week.columns})==7
    assert len({column.parentWidget().y() for column in page.week.columns})==1
    first,second=page.week.columns[:2];assert first.verticalScrollBar().maximum()>0
    before=second.verticalScrollBar().value();first.verticalScrollBar().setValue(first.verticalScrollBar().maximum())
    assert second.verticalScrollBar().value()==before
    first.setCurrentRow(0);second.setCurrentRow(0)
    assert len(first.selectedItems())==0 and len(second.selectedItems())==1


@pytest.mark.parametrize('size',[(1920,1000),(960,540),(640,480)])
@pytest.mark.parametrize('theme',['dark','light'])
def test_theme_resize_controls_long_text_and_no_data_changes(page,qapp,size,theme):
    page.store.add(Event('긴 일정명 '*20,'2026-11-15','긴 내용\n'*100));page.refresh()
    before=page.store.connection.total_changes;page.resize(*size);page.apply_workspace_theme(THEMES[theme]);settle(qapp)
    for mode in range(3):
        page.mode.setCurrentIndex(mode);settle(qapp)
        for control in (page.mode,page.new_button,page.previous,page.date,page.next,page.today,page.edit_button,page.delete_button):
            assert page.rect().contains(QRect(control.mapTo(page,QPoint()),control.size()))
    page.mode.setCurrentIndex(2);page.day_list.setCurrentRow(0)
    assert '긴 내용\n'*100 in page.details.toPlainText()
    assert page.store.connection.total_changes==before


def test_navigation_and_final_close_protect_open_editor(page,monkeypatch):
    editor=EventEditor(page.store,'2026-11-15',page);page.editor=editor;editor.title.setText('미저장')
    assert not page.may_leave()
    monkeypatch.setattr('work_calendar.page.ask',lambda *_:False)
    assert not page.prepare_close() and editor.title.text()=='미저장'
    monkeypatch.setattr('work_calendar.page.ask',lambda *_:True)
    assert page.prepare_close()
    page.editor=None;editor.deleteLater()


def test_write_and_refresh_failure_never_leaves_successful_checkbox(page,qapp,monkeypatch):
    page.store.add(Event('보존','2026-11-15'));page.mode.setCurrentIndex(2);page.refresh()
    def fail(*_):raise CalendarError('합성 저장·조회 실패')
    monkeypatch.setattr(page.store,'set_done',fail);monkeypatch.setattr(page.store,'occurrences',fail)
    page.day_list.item(0).setCheckState(Qt.CheckState.Checked);settle(qapp)
    assert page.day_list.item(0).checkState()==Qt.CheckState.Unchecked and '실패' in page.status.text()


@pytest.mark.parametrize('theme',['dark','light'])
def test_editor_form_surface_matches_theme_and_save_stays_reachable(page,qapp,theme):
    page.apply_workspace_theme(THEMES[theme]);editor=EventEditor(page.store,'2026-11-15',page)
    try:
        editor.show();settle(qapp)
        form=editor.findChild(QWidget,'ownedDialogForm')
        assert form is not None and form.grab().toImage().pixelColor(2,2)==QColor(THEMES[theme].background)
        assert editor.rect().contains(QRect(editor.save_button.mapTo(editor,QPoint()),editor.save_button.size()))
    finally:editor.done(0);editor.deleteLater()


def test_long_selected_title_never_pushes_actions_off_small_window(page,qapp):
    page.store.add(Event('매우 긴 일정명 '*60,'2026-11-15','내용\n'*100));page.resize(640,480);page.mode.setCurrentIndex(2);page.refresh()
    page.day_list.setCurrentRow(0);settle(qapp)
    assert page.height()==480 and page.subject.toolTip()=='매우 긴 일정명 '*60
    for button in (page.edit_button,page.delete_button,page.new_button):
        assert page.rect().contains(QRect(button.mapTo(page,QPoint()),button.size()))
