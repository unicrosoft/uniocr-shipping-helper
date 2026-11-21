"""Common calendar design over real format-2 storage and occurrence semantics."""
from dataclasses import asdict
import pytest
from PySide6.QtCore import Qt,QDate,QPoint,QRect,QTimer
from PySide6.QtGui import QPalette
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication,QWidget
import _uni_ui_library
from uni_ui.design import Prompt,CalendarPopup
from uni_ui.design.theme import COLORS as C
from uni_ui.pages import Page,PageSpec
from uni_ui.workspace import THEMES
from workdori_app import WorkdoriWindow
from work_calendar.page import CalendarPage
from work_calendar.store import CalendarStore
from work_calendar.rules import Event
from work_calendar.editor import EventEditor
from work_calendar.colors import COLORS,TITLE_INK
from work_calendar.design_views import CommonOccurrenceDelegate


@pytest.fixture
def calendar(tmp_path):
    app=QApplication.instance() or QApplication([]);app.setQuitOnLastWindowClosed(False)
    store=CalendarStore(tmp_path/'synthetic-common.sqlite3');page=CalendarPage(store)
    page.date.setDate(QDate(2026,11,15));page.apply_common_design()
    host=WorkdoriWindow((PageSpec('calendar','달력',lambda:Page(page,page.may_leave)),))
    host.theme_changed.connect(page.apply_workspace_theme);host.menu.select('calendar');host.resize(1500,900);host.show()
    settle(app)
    yield app,host,page
    if page.editor is not None:page.editor.done(0);page.editor.deleteLater();page.editor=None
    host.hide();host.deleteLater();settle(app);store.close()


def settle(app):
    for _ in range(3):app.processEvents();QTest.qWait(15)


def fill(page,count=24):
    for i in range(count):page.store.add(Event(f'  합성 일정 {i:02} · 매우 긴 제목  ','2026-11-09',
        '원문 <b>그대로</b>\n'*50,kind='daily',color_key=list(COLORS)[i%7]))
    page.refresh()


def answer(app,call,choice):
    timer=QTimer();timer.setInterval(10);seen=[];errors=[]
    def tick():
        d=QApplication.activeModalWidget()
        if not isinstance(d,Prompt):return
        timer.stop();seen.append(d.windowTitle())
        try:
            assert list(d.buttons)==['confirm','cancel']
            assert d.buttons['cancel'].text()=='취소' and d.buttons['cancel'].isDefault()
            assert d.message.font().pixelSize()==20 and d.title_label.font().pixelSize()==24
            assert d.grab().toImage().pixelColor(10,10).name()==C['surface'].lower()
            if choice=='escape':QTest.keyClick(d,Qt.Key.Key_Escape)
            elif choice=='enter':QTest.keyClick(d,Qt.Key.Key_Return)
            elif choice=='close':d.findChild(QWidget,'closeDialog').click()
            else:QTest.mouseClick(d.buttons[choice],Qt.MouseButton.LeftButton)
        except Exception as exc:errors.append(exc);d.reject()
    timer.timeout.connect(tick);timer.start()
    watchdog=QTimer();watchdog.setSingleShot(True)
    def expired():
        errors.append(AssertionError('calendar confirmation did not open'))
        d=QApplication.activeModalWidget()
        if d is not None:d.reject()
    watchdog.timeout.connect(expired);watchdog.start(3000)
    try:value=call()
    finally:timer.stop();watchdog.stop()
    assert seen and not errors,errors
    return value


def test_display_application_keeps_dates_selection_colors_history_and_global_palette(calendar):
    app,host,p=calendar;fill(p);p.mode.setCurrentIndex(2);p.choose(p.rows[0]);settle(app)
    before=p.store.connection.serialize();key=p.selected.key;rows=[asdict(x)for x in p.rows]
    palette=QPalette(app.palette());font=app.font();day=p.date.date();mode=p.mode.currentData()
    listing=p.day_list;listing.verticalScrollBar().setValue(120);position=listing.verticalScrollBar().value()
    for theme in ('dark','light','dark'):p.apply_workspace_theme(THEMES[theme]);settle(app)
    assert p.store.connection.serialize()==before and [asdict(x)for x in p.rows]==rows
    assert p.selected.key==key and p.date.date()==day and p.mode.currentData()==mode
    assert listing is p.day_list and listing.verticalScrollBar().value()==position
    assert app.palette()==palette and app.font()==font
    assert p.date.font().family()=='Pretendard' and p.date.font().pixelSize()==18
    assert isinstance(p.date.calendarWidget(),CalendarPopup)
    assert p.date.displayFormat()=='yyyy-MM-dd'
    assert p.date.minimumDate()==QDate(1,1,1)and p.date.maximumDate()==QDate(9999,12,31)
    assert p.store.connection.execute('PRAGMA user_version').fetchone()[0]==2


