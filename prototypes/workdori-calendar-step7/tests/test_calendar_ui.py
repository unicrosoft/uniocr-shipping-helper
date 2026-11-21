from pathlib import Path
from dataclasses import asdict
from copy import deepcopy
from datetime import date
import json,re,hashlib
import pytest
from PySide6.QtCore import Qt,QDate,QEvent,QCoreApplication
from PySide6.QtGui import QPalette
from PySide6.QtWidgets import QPushButton,QLabel
from PySide6.QtTest import QTest
from calendar_ui.views import MonthCell


def contract():return json.loads((Path(__file__).parent/'fixtures/original-contract.json').read_text(encoding='utf-8'))
def agenda_values(listing):return [listing.item(i).text() for i in range(listing.count())]
def finish_editor(view,qapp):view.editor.buttons['save'].click();qapp.processEvents()


@pytest.mark.parametrize('code',['N12','N13','N14'])
def test_original_three_screen_actions_and_values(page,qapp,code):
    view,ports=page;assert view.show_screen(code);qapp.processEvents();old=contract()[code]
    nav={'홈','출고','문서 인식','파레트','마감·정산','일정·업무','기준정보','설정'}
    expected=[s for s in old['buttons'] if s not in nav and not s.split('\n')[0].isdigit()]
    actual=[b.text() for b in view.findChildren(QPushButton) if b.isVisibleTo(view) and not isinstance(b,MonthCell)]
    assert actual==expected and view.date.date().toString('yyyy-MM-dd')==old['date']
    if code=='N12':assert [t.title for t in ports.tasks()]==old['tasks']
    elif code=='N13':
        assert [view.week.table.horizontalHeaderItem(c).text() for c in range(3)]==old['headers']
        assert [[view.week.table.item(r,c).text() for c in range(3)] for r in range(7)]==old['rows']
        assert agenda_values(view.week.listing)==old['agenda']
    else:
        assert agenda_values(view.day.listing)==old['agenda'] and view.day.detail.toPlainText()==old['detail']


def test_month_ratio_grid_full_titles_and_click_to_day(page,qapp):
    view,ports=page;assert abs(view.calendar_region.width()/view.todo_region.width()-2)<.02
    assert view.month.grid.horizontalSpacing()==12 and view.month.grid.verticalSpacing()==8
    assert len(view.month.cells)==42
    cell=next(c for c in view.month.cells if c.day==date(2026,11,19))
    assert all(e.title in cell.toolTip() for e in ports.events() if e.day=='2026-11-19')
    target=next(c for c in view.month.cells if c.day==date(2026,11,17));target.click();qapp.processEvents()
    assert view.current_code=='N14' and view.date.date()==QDate(2026,11,17)
    assert len(view.day.rows)==1 and view.day.rows[0].done


def test_month_movement_and_leap_day_do_not_generate_recurring_events(page,qapp):
    view,ports=page;before=ports.events();view.month.shift.emit(1);qapp.processEvents()
    assert view.date.date()==QDate(2026,12,19) and view.day.rows==()
    view.date.setDate(QDate(2028,2,29));qapp.processEvents()
    assert any(c.day==date(2028,2,29) for c in view.month.cells) and ports.events()==before
    view.today.click();assert view.date.date()==QDate(2026,11,19)


def test_week_dense_scene_has_seven_rows_and_twenty_independent_items(page,qapp):
    view,ports=page;view.show_screen('N13');view.week.scene.setCurrentIndex(1);qapp.processEvents()
    assert view.week.table.rowCount()==7 and view.week.table.columnCount()==3
    assert view.week.table.item(3,2).text()=='20건' and view.week.listing.count()==20
    view.week.listing.setCurrentRow(19);assert ports.events('dense')[19].body in view.week.detail.toPlainText()
    assert view.week.listing.item(19).toolTip()==ports.events('dense')[19].title
    view.week.select_day(date(2026,11,18));assert view.week.listing.count()==0
    view.date.setDate(QDate(2026,11,20));assert view.week.day==date(2026,11,20)


def test_day_selection_and_explicit_completion_are_separate(page,qapp):
    view,ports=page;view.show_screen('N14');before=ports.events();view.day.listing.setCurrentRow(1)
    chosen=view.day.selected();assert ports.events()==before and chosen.title in view.day.detail.toPlainText()
    view.day.complete.click();qapp.processEvents();after=ports.events()
    assert view.day.selected().key==chosen.key and view.day.selected().done
    assert all(asdict(a)=={**asdict(b),'done':True} if b.key==chosen.key else a==b for a,b in zip(after,before))
    view.day.complete.click();assert ports.events()==before


