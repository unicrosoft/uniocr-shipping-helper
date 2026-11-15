"""Approved 3-column UI connected to the existing synthetic repository/controller."""
from dataclasses import asdict
import pytest
from PySide6.QtCore import Qt,QPoint,QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QMessageBox
from shipping_store import Item,Task
from test_dashboard import record,DAY


def settle(qapp):
    for _ in range(3):qapp.processEvents();QTest.qWait(15)


def test_wide_panel_and_collapsed_details_keep_source_data(store,workspace,qapp):
    saved=record(store,special='원문 요청\n도착 전 연락',items=[Item('종이컵','2','박스','1000개입','원문 비고')])
    workspace.resize(1850,980);workspace.refresh();settle(qapp);d=workspace.detail;b=workspace.workbench
    before=asdict(store.get(saved.id));writes=store.connection.total_changes
    assert not b.compact and b.work_scroll.isVisible()
    assert d.special_text.y()<d.basic_info.y()
    assert not d.items_section.toggle.isChecked() and not d.item_table.isVisible()
    assert d.cargo_label.text().startswith('종이컵류') and '2' in d.cargo_label.text()
    assert b.work_card.isAncestorOf(d.task_page) and b.work_card.isAncestorOf(d.delivery_button)
    y=d.delivery_button.mapTo(workspace,QPoint()).y()
    d.items_section.open();d.extra_section.open();d.sections['memo'].open();settle(qapp)
    d.verticalScrollBar().setValue(d.verticalScrollBar().maximum());settle(qapp)
    assert d.delivery_button.mapTo(workspace,QPoint()).y()==y
    assert asdict(store.get(saved.id))==before and store.connection.total_changes==writes


@pytest.mark.parametrize('width',[1000,640])
def test_small_layout_and_navigation_reveal_existing_task(store,workspace,qapp,width):
    first=record(store);second=record(store,customer='합성 다른 출고')
    workspace.resize(width,800);workspace.refresh();settle(qapp)
    b=workspace.workbench;assert b.compact
    assert workspace.compact_record.isVisible()==(width<820)
    if width<820:
        index=workspace.compact_record.findData(second.id);workspace.compact_record.setCurrentIndex(index);settle(qapp)
        assert workspace.current.id==second.id
    task=workspace.current.tasks[0];workspace.detail.ensureWidgetVisible(workspace.detail.task_rows[task.id]);settle(qapp)
    assert b.stack.currentWidget() is b.work_scroll
    workspace.resize(1850,980);settle(qapp)
    assert not b.compact and b.work_scroll.isVisible() and workspace.detail.isVisible()


def test_row_save_and_cancelled_reopen_still_use_existing_controller(store,workspace,qapp,monkeypatch):
    value=record(store);workspace.refresh();settle(qapp)
    task=value.tasks[0];row=workspace.detail.task_rows[task.id]
    workspace.detail.ensureWidgetVisible(row);settle(qapp)
    QTest.mouseClick(row,Qt.MouseButton.LeftButton,pos=QPoint(60,row.height()//2));settle(qapp)
    saved=store.get(value.id);done=next(t for t in saved.tasks if t.id==task.id)
    assert done.state=='done' and done.completed_at
    monkeypatch.setattr(workspace,'confirm_task_reopen',lambda *_:False)
    row=workspace.detail.task_rows[task.id];workspace.detail.ensureWidgetVisible(row)
    QTest.mouseClick(row,Qt.MouseButton.LeftButton,pos=QPoint(60,row.height()//2));settle(qapp)
    assert next(t for t in store.get(value.id).tasks if t.id==task.id).completed_at==done.completed_at


def test_delivery_confirmation_keeps_checklist_and_has_cancel_path(store,workspace,qapp,monkeypatch):
    from delivery_storage import read
    value=record(store);workspace.refresh();settle(qapp);before=asdict(store.get(value.id))
    monkeypatch.setattr(QMessageBox,'question',lambda *a,**k:QMessageBox.StandardButton.No)
    workspace.detail.delivery_button.click();settle(qapp)
    assert not read(store,value.id)['completed_at']
    monkeypatch.setattr(QMessageBox,'question',lambda *a,**k:QMessageBox.StandardButton.Yes)
    workspace.detail.delivery_button.click();settle(qapp)
    assert read(store,value.id)['completed_at'] and asdict(store.get(value.id))==before
    assert workspace.detail.delivery_button.parentWidget() is not None


def test_existing_nine_and_visit_states_and_work_scroll_are_preserved(store,workspace,qapp):
    value=record(store,special='긴 원문\n'*30)
    value.tasks.extend(Task('보존할 추가 업무 '+str(i)) for i in range(4));value=store.save(value)
    workspace.resize(1000,700);workspace.refresh();settle(qapp)
    d=workspace.detail;b=workspace.workbench
    d.ensureWidgetVisible(list(d.task_rows.values())[-1]);settle(qapp)
    b.work_scroll.verticalScrollBar().setValue(b.work_scroll.verticalScrollBar().maximum());settle(qapp)
    previous=b.work_scroll.verticalScrollBar().value();workspace.refresh();settle(qapp)
    assert len(d.task_rows)==9 and b.work_scroll.verticalScrollBar().value()==previous
    assert asdict(store.get(value.id))==asdict(value)


def test_intake_only_future_record_is_reachable_in_all_inquiry(store,workspace):
    value=record(store,loading_date='2034-07-24',unloading_date='2034-07-25')
    workspace.refresh();assert value.id not in [r['id'] for r in workspace.rows]
    workspace.show_inquiry('all');assert value.id in [r['id'] for r in workspace.rows]


def test_freight_summary_does_not_infer_unknown_units_or_pallet_quantities():
    from shipping_workbench import freight_caption
    from shipping_store import Shipment
    a=Shipment(items=[Item('종이컵','2','박스'),Item('상조용품','3','박스')])
    assert freight_caption(a)=='혼합 · 종이컵류 / 상조용품  |  5 박스'
    b=Shipment(items=[Item('6.5온스 좋은하루','2+3','박스')],special='파레트 전표 4장')
    assert freight_caption(b)=='화물 종류 확인 필요  |  박스 수 확인 필요'


def test_empty_selection_resize_never_uses_deleted_task_widgets(store,workspace,qapp):
    value=record(store);workspace.resize(1000,700);workspace.refresh();settle(qapp)
    assert value.id==workspace.current.id and '0/5' in workspace.workbench.work_tab.text()
    workspace.next.click();settle(qapp)
    assert workspace.current is None
    for width in (640,1850,1000):
        workspace.resize(width,700);settle(qapp)
        assert workspace.workbench.work_tab.text()=='업무 처리'
    workspace.previous.click();settle(qapp)
    assert workspace.current.id==value.id