@pytest.mark.parametrize('view',[0,1,2])
def test_pastel_colors_full_titles_and_explicit_completion_survive_all_views(calendar,view):
    app,host,p=calendar;fill(p,7);p.mode.setCurrentIndex(view);settle(app)
    listing=p.month_list if view==0 else p.week.columns[6]if view==1 else p.day_list
    if view==1:p.week.ensureWidgetVisible(listing);settle(app)
    assert listing.count()==7
    assert not listing.visibleRegion().isEmpty()
    before=p.store.connection.total_changes
    first=listing.item(0);rect=listing.visualItemRect(first)
    QTest.mouseClick(listing.viewport(),Qt.MouseButton.LeftButton,pos=QPoint(rect.x()+80,rect.center().y()));settle(app)
    assert p.store.connection.total_changes==before and p.selected is not None
    selected=p.selected.key;target=listing.item(1).data(Qt.ItemDataRole.UserRole)
    rect=listing.visualItemRect(listing.item(1));pos=listing.itemDelegate().check_rect(rect).center()
    QTest.mouseClick(listing.viewport(),Qt.MouseButton.LeftButton,pos=pos);settle(app)
    assert p.selected.key==selected
    saved=next(x for x in p.store.occurrences(target.date,target.date)if x.key==target.key)
    assert saved.done and saved.event.color_key==target.event.color_key
    assert p.details.toPlainText().startswith('  합성 일정 00')
    assert '<b>그대로</b>'in p.details.toPlainText()
    reopened=CalendarStore(p.store.path)
    try:assert next(x for x in reopened.occurrences(target.date,target.date)if x.key==target.key).done
    finally:reopened.close()


def test_repeat_color_change_following_preserves_past_completed_occurrence(calendar):
    app,host,p=calendar
    key=p.store.add(Event('월말 원문','2026-01-31','공백  보존',kind='monthly',color_key='yellow'))
    old=p.store.occurrences('2026-02-28','2026-02-28')[0];p.store.set_done(old,True)
    done=p.store.occurrences('2026-02-28','2026-02-28')[0]
    future=p.store.occurrences('2026-12-31','2026-12-31')[0]
    d=EventEditor(p.store,future.date,p,item=future);d.title.setText('변경 후 원문');d.colors.buttons['blue'].click();d.save()
    assert d.saved
    previous=p.store.occurrences('2026-02-28','2026-02-28')[0]
    assert previous.completed_at==done.completed_at and previous.event.color_key=='yellow'and previous.event.title=='월말 원문'
    new=p.store.occurrences('2026-12-31','2026-12-31')[0]
    assert new.series==key and new.event.color_key=='blue'and new.event.title=='변경 후 원문'
    assert p.store.occurrences('2028-02-29','2028-02-29')[0].event.anchor==future.event.anchor
    d.deleteLater()


@pytest.mark.parametrize('choice',['cancel','escape','close','enter'])
def test_editor_cancel_preserves_all_unsaved_fields_and_failure_does_not_save(calendar,choice):
    app,host,p=calendar;d=EventEditor(p.store,'2026-11-15',p);p.editor=d;d.show();settle(app)
    assert isinstance(d.date.calendarWidget(),CalendarPopup)
    d.title.setText('  미저장 제목  ');d.details.setPlainText('미저장 원문\n<b>보존</b>');d.kind.setCurrentIndex(d.kind.findData('bimonthly'));d.colors.buttons['pink'].click()
    fields=asdict(d.value());before=p.store.connection.serialize()
    answer(app,d.reject,choice)
    assert d.isVisible() and asdict(d.value())==fields and d.dirty()
    p.store.connection.execute('PRAGMA query_only=ON');d.save_button.click()
    assert not d.saved and asdict(d.value())==fields and '저장' in d.status.text()
    assert p.store.connection.serialize()==before
    p.store.connection.execute('PRAGMA query_only=OFF');d.save_button.click()
    assert d.saved and p.store.occurrences('2026-11-15','2026-11-15')[0].event.title=='  미저장 제목  '
    p.editor=None;d.deleteLater()