def test_edit_only_title_body_preserves_date_repeat_time_completion(page,qapp):
    view,ports=page;view.show_screen('N14');event=view.day.selected();before=ports.events();view.day.edit.click();d=view.editor
    old=contract()['editor'];assert d.message.text()==old['body'] and [(k,b.text()) for k,b in d.buttons.items()]==[tuple(x) for x in old['actions']]
    d.title_input.setText('수정한 합성 제목');d.body_input.setPlainText(' 원문 첫 줄\n두 번째 줄 ');finish_editor(view,qapp)
    changed=next(e for e in ports.events() if e.key==event.key)
    assert asdict(changed)=={**asdict(event),'title':'수정한 합성 제목','body':' 원문 첫 줄\n두 번째 줄 '}
    assert [e for e in ports.events() if e.key!=event.key]==[e for e in before if e.key!=event.key]
    view.day.edit.click();assert view.editor.body_input.toPlainText()==changed.body


def test_new_event_requires_title_and_explicit_save(page,qapp):
    view,ports=page;before=ports.events();view.new.click();assert not view.editor.buttons['save'].isEnabled()
    view.editor.reject();qapp.processEvents();assert view.editor is None and ports.events()==before
    view.new.click();view.editor.title_input.setText('신규 합성 일정');view.editor.body_input.setPlainText('긴 본문\n'*40);finish_editor(view,qapp)
    assert len(ports.events())==len(before)+1 and ports.events()[:-1]==before
    last=ports.events()[-1];assert last.day=='2026-11-19' and last.time=='시간 미정' and last.repeat=='반복 없음 · 합성 시연' and not last.done


@pytest.mark.parametrize('close_kind,guard_kind',[('cancel','continue'),('x','x'),('escape','escape')])
def test_event_unsaved_close_paths_keep_input_and_original_actions(page,qapp,close_kind,guard_kind):
    view,ports=page;before=ports.events();view.edit_event(before[0]);d=view.editor
    d.title_input.setText('보호할 제목');d.body_input.setPlainText('첫 줄\n둘째 줄')
    if close_kind=='cancel':d.buttons['cancel'].click()
    elif close_kind=='x':d.findChild(QPushButton,'closeDialog').click()
    else:QTest.keyClick(d,Qt.Key.Key_Escape)
    qapp.processEvents();g=d.guard;old=contract()['unsaved']
    assert g.windowTitle()==old['title'] and g.message.text()==old['body']
    assert [(k,b.text()) for k,b in g.buttons.items()]==[tuple(x) for x in old['actions']]
    if guard_kind=='continue':g.buttons['continue'].click()
    elif guard_kind=='x':g.close()
    else:QTest.keyClick(g,Qt.Key.Key_Escape)
    qapp.processEvents();assert view.editor is d and d.dirty and d.guard is None
    assert d.title_input.text()=='보호할 제목' and d.body_input.toPlainText()=='첫 줄\n둘째 줄' and ports.events()==before


def test_invalid_guard_save_disabled_and_restoring_input_is_clean(page,qapp):
    view,ports=page;event=ports.events()[0];view.edit_event(event);d=view.editor
    d.title_input.clear();d.reject();assert not d.guard.buttons['save'].isEnabled()
    d.guard.buttons['continue'].click();qapp.processEvents();d.title_input.setText(event.title);d.reject();qapp.processEvents()
    assert view.editor is None and ports.events()[0]==event


def test_event_save_failure_preserves_editor_and_deferred_close(page,qapp,monkeypatch):
    view,ports=page;before=ports.events();view.edit_event(before[0]);d=view.editor;d.body_input.setPlainText('실패 후 보존')
    after=[];saved=ports.save_event
    def fail(*_):raise OSError('Synthetic save failure')
    monkeypatch.setattr(ports,'save_event',fail);d.request_close(lambda:after.append(True));d.guard.buttons['save'].click();qapp.processEvents()
    assert view.editor is d and d.error.isVisible() and '입력 내용을 유지' in d.error.text()
    assert d.body_input.toPlainText()=='실패 후 보존' and ports.events()==before and after==[]
    monkeypatch.setattr(ports,'save_event',saved);finish_editor(view,qapp)
    assert view.editor is None and ports.events()[0].body=='실패 후 보존' and after==[]


