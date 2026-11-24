"""Visible reasons reuse the same draft route; no new mandatory rules or writes."""
from contextlib import closing
import pytest
from PySide6.QtCore import QPoint,QRect,Qt
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
from shipping_store import ShippingStore,Shipment,Item
from shipping_ui import ShipmentEditor
from reference_ui import ReferenceEditor
from catalog_ui import CatalogEditor
from pallet_ui import AJEditor
from kpp_movement_ui import MovementEditor
from work_calendar.editor import EventEditor
from work_calendar.page import CalendarPage
from work_calendar.store import CalendarStore
from work_journal.store import JournalStore
from work_journal.page import JournalPage


@pytest.fixture(scope='module')
def app():
    app=QApplication.instance() or QApplication([]);app.setQuitOnLastWindowClosed(False);return app


def release(app,*widgets):
    for w in widgets:w.hide();w.deleteLater()
    app.processEvents()


@pytest.mark.parametrize('kind',['companies','customers','places','products','prices','aj'])
def test_existing_forms_list_exact_existing_missing_fields_and_preserve_error(app,tmp_path,kind):
    with closing(ShippingStore(tmp_path/'synthetic.db')) as store:
        if kind in ('companies','customers','places'):d=ReferenceEditor(store,kind)
        elif kind=='aj':d=AJEditor(store)
        else:d=CatalogEditor(store,kind)
        before=store.connection.serialize();notice=d.missing_notice
        assert notice.fields==d.auto_save_state.missing() and notice.fields
        d.notice.setText('합성 저장 실패 · 현재 입력 유지')
        control=d.auto_save_state.controls[-1]
        if hasattr(control,'setText'):control.setText('합성 값')
        else:control.setCurrentIndex(-1)
        assert notice.fields==d.auto_save_state.missing()
        assert d.notice.text()=='합성 저장 실패 · 현재 입력 유지'
        assert store.connection.serialize()==before
        release(app,d)


def test_shipment_updates_conditional_and_per_row_reasons_without_requiring_schedule(app,tmp_path):
    with closing(ShippingStore(tmp_path/'synthetic.db')) as s:
        d=ShipmentEditor(s,Shipment());before=s.connection.serialize()
        assert d.missing_notice.fields==('거래처','출고 회사')
        d.inputs['customer'].setText('합성');assert d.missing_notice.fields==('출고 회사',)
        d.shipping_company.setCurrentIndex(d.shipping_company.findData('jiwoo'))
        assert not d.missing_notice.fields and d.missing_notice.isHidden()
        assert not d.value().loading_date and not d.value().unloading_date
        d.add_item(Item());d.status.setCurrentIndex(d.status.findData('cancelled'))
        d.tasks.item(0,0).setText(' ')
        assert d.missing_notice.fields==('취소 사유','품목 1 이름','체크리스트 1 업무명')
        assert s.connection.serialize()==before;release(app,d)


def test_calendar_weekly_reason_and_existing_status_are_independent(app,tmp_path):
    with closing(CalendarStore(tmp_path/'calendar.db')) as s:
        host=CalendarPage(s);d=EventEditor(s,'2026-11-24',host);before=s.connection.serialize()
        assert d.missing_notice.fields==('일정명',)
        d.kind.setCurrentIndex(d.kind.findData('weekly'));d.weekday.setCurrentIndex(-1)
        assert d.missing_notice.fields==('일정명','반복 요일')
        d.status.setText('합성 저장 실패');d.title.setText('합성 일정')
        assert d.missing_notice.fields==('반복 요일',) and d.status.text()=='합성 저장 실패'
        d.weekday.setCurrentIndex(0);assert d.missing_notice.isHidden()
        assert s.connection.serialize()==before;release(app,d,host)


def test_todo_reason_follows_new_or_edit_input_and_not_other_selected_row(app,tmp_path):
    with closing(JournalStore(tmp_path/'journal.db')) as s:
        s.add_todo('합성 할 일');page=JournalPage(s);t=page.todo;before=s.connection.serialize()
        assert t.missing_notice.fields==('할 일',)
        t.new_text.setText('새 합성');assert not t.missing_notice.fields
        t.row_action(0,'edit');assert not t.missing_notice.fields
        t.edit_text.clear();assert t.missing_notice.fields==('할 일',)
        # Cancel discards only synthetic input, no prompt dependence here.
        t.edit_text.setText('합성 할 일');t.cancel_edit();assert not t.missing_notice.fields
        assert s.connection.serialize()==before;release(app,page)


@pytest.mark.parametrize('kind',['shipment','kpp','calendar','todo','entry'])
def test_small_form_notice_and_save_remain_accessible_with_long_reasons(app,tmp_path,kind):
    from uni_ui.design import apply_design
    extra=[]
    if kind in ('shipment','kpp'):
        s=ShippingStore(tmp_path/'shipping.db');d=ShipmentEditor(s,Shipment()) if kind=='shipment' else MovementEditor(s)
        if kind=='shipment':
            for _ in range(10):d.add_item(Item())
            from shipping_design import style_editor
            style_editor(d)
        else:apply_design(d)
        editor=d
    elif kind=='calendar':
        s=CalendarStore(tmp_path/'calendar.db');host=CalendarPage(s);host.apply_common_design();extra.append(host)
        d=EventEditor(s,'2026-11-24',host);editor=d
    else:
        s=JournalStore(tmp_path/'journal.db');d=JournalPage(s);d.apply_common_design()
        d.tabs.setCurrentIndex(0 if kind=='todo' else 1);editor=d.todo if kind=='todo' else d.entries
    try:
        area=d.screen().availableGeometry();d.resize(min(760,area.width()-48),min(650,area.height()-80));d.move(area.topLeft()+QPoint(16,16));d.show();app.processEvents()
        notice=editor.missing_notice;save=editor.add_button if kind=='todo' else editor.save_button
        for w in (notice,save):
            assert w.isVisible() and d.rect().contains(QRect(w.mapTo(d,QPoint()),w.size()))
        assert notice.fields and notice.toolTip()==notice.full_text and notice.text()
        assert not QRect(notice.mapTo(d,QPoint()),notice.size()).intersects(QRect(save.mapTo(d,QPoint()),save.size()))
        if app.platformName()=='windows':assert area.contains(d.frameGeometry())
        assert d.grab().save(str(tmp_path/(kind+'-missing.png')))
    finally:release(app,d,*extra);s.close()
