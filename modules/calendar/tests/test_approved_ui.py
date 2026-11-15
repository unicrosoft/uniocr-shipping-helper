"""Approved UI against the real existing SQLite store; synthetic paths only."""
import pytest
from PySide6.QtCore import Qt,QDate,QPoint,QTimer
from PySide6.QtGui import QFont,QColor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication,QMessageBox
import _uni_ui_library
from uni_ui.workspace import THEMES
from work_calendar.page import CalendarPage
from work_calendar.rules import Event,CalendarError
from work_calendar.store import CalendarStore
from work_calendar.views import OccurrenceDelegate


@pytest.fixture(scope='session')
def qapp():
    app=QApplication.instance() or QApplication([]);app.setQuitOnLastWindowClosed(False);return app


def settle(qapp):
    for _ in range(3):qapp.processEvents();QTest.qWait(15)


@pytest.fixture
def page(qapp,tmp_path):
    store=CalendarStore(tmp_path/'synthetic.sqlite3');p=CalendarPage(store)
    for n in range(30):store.add(Event(f'합성 일정 {n:02}', '2026-11-15','원문\n'*10,kind='daily'))
    p.resize(1500,950);p.date.setDate(QDate(2026,11,15));p.mode.setCurrentIndex(2);p.show();settle(qapp)
    yield p
    p.hide();p.deleteLater();settle(qapp);store.close()


def native_click(listing,item,*,check=False):
    rect=listing.visualItemRect(item)
    pos=OccurrenceDelegate.check_rect(rect).center() if check else QPoint(rect.x()+80,rect.center().y())
    QTest.mouseClick(listing.viewport(),Qt.MouseButton.LeftButton,pos=pos)


def test_mouse_selection_does_not_write_and_checkbox_keeps_other_selection(page,qapp):
    listing=page.day_list;before=page.store.connection.total_changes
    native_click(listing,listing.item(0));settle(qapp);selected=page.selected.key
    assert page.store.connection.total_changes==before
    target=listing.item(1).data(Qt.ItemDataRole.UserRole);native_click(listing,listing.item(1),check=True);settle(qapp)
    assert page.selected.key==selected
    assert next(r for r in page.store.occurrences(target.date,target.date) if r.key==target.key).done
    assert not next(r for r in page.store.occurrences(target.date,target.date) if r.key==selected).done
    reopened=CalendarStore(page.store.path)
    try:assert next(r for r in reopened.occurrences(target.date,target.date) if r.key==target.key).done
    finally:reopened.close()


def test_native_completion_and_reopen_persist_with_timestamps(page,qapp):
    item=page.day_list.item(0);target=item.data(Qt.ItemDataRole.UserRole)
    native_click(page.day_list,item,check=True);settle(qapp)
    reopened=CalendarStore(page.store.path)
    try:state=next(r for r in reopened.occurrences(target.date,target.date) if r.key==target.key);assert state.done and state.completed_at
    finally:reopened.close()
    checked=next(page.day_list.item(i) for i in range(page.day_list.count()) if page.day_list.item(i).data(Qt.ItemDataRole.UserRole).key==target.key)
    page.day_list.scrollToItem(checked);settle(qapp);native_click(page.day_list,checked,check=True);settle(qapp)
    reopened=CalendarStore(page.store.path)
    try:
        state=next(r for r in reopened.occurrences(target.date,target.date) if r.key==target.key)
        assert not state.done and not state.completed_at
        assert reopened.connection.execute("SELECT COUNT(*) FROM changes WHERE operation IN ('complete','reopen')").fetchone()[0]==2
    finally:reopened.close()