def test_calendar_date_and_view_changes_cannot_abandon_open_editor(page,qapp):
    view,_=page;view.show_screen('N14');view.day.edit.click();d=view.editor;d.body_input.setPlainText('편집 중')
    view.date.setDate(QDate(2027,1,1));assert view.date.date()==QDate(2026,11,19)
    assert not view.show_screen('N12') and view.current_code=='N14'
    view.tabs.setCurrentIndex(0);assert view.tabs.currentIndex()==2 and view.editor is d


def test_delete_confirmation_only_removes_selected_synthetic_row(page,qapp):
    view,ports=page;view.show_screen('N14');before=ports.events();event=view.day.selected();view.day.delete.click()
    assert '반복 일정 수정 범위는 연결하지 않았습니다.' in view.dialog.message.text()
    view.dialog.buttons['cancel'].click();qapp.processEvents();assert ports.events()==before
    view.day.delete.click();view.dialog.buttons['confirm'].click();qapp.processEvents()
    assert ports.events()==tuple(e for e in before if e.key!=event.key)
    assert view.day.selected() is not None and view.day.selected().key!=event.key


def test_dense_event_edit_does_not_change_normal_scene(page,qapp):
    view,ports=page;before=ports.events();view.show_screen('N13');view.week.scene.setCurrentIndex(1)
    event=view.week.selected();view.week.edit.click();view.editor.title_input.setText('밀집 시연 수정');finish_editor(view,qapp)
    assert ports.events()==before and next(e for e in ports.events('dense') if e.key==event.key).title=='밀집 시연 수정'


def test_task_quick_add_empty_enter_completion_and_failure_restore(page,qapp,monkeypatch):
    view,ports=page;before=ports.tasks();view.todo.add.click();assert ports.tasks()==before
    assert '할 일을 입력' in view.todo.notice.text()
    view.todo.input.setText('추가할 합성 할 일');QTest.keyClick(view.todo.input,Qt.Key.Key_Return);qapp.processEvents()
    assert len(ports.tasks())==4 and view.todo.input.text()==''
    card=view.todo.cards[ports.tasks()[-1].key];card.check.click();assert ports.tasks()[-1].done
    def fail(*_):raise OSError('Synthetic write failure')
    monkeypatch.setattr(ports,'set_task_done',fail);card.check.click()
    assert card.check.isChecked() and ports.tasks()[-1].done
    monkeypatch.setattr(ports,'save_task',fail);view.todo.input.setText('실패 후 입력');view.todo.add.click()
    assert view.todo.input.text()=='실패 후 입력' and len(ports.tasks())==4


def test_task_more_menu_edit_cancel_delete_and_quick_input_protection(page,qapp):
    view,ports=page;view.todo.input.setText('아직 추가하지 않은 입력');first,second=ports.tasks()[:2]
    view.todo.cards[first.key].more.click();qapp.processEvents();assert view.todo.cards[first.key].menu.isVisible()
    view.todo.cards[second.key].more.click();assert not view.todo.cards[first.key].menu.isVisible()
    view.todo.cards[second.key].edit.click();view.task_edit.setText('취소할 수정');view.dialog.buttons['cancel'].click();qapp.processEvents()
    assert ports.tasks()[1]==second and view.todo.input.text()=='아직 추가하지 않은 입력'
    view.todo.cards[second.key].more.click();view.todo.cards[second.key].delete.click();view.dialog.buttons['cancel'].click();qapp.processEvents()
    assert len(ports.tasks())==3
    view.todo.cards[second.key].more.click();view.todo.cards[second.key].delete.click();view.dialog.buttons['confirm'].click();qapp.processEvents()
    assert ports.tasks()==(first,ports.tasks()[-1]) and view.todo.input.text()=='아직 추가하지 않은 입력'


def test_task_edit_failure_keeps_dialog_input_and_retry(page,qapp,monkeypatch):
    view,ports=page;task=ports.tasks()[0];view.edit_task(task);d=view.dialog;view.task_edit.setText('보존할 수정');save=ports.save_task
    def fail(*_):raise OSError('Synthetic task save failure')
    monkeypatch.setattr(ports,'save_task',fail);d.buttons['save'].click();qapp.processEvents()
    assert view.dialog is d and view.task_edit.text()=='보존할 수정' and ports.tasks()[0]==task
    monkeypatch.setattr(ports,'save_task',save);d.buttons['save'].click();qapp.processEvents()
    assert view.dialog is None and ports.tasks()[0].title=='보존할 수정'


