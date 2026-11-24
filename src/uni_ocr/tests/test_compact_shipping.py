"""3.4 presentation contracts, with isolated data and native Qt interactions."""
from qa_company import synthetic_company
from dataclasses import asdict
import pytest
from PySide6.QtCore import Qt,QPoint,QRect
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QComboBox,QLabel,QStyleOptionViewItem
from shipping_store import Shipment,Task,ShippingStore,ShippingError,LEGACY_DEFAULT_TASKS
from menu_verification import choose_action,choose_task_confirmation
from test_daily_intake import window
from test_app import qapp


def record(window,**values):
    w=window.workspace
    values.setdefault('loading_date',w.day.date().toString('yyyy-MM-dd'))
    result=window.store.save(synthetic_company(Shipment(customer='가상 업무',request_date=w.day.date().toString('yyyy-MM-dd'),**values)))
    w.refresh();return result


@pytest.mark.parametrize('size',[(1120,820),(720,500),(640,480)])
def test_compact_header_preserves_counts_and_gives_workspace_majority(window,qapp,size):
    r=record(window);w=window.workspace
    window.resize(*size);qapp.processEvents()
    assert (window.width(),window.height())==size
    for widget in (w.day,w.filter_button,w.request_button,w.tools_button,w.dashboard.cards['all'],w.detail):
        assert widget.isVisible() and window.rect().contains(QRect(widget.mapTo(window,QPoint()),widget.size()))
    # This legacy host also contains the OCR chrome. Since 3.40 the shipping
    # page reserves space for six cards; its list/detail still take a majority
    # of that page, rather than 55% of the unrelated whole OCR window.
    if size[0]>=820:assert w.splitter.height()>w.height()*.5
    else:
        # The approved narrow mode replaces the left list with a selector.
        assert w.compact_record.isVisible() and not w.daily_list.isVisible()
        assert w.splitter.height()>150
    assert w.total_card.value.text()==w.pending_card.value.text()==w.active_card.value.text()=='1'
    assert w.dashboard.cards['all'].value.text()=='1건' and w.detail.horizontalScrollBar().maximum()==0
    assert not w.total_card.isVisible()  # 3.40 kept this legacy summary in the tools menu.
    assert w.detail.basic_info.isVisible() and w.detail.special_text.isVisible()
    w.detail.show_section('tasks');qapp.processEvents()
    viewport=w.workbench.work_scroll.viewport()
    assert viewport.rect().contains(QRect(w.detail.task_toggles[r.tasks[0].id].mapTo(viewport,QPoint()),w.detail.task_toggles[r.tasks[0].id].size()))


def test_approved_split_and_user_drag_survives_search(window,qapp):
    record(window);w=window.workspace
    window.resize(1920,1080);qapp.processEvents();w.initialize_panel_sizes();qapp.processEvents()
    before=w.splitter.sizes();assert .18<before[0]/sum(before)<.22
    handle=w.splitter.handle(1);center=handle.rect().center()
    QTest.mousePress(handle,Qt.MouseButton.LeftButton,pos=center)
    QTest.mouseMove(handle,center+QPoint(70,0),delay=30)
    QTest.mouseRelease(handle,Qt.MouseButton.LeftButton,pos=center+QPoint(70,0))
    qapp.processEvents();sizes=w.splitter.sizes()
    assert sizes[0]>before[0]+30
    window.search_button.click();window.shipping_button.click();qapp.processEvents()
    assert abs(w.splitter.sizes()[0]-sizes[0])<=2
    w.next.click();w.previous.click();qapp.processEvents()
    assert abs(w.splitter.sizes()[0]-sizes[0])<=2


def test_checkbox_space_menu_na_and_completion_time_persist(window,qapp):
    r=record(window);w=window.workspace;identity=r.tasks[0].id
    w.detail.show_section('tasks');qapp.processEvents()
    assert w.detail.task_menu_buttons[identity].isVisible()
    assert not w.detail.task_page.findChildren(QComboBox)
    QTest.mouseClick(w.detail.task_toggles[identity],Qt.MouseButton.LeftButton)
    done=window.store.get(r.id).tasks[0];assert done.state=='done' and done.completed_at
    assert '완료 ' in w.detail.task_toggles[identity].toolTip()
    assert not any(done.completed_at.replace('T',' ')[:19] in label.text() for label in w.detail.task_page.findChildren(QLabel))
    choose_task_confirmation(qapp,w,lambda:choose_action(qapp,w.detail.task_menu_buttons[identity],w.task_actions[identity]['na']))
    assert window.store.get(r.id).tasks[0].state=='na'
    assert w.detail.task_toggles[identity].checkState()==Qt.CheckState.PartiallyChecked
    QTest.mouseClick(w.detail.task_toggles[identity],Qt.MouseButton.LeftButton)
    assert window.store.get(r.id).tasks[0].state=='done'
    toggle=w.detail.task_toggles[identity];toggle.setFocus();choose_task_confirmation(qapp,w,lambda:QTest.keyClick(toggle,Qt.Key.Key_Space))
    assert window.store.get(r.id).tasks[0].state=='pending'
    choose_action(qapp,w.detail.task_menu_buttons[identity],w.task_actions[identity]['na'])
    reopened=ShippingStore(window.store.path)
    try:assert reopened.get(r.id).tasks[0].state=='na'
    finally:reopened.close()