def test_same_day_check_keeps_scroll_but_new_date_resets_and_clears_selection(page,qapp):
    listing=page.day_list;bar=listing.verticalScrollBar();bar.setValue(bar.maximum()//2);settle(qapp)
    visible=[listing.item(i) for i in range(listing.count()) if 0<=listing.visualItemRect(listing.item(i)).top() and listing.visualItemRect(listing.item(i)).bottom()<listing.viewport().height()]
    native_click(listing,visible[0]);settle(qapp);selected=page.selected.key;position=bar.value()
    native_click(listing,visible[1],check=True);settle(qapp)
    assert position>0 and bar.value()==position and page.selected.key==selected
    page.date.setDate(QDate(2026,11,16));settle(qapp)
    assert bar.value()==0 and page.selected is None and not page.edit_button.isEnabled()
    page.date.setDate(QDate(2026,11,15));settle(qapp);assert bar.value()==0


def test_selection_updates_document_without_refilling_list(page,qapp):
    before=page.day_list.fill_count;writes=page.store.connection.total_changes
    native_click(page.day_list,page.day_list.item(2));settle(qapp)
    assert page.day_list.fill_count==before and page.store.connection.total_changes==writes


@pytest.mark.parametrize('theme',['dark','light'])
def test_month_ratio_and_week_fold_keep_columns_and_data(page,qapp,theme):
    page.apply_workspace_theme(THEMES[theme]);page.mode.setCurrentIndex(0);settle(qapp);page.seed_ratios();settle(qapp)
    sizes=page.month_side.sizes();assert .57<sizes[0]/sum(sizes)<.63
    page.month_list.setCurrentRow(0);page.mode.setCurrentIndex(1);settle(qapp)
    gap=page.week.columns[0].parentWidget().width()+1
    gap_image=page.week.content.grab().toImage();ratio=gap_image.devicePixelRatio()
    assert gap_image.pixelColor(round(gap*ratio),round(60*ratio))==QColor(THEMES[theme].background)
    before=page.store.connection.total_changes
    columns=[(w.parentWidget().x(),w.parentWidget().width()) for w in page.week.columns]
    page.week_detail.fold.click();settle(qapp)
    assert not page.week_detail.document.isVisible() and page.edit_button.isVisible() and page.delete_button.isVisible()
    page.week_detail.fold.click();settle(qapp)
    assert columns==[(w.parentWidget().x(),w.parentWidget().width()) for w in page.week.columns]
    assert page.week_detail.document.width()<=860 and page.week_detail.height()<=300
    assert page.store.connection.total_changes==before


def test_two_line_display_preserves_full_literal_title_and_body(page,qapp):
    title='긴 일정 제목을 임의로 줄이지 않습니다 <b>원문</b> '*30;body='원문 <img src="file:///does-not-exist">\n'*100
    series=page.store.add(Event(title,'2026-11-15',body));page.refresh();settle(qapp)
    item=next(page.day_list.item(i) for i in range(page.day_list.count()) if page.day_list.item(i).data(Qt.ItemDataRole.UserRole).series==series)
    page.day_list.setCurrentItem(item);settle(qapp)
    font=QFont('Malgun Gothic');font.setPixelSize(14)
    lines=OccurrenceDelegate.title_lines(title,font,page.day_list.viewport().width()-48,2)
    assert len(lines)==2 and lines[-1].endswith('…')
    assert title in item.toolTip() and title in page.details.toPlainText() and body in page.details.toPlainText()
    assert page.selected.event.title==title and page.selected.event.details==body


def test_failed_write_keeps_selection_scroll_and_not_success(page,qapp,monkeypatch):
    listing=page.day_list;listing.setCurrentRow(0);bar=listing.verticalScrollBar();bar.setValue(bar.maximum()//2);settle(qapp)
    original=page.selected;position=bar.value()
    def fail(*_):raise CalendarError('합성 저장 실패')
    monkeypatch.setattr(page.store,'set_done',fail);page.complete(original,True);settle(qapp)
    assert page.selected==original and bar.value()==position and '실패' in page.status.text()
    assert page.status.property('failed') and not page.store.occurrences(original.date,original.date)[0].done


def test_date_read_failure_restores_previous_date_selection(page,qapp,monkeypatch):
    page.day_list.setCurrentRow(0);selected=page.selected
    def fail(*_):raise CalendarError('합성 조회 실패')
    monkeypatch.setattr(page.store,'occurrences',fail);page.date.setDate(QDate(2026,11,16));settle(qapp)
    assert page.date.date()==QDate(2026,11,15) and page.selected==selected and '실패' in page.status.text()


def test_view_switch_keeps_possible_selection_and_queued_scroll_cannot_override_date(page,qapp):
    page.day_list.setCurrentRow(3);selected=page.selected.key
    page.day_list.verticalScrollBar().setValue(80);settle(qapp)
    for mode in (0,1,2):page.mode.setCurrentIndex(mode);settle(qapp)
    assert page.selected.key==selected and page.day_list.verticalScrollBar().value()==80
    page.complete(page.selected,True);page.date.setDate(QDate(2026,11,16));settle(qapp)
    assert page.day_list.verticalScrollBar().value()==0 and page.selected is None


def test_completed_removed_history_is_readonly_but_can_be_reopened(page,qapp):
    page.day_list.setCurrentRow(0);old=page.selected;page.store.set_done(old,True)
    old=next(r for r in page.store.occurrences(old.date,old.date) if r.key==old.key)
    stamp=old.completed_at;page.store.remove(old,scope='following');page.refresh();settle(qapp)
    assert page.selected.archived and page.selected.completed_at==stamp
    assert not page.edit_button.isEnabled() and not page.delete_button.isEnabled()
    page.complete(page.selected,False);settle(qapp)
    assert page.selected is None


def test_selection_syncs_keyboard_current_row_after_editor_result_and_modal_return(page,qapp):
    target=page.day_list.item(20).data(Qt.ItemDataRole.UserRole)
    page.choose(target);settle(qapp)
    assert page.day_list.currentItem().data(Qt.ItemDataRole.UserRole).key==target.key
    page.choose(None);settle(qapp)
    assert page.day_list.currentItem() is None


def test_native_delete_modal_does_not_implicitly_select_first_remaining_row(page,qapp):
    page.choose(page.day_list.item(20).data(Qt.ItemDataRole.UserRole));page.day_list.setFocus();settle(qapp)
    def confirm():
        box=QApplication.activeModalWidget()
        next(b for b in box.buttons() if box.buttonRole(b)==QMessageBox.ButtonRole.AcceptRole).click()
    QTimer.singleShot(40,confirm);page.delete_button.click();settle(qapp)
    assert page.selected is None and page.day_list.currentItem() is None and not page.edit_button.isEnabled()


def test_qa_exit_waits_for_backup_capture_without_bypassing_guard(qapp):
    from types import SimpleNamespace
    from work_calendar.probe import finish_verification
    backup=SimpleNamespace(capture_dialog=object());calls=[]
    composition=SimpleNamespace(backups=backup,request_exit=lambda:calls.append(backup.capture_dialog is None))
    QTimer.singleShot(30,lambda:setattr(backup,'capture_dialog',None))
    report={'errors':[]};finish_verification(qapp,composition,report)
    assert calls==[True] and not report['errors']


def test_qa_exit_timeout_remains_failure_and_only_cleans_owned_worker(qapp):
    from types import SimpleNamespace
    from work_calendar.probe import finish_verification
    calls=[];backup=SimpleNamespace(capture_dialog=object())
    def shutdown():calls.append('shutdown');backup.capture_dialog=None
    backup.shutdown=shutdown
    composition=SimpleNamespace(backups=backup,request_exit=lambda:calls.append('exit'))
    report={'errors':[]};finish_verification(qapp,composition,report,timeout=0)
    assert calls==['shutdown','exit'] and len(report['errors'])==1