def test_repeated_refresh_deletes_old_cells_and_preserves_memory_values(page,qapp):
    view,ports=page;before=ports.events()
    for _ in range(6):view.refresh();qapp.processEvents()
    QCoreApplication.sendPostedEvents(None,QEvent.Type.DeferredDelete)
    assert len(view.month.findChildren(MonthCell))==42 and ports.events()==before


def test_long_body_and_no_event_actions_remain_accessible(page,qapp):
    view,_=page;view.show_screen('N14');qapp.processEvents()
    assert view.day.detail.verticalScrollBar().maximum()>0
    for control in (view.day.complete,view.day.edit,view.day.delete):assert control.isVisible() and control.height()>=48
    view.date.setDate(QDate(2026,11,18));assert view.day.rows==()
    assert '선택한 날짜에 일정이 없습니다.' in view.day.detail.toPlainText()
    assert not any(b.isEnabled() for b in (view.day.complete,view.day.edit,view.day.delete))


def test_window_close_guard_and_explicit_save_then_close(qapp):
    from app import PreviewWindow
    w=PreviewWindow();w.show();qapp.processEvents();v=w.page;event=w.ports.events()[0]
    try:
        v.edit_event(event);v.editor.body_input.setPlainText('창 종료 전 보존');w.close();assert w.isVisible() and v.editor.guard is not None
        v.editor.guard.buttons['continue'].click();qapp.processEvents();assert v.editor.body_input.toPlainText()=='창 종료 전 보존'
        w.close();v.editor.guard.buttons['save'].click();qapp.processEvents()
        assert not w.isVisible() and w.ports.events()[0].body=='창 종료 전 보존'
    finally:
        if v.editor is not None:v.editor.initial_body=v.editor.body_input.toPlainText();v.editor.initial_title=v.editor.title_input.text();v.editor.reject()
        w.hide();w.deleteLater();qapp.processEvents()


def test_ui_isolated_palette_assets_and_new_instance_reset(qapp):
    from memory_demo import MemoryCalendarPorts
    from calendar_ui import CalendarWorkspace
    palette=QPalette(qapp.palette());font=qapp.font().toString();ports=MemoryCalendarPorts();v=CalendarWorkspace(ports)
    try:
        ports.save_event(None,'2026-11-19','새 시연','','normal');assert len(MemoryCalendarPorts().events())==5
        assert qapp.palette()==palette and qapp.font().toString()==font
        assets=Path(__file__).parents[1]/'calendar_ui/assets';origin=json.loads((assets/'ORIGIN.json').read_text(encoding='utf-8'))
        assert origin['version']=='1.75.0'
        assert hashlib.sha256((assets/'ellipsis.svg').read_bytes()).hexdigest()==origin['files']['icons/ellipsis.svg']
        assert hashlib.sha256((assets/'LICENSE-Lucide.txt').read_bytes()).hexdigest()==origin['files']['LICENSE-Lucide.txt']
    finally:v.deleteLater();qapp.processEvents()


def test_month_cell_content_height_survives_common_button_style(page,qapp):
    view,ports=page
    for i in range(4):ports.save_event(None,'2026-11-19',f'추가 합성 일정 {i}','','normal')
    view.refresh();qapp.processEvents()
    target=next(c for c in view.month.cells if c.day==date(2026,11,19))
    assert '+4건' in target.text() and target.height()>=112
    assert target.height()>=target.fontMetrics().lineSpacing()*4+16
    assert view.month.area.verticalScrollBar().maximum()>0
    view.date.setDate(QDate(2027,2,1));qapp.processEvents()
    assert len(view.month.cells)==28
    assert view.month.grid.rowMinimumHeight(5)==0 and view.month.grid.rowMinimumHeight(6)==0


def test_week_range_label_has_full_single_line_width(page,qapp):
    view,_=page;view.show_screen('N13');qapp.processEvents();heading=view.week.heading
    assert not heading.wordWrap()
    assert heading.width()>=heading.fontMetrics().horizontalAdvance(heading.text())