def test_common_delete_and_completion_failure_keep_past_records_and_selection(calendar):
    app,host,p=calendar;fill(p,2);p.mode.setCurrentIndex(2);p.choose(p.rows[0]);settle(app)
    old=p.store.connection.serialize();selected=p.selected
    answer(app,p.remove,'cancel');assert p.store.connection.serialize()==old
    p.store.connection.execute('PRAGMA query_only=ON');p.complete(selected,True)
    assert p.selected.key==selected.key and not p.selected.done and p.status.property('failed')
    answer(app,p.remove,'confirm');assert p.store.connection.serialize()==old
    p.store.connection.execute('PRAGMA query_only=OFF');answer(app,p.remove,'confirm')
    assert len(p.store.occurrences('2026-11-15','2026-11-15'))==1
    assert len(p.store.occurrences('2026-11-14','2026-11-14'))==2


@pytest.mark.parametrize('size',[(1920,1080),(640,480)])
@pytest.mark.parametrize('view',[0,1,2])
def test_large_small_roundtrip_keeps_actions_seven_columns_and_independent_scroll(calendar,size,view):
    app,host,p=calendar;fill(p);host.resize(1920,1080);p.mode.setCurrentIndex(1);settle(app)
    p.mode.setCurrentIndex(view);host.resize(*size);settle(app)
    if size==(1920,1080)and app.platformName()=='windows':
        host.showMaximized();settle(app);assert host.isMaximized()
    else:assert(host.width(),host.height())==size
    assert len(p.week.columns)==7 and p.week.content.layout().count()==7
    for w in (p.date,p.previous,p.next,p.mode,p.new_button):
        assert host.rect().contains(QRect(w.mapTo(host,QPoint()),w.size())),w.accessibleName()
        assert w.height()>=48
    p.choose(p.rows[0]);settle(app)
    for w in (p.edit_button,p.delete_button):
        assert w.isVisible()and host.rect().contains(QRect(w.mapTo(host,QPoint()),w.size()))
    if view==1:
        assert all(x.verticalScrollBar().maximum()>0 for x in p.week.columns)
        positions=[x.verticalScrollBar().value()for x in p.week.columns]
        p.week.columns[0].verticalScrollBar().setValue(100)
        assert [x.verticalScrollBar().value()for x in p.week.columns[1:]]==positions[1:]
        if size==(640,480):assert p.week.horizontalScrollBar().maximum()>0
        p.week_detail.fold.click();settle(app)
        assert not p.week_detail.expanded and p.edit_button.isVisible()
        p.week_detail.fold.click();settle(app);assert p.week_detail.expanded


def test_common_month_ratio_and_manual_split_are_not_reset_by_style(calendar):
    app,host,p=calendar;fill(p);host.resize(1920,1080);p.mode.setCurrentIndex(0);settle(app);p.seed_ratios();settle(app)
    sizes=p.month_side.sizes();ratio=sizes[0]/sum(sizes)
    assert abs(ratio-.6)<=.04
    p.month_side.setSizes([550,450]);settle(app);before=p.month_side.sizes()
    p.apply_common_design();settle(app)
    assert all(abs(a-b)<=2 for a,b in zip(before,p.month_side.sizes()))
    assert len(p.month_detail.document.toPlainText())>0


@pytest.mark.parametrize('count',[0,1])
@pytest.mark.parametrize('view',[0,1,2])
def test_empty_and_single_occurrence_remain_reachable_in_small_window(calendar,count,view):
    app,host,p=calendar
    if count:p.store.add(Event('한 건의 합성 일정','2026-11-15',color_key='green'))
    p.refresh();p.mode.setCurrentIndex(view);host.resize(640,480);settle(app)
    assert(host.width(),host.height())==(640,480)
    if count:p.choose(p.rows[0])
    assert p.edit_button.isEnabled()==bool(count)and p.delete_button.isEnabled()==bool(count)
    for w in (p.date,p.mode,p.new_button,p.edit_button,p.delete_button):
        assert w.isVisible() and host.rect().contains(QRect(w.mapTo(host,QPoint()),w.size()))
    assert len(p.week.columns)==7
    if not count:assert '선택' in p.details.toPlainText()


