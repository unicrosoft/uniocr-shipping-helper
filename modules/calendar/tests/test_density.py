"""Approved short-height layout with real synthetic SQLite persistence."""
import pytest
from PySide6.QtCore import QDate, QPoint, QRect, Qt, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox
import _uni_ui_library
from uni_ui.workspace import THEMES
from work_calendar.page import CalendarPage
from work_calendar.editor import EventEditor
from work_calendar.rules import Event, CalendarError
from work_calendar.store import CalendarStore
from work_calendar.layout_verification import stable_assessment


@pytest.fixture(scope='session')
def qapp():
    app=QApplication.instance() or QApplication([])
    app.setQuitOnLastWindowClosed(False)
    return app


def settle(app):
    for _ in range(4): app.processEvents(); QTest.qWait(15)


@pytest.fixture
def page(qapp,tmp_path):
    store=CalendarStore(tmp_path/'synthetic.sqlite3')
    for n in range(30): store.add(Event(f'일정 {n:02}','2026-11-15','원문 <b>그대로</b>\n'*60,kind='daily'))
    p=CalendarPage(store); p.date.setDate(QDate(2026,11,15)); p.resize(1500,480); p.show(); settle(qapp)
    p.seed_ratios(); settle(qapp)
    yield p
    p.hide(); p.deleteLater(); settle(qapp); store.close()


@pytest.mark.parametrize('theme',['dark','light'])
def test_short_layout_keeps_original_ratio_and_accessible_controls(page,qapp,theme):
    page.apply_workspace_theme(THEMES[theme]); settle(qapp); page.seed_ratios(); settle(qapp)
    result=stable_assessment(page)
    assert page.density.compact and result['findings'][1]['status']=='pass'
    assert not any(f['status']=='fail' for f in result['findings'])
    assert result['metrics']['complete_visible_rows']>=3
    for w in (page.date,page.previous,page.next,page.today,page.mode,page.new_button,page.density.info):
        assert w.isVisibleTo(page) and page.rect().contains(QRect(w.mapTo(page,QPoint()),w.size()))
    assert page.month_list.itemDelegate().HEIGHT==46
    page.month_list.setCurrentRow(0); settle(qapp)
    assert '원문 <b>그대로</b>' in page.details.toPlainText()
    assert page.edit_button.isVisibleTo(page) and page.delete_button.isVisibleTo(page)


def test_density_resize_preserves_widgets_selection_focus_and_legal_user_ratio(page,qapp):
    page.month_list.setCurrentRow(0); selected=page.selected.key
    page.month_side.setSizes([400,600]); settle(qapp)
    ratio=page.month_side.sizes()[0]/sum(page.month_side.sizes())
    date_widget=page.date; page.date.setFocus(); writes=page.store.connection.total_changes
    for height in (950,480,950,480):
        page.resize(1500,height); settle(qapp)
        assert page.density.compact==(height<620) and page.selected.key==selected and page.date is date_widget
        assert abs(page.month_side.sizes()[0]/sum(page.month_side.sizes())-ratio)<.03
    assert page.store.connection.total_changes==writes and page.date.hasFocus()


def test_small_width_keeps_existing_horizontal_panes_and_empty_notice(page,qapp):
    page.resize(640,480); settle(qapp)
    assert page.month_side.orientation()==Qt.Orientation.Horizontal
    assert page.density.compact and page.density.caption.isVisibleTo(page)
    page.date.setDate(QDate(2020,2,29)); settle(qapp)
    assert page.empty.isVisibleTo(page) and '등록된 일정이 없습니다' in page.empty.text()
    assert not page.edit_button.isEnabled() and not page.delete_button.isEnabled()
    assert stable_assessment(page)['findings'][1]['status']=='not_applicable'


def test_inactive_week_detail_does_not_enlarge_a_small_month_window(page,qapp):
    page.resize(1500,950); settle(qapp)
    page.resize(640,480); settle(qapp)
    assert page.size().width()==640 and page.size().height()==480
    assert page.density.compact


