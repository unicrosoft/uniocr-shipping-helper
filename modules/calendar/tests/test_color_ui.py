from dataclasses import replace
import pytest
import _uni_ui_library
from PySide6.QtCore import QDate,Qt,QPoint,QRect
from PySide6.QtGui import QColor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from uni_ui.workspace import THEMES
from work_calendar.store import CalendarStore
from work_calendar.rules import Event
from work_calendar.page import CalendarPage
from work_calendar.editor import EventEditor
from work_calendar.colors import COLORS,TITLE_INK

@pytest.fixture(scope='session')
def qapp():
    app=QApplication.instance() or QApplication([]);app.setQuitOnLastWindowClosed(False);return app

@pytest.mark.parametrize('theme',['dark','light'])
def test_real_picker_saves_color_preserves_failure_and_dirty_input(qapp,tmp_path,monkeypatch,theme):
    s=CalendarStore(tmp_path/'calendar.db');p=CalendarPage(s);p.apply_workspace_theme(THEMES[theme]);p.show()
    e=EventEditor(s,'2026-11-15',p);e.show();qapp.processEvents()
    try:
        assert e.colors.key=='blue' and len(e.colors.buttons)==7 and not e.dirty()
        e.title.setText('색상 <b>원문</b>');e.kind.setCurrentIndex(e.kind.findData('monthly'));e.colors.buttons['yellow'].click()
        assert e.dirty() and e.colors.preview.text()=='색상 <b>원문</b>'
        e.save();assert e.saved
        item=s.occurrences('2026-11-15','2026-11-15')[0];assert item.event.color_key=='yellow'
        edit=EventEditor(s,'2026-11-15',p,item=item);edit.show();qapp.processEvents()
        assert not edit.dirty() and edit.colors.buttons['yellow'].isChecked()
        edit.colors.buttons['green'].click();assert edit.dirty()
        import work_calendar.editor as module
        monkeypatch.setattr(module,'ask',lambda *_:False);edit.reject();assert edit.isVisible() and edit.colors.key=='green'
        from work_calendar.rules import CalendarError
        monkeypatch.setattr(s,'change',lambda *a,**k:(_ for _ in ()).throw(CalendarError('합성 저장 실패')))
        edit.save();assert not edit.saved and edit.colors.key=='green' and edit.title.text()=='색상 <b>원문</b>'
        edit.resize(440,380);qapp.processEvents();assert edit.rect().contains(QRect(edit.save_button.mapTo(edit,QPoint()),edit.save_button.size()))
        edit.done(0);edit.deleteLater()
    finally:e.done(0);p.hide();p.deleteLater();s.close();qapp.processEvents()

@pytest.mark.parametrize('theme',['dark','light'])
def test_color_background_done_selection_and_all_views_use_real_event(qapp,tmp_path,theme):
    s=CalendarStore(tmp_path/'calendar.db');s.add(Event('표시 보존','2026-11-15','긴 본문\n'*20,color_key='orange'));row=s.occurrences('2026-11-15','2026-11-15')[0];s.set_done(row,True)
    p=CalendarPage(s);p.apply_workspace_theme(THEMES[theme]);p.resize(1300,850);p.date.setDate(QDate(2026,11,15));p.show();qapp.processEvents()
    try:
        for mode in (0,1,2):
            p.mode.setCurrentIndex(mode);qapp.processEvents();row=s.occurrences('2026-11-15','2026-11-15')[0];p.choose(row);qapp.processEvents()
            assert row.done and row.event.color_key=='orange'
            doc=p.details.document();cursor=__import__('PySide6.QtGui',fromlist=['QTextCursor']).QTextCursor(doc);cursor.setPosition(1)
            assert cursor.charFormat().background().color()==QColor(COLORS['orange'])
            assert cursor.charFormat().foreground().color()==QColor(TITLE_INK)
            assert '표시 보존' in p.details.toPlainText() and '긴 본문' in p.details.toPlainText()
        assert len(p.week.columns)==7
        listing=p.day_list;rect=listing.visualItemRect(listing.item(0));before=s.connection.total_changes
        QTest.mouseClick(listing.viewport(),Qt.MouseButton.LeftButton,pos=QPoint(rect.x()+60,rect.center().y()));qapp.processEvents()
        assert s.connection.total_changes==before and p.selected.done
    finally:p.hide();p.deleteLater();qapp.processEvents();s.close()