def test_card_height_ignores_secondary_metadata_and_work_is_limited_to_two(window):
    r=record(window,tasks=[Task(t) for t in LEGACY_DEFAULT_TASKS]);w=window.workspace;item=w.daily_list.item(0)
    delegate=w.daily_list.itemDelegate();index=w.daily_list.indexFromItem(item)
    height=delegate.sizeHint(QStyleOptionViewItem(),index).height()
    row=dict(item.data(Qt.ItemDataRole.UserRole+1),dispatch_on_date=True,intake_state='unreviewed')
    item.setData(Qt.ItemDataRole.UserRole+1,row)
    assert delegate.sizeHint(QStyleOptionViewItem(),index).height()==height==68
    from shipping_summary import next_work
    assert next_work(row,include_count=False)==' · '.join(t.title for t in r.tasks[2:4])
    assert '외 ' not in next_work(row,include_count=False)
    assert r.tasks[-1].title in w.current.tasks[-1].title


def test_list_and_detail_scroll_independently_and_view_never_writes(window,qapp):
    w=window.workspace;day=w.day.date().toString('yyyy-MM-dd')
    for i in range(14):window.store.save(synthetic_company(Shipment(customer=f'가상 {i}',request_date=day,loading_date=day,
        tasks=[Task('긴 확인 업무 '+('가상 내용 '*12)) for _ in range(20)],memo='보존 메모',special='보존 특이사항')))
    w.refresh();window.resize(720,500);qapp.processEvents()
    before={row['id']:asdict(window.store.get(row['id'])) for row in w.rows}
    w.detail.ensureWidgetVisible(list(w.detail.task_toggles.values())[-1]);qapp.processEvents()
    assert w.daily_list.verticalScrollBar().maximum()>0 and w.workbench.work_scroll.verticalScrollBar().maximum()>0
    first=w.detail.verticalScrollBar().value();w.daily_list.verticalScrollBar().setValue(100)
    assert w.detail.verticalScrollBar().value()==first
    list_scroll=w.daily_list.verticalScrollBar().value();w.detail.verticalScrollBar().setValue(100)
    assert w.daily_list.verticalScrollBar().value()==list_scroll
    w.detail.sections['memo'].open();assert '보존 메모' in w.memo.toPlainText()
    w.detail.sections['history'].open()
    assert {row['id']:asdict(window.store.get(row['id'])) for row in w.rows}==before


def test_tool_menu_contains_all_existing_utilities_and_native_refresh(window,qapp):
    record(window);w=window.workspace
    assert {a.text() for a in w.tools_menu.actions()}=={'새로고침','분류 사전','휴지통','저장 위치','백업','백업 복원','목록 요약 표시','마감 자료 조회·출력 미리보기',
        '월간 마감 자료 · 판매·운송비·AJ','연간 마감 · 판매·운송비·AJ','거래처별 판매 마감원장'}
    before=asdict(w.current)
    choose_action(qapp,w.tools_button,w.refresh_action)
    assert asdict(w.current)==before
    summary=next(a for a in w.tools_menu.actions() if a.text()=='목록 요약 표시')
    choose_action(qapp,w.tools_button,summary)
    assert all(control.isVisible() for control in w.summary_controls)
    assert w.total_card.value.text()=='1'
    choose_action(qapp,w.tools_button,summary)
    assert not any(control.isVisible() for control in w.summary_controls)
    assert asdict(w.current)==before


def test_failed_checkbox_save_keeps_data_and_restores_visible_state(window,qapp,monkeypatch):
    r=record(window);w=window.workspace;identity=r.tasks[0].id;before=asdict(r)
    def fail(*args,**kwargs):raise ShippingError('가상 저장 실패. 기존 자료는 유지됩니다.')
    monkeypatch.setattr(window.store,'save',fail)
    QTest.mouseClick(w.detail.task_toggles[identity],Qt.MouseButton.LeftButton)
    assert asdict(window.store.get(r.id))==before and '저장 실패' in w.notice.text()
    assert w.detail.task_toggles[identity].checkState()==Qt.CheckState.Unchecked


def test_current_state_menu_action_cannot_create_an_extra_history_entry(window):
    r=record(window);w=window.workspace;identity=r.tasks[0].id
    before=asdict(r);history=window.store.history(r.id)
    action=w.task_actions[identity]['pending'];assert action.isChecked() and not action.isEnabled()
    action.trigger()
    assert asdict(window.store.get(r.id))==before and window.store.history(r.id)==history