@pytest.mark.parametrize('empty',[False,True])
def test_extreme_height_keeps_legal_pane_minimum_and_reports_constraint(page,qapp,empty):
    if empty:page.date.setDate(QDate(2020,2,29))
    page.resize(1500,300); settle(qapp); page.seed_ratios(); settle(qapp)
    result=stable_assessment(page)
    assert result['findings'][1]['status']=='space_constraint'
    assert not any(f['status']=='fail' for f in result['findings'])


def test_failed_completion_remains_visible_and_guide_preserves_full_reason(page,qapp,monkeypatch):
    page.month_list.setCurrentRow(0); original=page.selected
    def fail(*_): raise CalendarError('합성 저장 실패 · 상태와 원문은 그대로입니다.\n세부 사유를 생략하지 않습니다.')
    monkeypatch.setattr(page.store,'set_done',fail); page.complete(original,True); settle(qapp)
    assert page.density.status.isVisibleTo(page) and page.density.status.property('failed')
    assert page.density.status.text()==page.status.text() and page.density.info.text()=='오류 안내'
    seen=[]
    def close():
        dialog=QApplication.activeModalWidget()
        seen.append(isinstance(dialog,QMessageBox) and page.status.text() in dialog.text() and page.empty.text() in dialog.text())
        dialog.reject()
    QTimer.singleShot(40,close); page.density.info.click()
    assert seen==[True] and not page.store.occurrences(original.date,original.date)[0].done
    page.message('명시적 상태 안내'); assert page.density.status.text()=='명시적 상태 안내'


def test_unsaved_real_editor_survives_parent_layout_theme_and_failed_save(page,qapp,monkeypatch):
    editor=EventEditor(page.store,'2026-11-15',page)
    editor.title.setText('저장 전 제목'); editor.details.setPlainText('미저장 원문\n그대로')
    editor.show(); settle(qapp)
    page.resize(640,480); page.apply_workspace_theme(THEMES['light']); settle(qapp)
    assert editor.title.text()=='저장 전 제목' and editor.details.toPlainText()=='미저장 원문\n그대로'
    def fail(*_): raise CalendarError('합성 저장 실패')
    monkeypatch.setattr(page.store,'add',fail); editor.save()
    assert not editor.saved and editor.dirty() and '실패' in editor.status.text()
    monkeypatch.setattr('work_calendar.editor.ask',lambda *_:False); editor.reject()
    assert editor.isVisible() and editor.dirty()
    monkeypatch.setattr('work_calendar.editor.ask',lambda *_:True); editor.reject(); editor.deleteLater()


def test_completion_in_short_layout_persists_and_reopens_without_other_occurrences(page,qapp):
    page.month_list.setCurrentRow(0); row=page.selected
    page.complete(row,True); settle(qapp)
    reopened=CalendarStore(page.store.path)
    try:
        saved=next(r for r in reopened.occurrences(row.date,row.date) if r.key==row.key)
        assert saved.done and saved.completed_at
        assert not next(r for r in reopened.occurrences('2026-11-16','2026-11-16') if r.series==row.series).done
    finally: reopened.close()
    page.complete(page.selected,False); settle(qapp)
    reopened=CalendarStore(page.store.path)
    try:
        assert not next(r for r in reopened.occurrences(row.date,row.date) if r.key==row.key).done
    finally: reopened.close()


def test_theme_and_view_cycles_keep_density_and_seven_week_columns(page,qapp):
    page.month_list.setCurrentRow(0); selected=page.selected.key
    writes=page.store.connection.total_changes
    for theme in ('light','dark'):
        page.apply_workspace_theme(THEMES[theme]); settle(qapp)
        for mode in (1,2,0):
            page.mode.setCurrentIndex(mode); settle(qapp)
            assert page.density.compact and page.selected.key==selected
            assert page.edit_button.isVisibleTo(page) and page.delete_button.isVisibleTo(page)
        assert len(page.week.columns)==7 and len({w.parentWidget().y() for w in page.week.columns})==1
    assert page.store.connection.total_changes==writes
