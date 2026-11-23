import pytest
from PySide6.QtCore import QDate,Qt
from PySide6.QtGui import QKeySequence
from work_calendar.rules import Event


def test_calendar_lazy_single_tab_completion_theme_and_old_data_unchanged(assembled,qapp):
    m=assembled();h=m.host
    assert m.calendar is None and not m.calendar_path.exists()
    assert [s.key for s in h.menu.specs]==['home','shipping','ocr','journal','calendar','reference','pallets','sales']
    assert h.menu.select('journal')
    m.journal_store.add_todo('기존 합성 할 일');m.journal_store.add_entry('2020-02-29','이전 기록')
    shipping=m.store.connection.serialize();journal=m.journal_store.connection.serialize()
    assert h.menu.select('calendar');page=m.calendar
    assert page.property('commonCalendarDesign') and page.new_button.font().pixelSize()==18
    page.store.add(Event('정기 점검','2026-01-15',kind='monthly'));page.date.setDate(QDate(2026,11,15));page.mode.setCurrentIndex(2)
    page.day_list.item(0).setCheckState(Qt.CheckState.Checked)
    completed=page.store.occurrences('2026-11-15','2026-11-15')[0].completed_at
    for key in ('shipping','ocr','home','journal','reference','calendar'):assert h.menu.select(key)
    h.theme_choice.setCurrentIndex(1);qapp.processEvents()
    assert m.calendar is page and page.theme.name=='light' and page.date.date()==QDate(2026,11,15)
    assert completed==page.store.occurrences('2026-11-15','2026-11-15')[0].completed_at
    assert m.store.connection.serialize()==shipping and m.journal_store.connection.serialize()==journal
    assert m.store.connection.execute('PRAGMA user_version').fetchone()[0]==13
    assert m.journal_store.connection.execute('PRAGMA user_version').fetchone()[0]==1
    assert sum(s.key=='calendar' for s in h.menu.specs)==1
    assert h.shortcuts[4].key()==QKeySequence('Ctrl+5')
    assert h.shortcuts[5].key()==QKeySequence('Ctrl+6')


def test_calendar_failure_does_not_replace_current_module_and_retry_works(assembled,tmp_path):
    m=assembled();blocked=tmp_path/'blocked';blocked.write_text('합성 파일',encoding='utf8');m.calendar_path=blocked/'calendar.sqlite3'
    before=m.host.menu.current_key
    assert not m.host.menu.select('calendar')
    assert m.host.menu.current_key==before and m.calendar is None and m.calendar_store is None
    m.calendar_path=tmp_path/'valid-calendar.sqlite3';assert m.host.menu.select('calendar')


def test_calendar_open_editor_blocks_module_exit_without_stopping_ocr(assembled,monkeypatch):
    from work_calendar.editor import EventEditor
    m=assembled();assert m.host.menu.select('calendar');page=m.calendar
    editor=EventEditor(page.store,'2026-11-15',page);page.editor=editor;editor.title.setText('미저장 일정')
    try:
        assert not m.host.menu.select('shipping')
        monkeypatch.setattr('work_calendar.page.ask',lambda *_:False)
        assert not m.prepare_exit() and m.ocr.thread.isRunning()
        assert editor.title.text()=='미저장 일정'
    finally:page.editor=None;editor.done(0);editor.deleteLater()


@pytest.mark.parametrize('mode',['ocr','shipping'])
def test_standalone_modes_do_not_open_calendar(assembled,mode):
    m=assembled(mode)
    assert m.calendar is None and m.calendar_store is None and not m.calendar_path.exists()


def test_calendar_close_reopen_preserves_series_and_states(assembled):
    from work_calendar.store import CalendarStore
    m=assembled();m.host.menu.select('calendar');s=m.calendar_store
    s.add(Event('반복 원문','2026-01-31','변형하지 않은 내용',kind='monthly'))
    item=s.occurrences('2026-02-28','2026-02-28')[0];s.set_done(item,True)
    before=s.occurrences('2026-02-01','2026-03-31');m.close_calendar()
    reopened=CalendarStore(m.calendar_path)
    try:assert reopened.occurrences('2026-02-01','2026-03-31')==before
    finally:reopened.close()