def test_completion_retains_scroll_and_date_change_resets_without_wrong_selection(calendar):
    app,host,p=calendar;fill(p);p.mode.setCurrentIndex(2);settle(app)
    listing=p.day_list;listing.setCurrentRow(0);key=p.selected.key
    listing.verticalScrollBar().setValue(180);before=listing.verticalScrollBar().value()
    other=listing.item(2).data(Qt.ItemDataRole.UserRole);p.complete(other,True);settle(app)
    assert listing.verticalScrollBar().value()==before and p.selected.key==key
    p.date.setDate(p.date.date().addDays(1));settle(app)
    assert listing.verticalScrollBar().value()==0 and p.selected is None


def test_all_seven_rendered_title_colors_remain_exact_even_for_completed_selected_row(calendar):
    app,host,p=calendar;fill(p,7)
    first=p.rows[0];p.store.set_done(first,True);p.mode.setCurrentIndex(2);p.refresh();settle(app)
    listing=p.day_list
    for i in range(listing.count()):
        item=listing.item(i);row=item.data(Qt.ItemDataRole.UserRole)
        listing.setCurrentItem(item);listing.scrollToItem(item);settle(app)
        rect=listing.visualItemRect(item);image=listing.viewport().grab().toImage()
        assert image.pixelColor(rect.right()-10,rect.top()+10).name()==COLORS[row.event.color_key].lower()
        assert item.text()==row.event.title and row.event.title in item.toolTip()


def test_existing_theme_refresh_contract_reads_current_store_without_writing(calendar):
    app,host,p=calendar;p.mode.setCurrentIndex(2)
    p.store.add(Event('기존 재조회 계약','2026-11-15',color_key='orange'))
    before=p.store.connection.serialize()
    p.apply_workspace_theme(THEMES['dark']);settle(app)
    assert p.day_list.count()==1 and p.day_list.item(0).text()=='기존 재조회 계약'
    assert p.store.connection.serialize()==before and p.theme.name=='light'


@pytest.mark.parametrize('prefix',['WMi2026'*2,'대한민국 업무 일정'*2])
def test_two_line_height_reserves_selected_semibold_width_without_geometry_shift(calendar,prefix):
    from PySide6.QtGui import QFontMetrics,QFont
    from uni_ui.design.assets import design_font
    app,host,p=calendar;p.mode.setCurrentIndex(2);settle(app)
    listing=p.day_list;delegate=listing.itemDelegate();width=delegate.text_width
    regular=QFontMetrics(design_font());selected=QFontMetrics(design_font(18,QFont.Weight.DemiBold))
    candidates=(prefix+'i'*n+end for n in range(1,1000) for end in ('','1','W','l','.'))
    title=next(text for text in candidates if min(regular.horizontalAdvance(text),selected.horizontalAdvance(text))<=width
               and max(regular.horizontalAdvance(text),selected.horizontalAdvance(text))>width)
    p.store.add(Event(title,'2026-11-15'));p.refresh();settle(app)
    item=listing.item(0);rect=listing.visualItemRect(item)
    assert rect.height()>=96
    listing.setCurrentItem(item);settle(app)
    assert listing.visualItemRect(item)==rect and item.text()==title
@pytest.mark.parametrize('theme',['dark','light'])
def test_common_editor_scroll_body_uses_approved_canvas_without_mutating_data(calendar,theme):
    qapp,host,page=calendar;store=page.store
    host.theme_choice.setCurrentIndex(0 if theme=='dark'else 1);settle(qapp)
    before=store.connection.serialize();dialog=EventEditor(store,'2026-11-15',page)
    try:
        dialog.show();qapp.processEvents()
        form=dialog.findChild(QWidget,'ownedDialogForm')
        assert form is not None and form.grab().toImage().pixelColor(2,2).name()==C['canvas'].lower()
        assert dialog.title.font().pixelSize()==18 and store.connection.serialize()==before
    finally:dialog.done(0);dialog.deleteLater();qapp.processEvents()

