"""One checklist feature: row hit targets and explicit completion reopening."""
from qa_company import synthetic_company
from copy import deepcopy
from dataclasses import asdict
import json
import pytest
from PySide6.QtCore import Qt,QPoint
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QLabel
from shipping_store import Shipment,ShippingStore,ShippingError
from menu_verification import choose_task_confirmation,choose_action
from test_app import qapp
from test_daily_intake import window


def sample(window,done=False):
    w=window.workspace
    day=w.day.date().toString('yyyy-MM-dd')
    r=window.store.save(synthetic_company(Shipment(customer='합성 행 클릭',request_date=day,loading_date=day)))
    if done:
        r.tasks[0].state='done';r=window.store.save(synthetic_company(r))
    w.refresh();w.detail.show_section('tasks');return r


def click(window,identity,area='name',button=Qt.MouseButton.LeftButton):
    w=window.workspace;row=w.detail.task_rows[identity]
    w.detail.ensureWidgetVisible(row);QTest.qWait(15)
    if area=='name':point=row.findChild(QLabel).mapTo(window,row.findChild(QLabel).rect().center())
    elif area=='gap':point=row.mapTo(window,QPoint(w.detail.task_menu_buttons[identity].x()-3,row.height()//2))
    else:point=w.detail.task_toggles[identity].mapTo(window,w.detail.task_toggles[identity].rect().center())
    QTest.mouseClick(window.windowHandle(),button,pos=point)
    QTest.qWait(10)


@pytest.mark.parametrize('area',['name','gap','circle'])
def test_row_label_gap_and_circle_complete_once_with_immediate_save(window,qapp,area):
    r=sample(window);identity=r.tasks[0].id;history=window.store.history(r.id)
    click(window,identity,area)
    saved=window.store.get(r.id)
    assert saved.tasks[0].state=='done' and saved.tasks[0].completed_at
    assert len(window.store.history(r.id))==len(history)+1
    assert window.workspace.task_confirmation is None


@pytest.mark.parametrize('answer',[None,'escape','enter','close'])
def test_cancel_escape_enter_and_close_keep_completed_timestamp_history_and_visible_check(window,qapp,answer):
    r=sample(window,True);identity=r.tasks[0].id;before=asdict(r);history=window.store.history(r.id)
    def observe(dialog):
        assert dialog.defaultButton().text()=='취소'
        assert window.workspace.detail.task_toggles[identity].checkState()==Qt.CheckState.Checked
        assert asdict(window.store.get(r.id))==before and window.store.history(r.id)==history
    choose_task_confirmation(qapp,window.workspace,lambda:click(window,identity),accept=False,answer=answer,observe=observe)
    assert asdict(window.store.get(r.id))==before and window.store.history(r.id)==history
    assert window.workspace.detail.task_toggles[identity].checkState()==Qt.CheckState.Checked


@pytest.mark.parametrize('area',['name','gap','circle','keyboard','menu'])
def test_completed_reopen_requires_accept_and_retains_previous_completion_in_history(window,qapp,area):
    r=sample(window,True);w=window.workspace;identity=r.tasks[0].id;when=r.tasks[0].completed_at
    def action():
        if area=='keyboard':
            w.detail.task_toggles[identity].setFocus();QTest.keyClick(w.detail.task_toggles[identity],Qt.Key.Key_Space)
        elif area=='menu':choose_action(qapp,w.detail.task_menu_buttons[identity],w.task_actions[identity]['pending'])
        else:click(window,identity,area)
    choose_task_confirmation(qapp,w,action)
    saved=window.store.get(r.id)
    assert saved.tasks[0].state=='pending' and not saved.tasks[0].completed_at
    assert json.loads(window.store.history(r.id)[0]['before_json'])['tasks'][0]['completed_at']==when
    assert w.detail.task_toggles[identity].checkState()==Qt.CheckState.Unchecked


def test_done_to_na_menu_confirms_and_menu_open_alone_does_not_toggle(window,qapp):
    r=sample(window,True);w=window.workspace;identity=r.tasks[0].id
    choose_task_confirmation(qapp,w,lambda:choose_action(qapp,w.detail.task_menu_buttons[identity],w.task_actions[identity]['na']))
    assert window.store.get(r.id).tasks[0].state=='na'
    click(window,identity)
    assert window.store.get(r.id).tasks[0].state=='done'


def test_right_click_and_drag_on_row_do_not_change_data(window,qapp):
    r=sample(window);w=window.workspace;identity=r.tasks[0].id;before=asdict(r)
    click(window,identity,button=Qt.MouseButton.RightButton)
    row=w.detail.task_rows[identity];name=row.findChild(QLabel);point=name.mapTo(window,name.rect().center())
    QTest.mousePress(window.windowHandle(),Qt.MouseButton.LeftButton,pos=point)
    QTest.mouseMove(window.windowHandle(),point+QPoint(25,0),delay=30)
    QTest.mouseRelease(window.windowHandle(),Qt.MouseButton.LeftButton,pos=point+QPoint(25,0))
    assert asdict(window.store.get(r.id))==before


@pytest.mark.parametrize('done',[False,True])
def test_row_save_failure_preserves_data_history_and_indicator(window,qapp,monkeypatch,done):
    r=sample(window,done);identity=r.tasks[0].id;before=asdict(r);history=window.store.history(r.id)
    def fail(*a,**kw):raise ShippingError('합성 저장 실패')
    monkeypatch.setattr(window.store,'save',fail)
    if done:choose_task_confirmation(qapp,window.workspace,lambda:click(window,identity))
    else:click(window,identity)
    assert asdict(window.store.get(r.id))==before and window.store.history(r.id)==history
    assert window.workspace.detail.task_toggles[identity].checkState()==(Qt.CheckState.Checked if done else Qt.CheckState.Unchecked)
    assert '저장 실패' in window.workspace.notice.text()


@pytest.mark.parametrize('refresh',[False,True])
def test_changes_while_confirming_cannot_overwrite_newer_record(window,qapp,refresh):
    r=sample(window,True);w=window.workspace;identity=r.tasks[0].id;newer=[]
    def observe(dialog):
        changed=deepcopy(r);changed.memo='별도 변경';newer.append(window.store.save(synthetic_company(changed)))
        if refresh:w.refresh()
    choose_task_confirmation(qapp,w,lambda:click(window,identity),observe=observe)
    assert asdict(window.store.get(r.id))==asdict(newer[0])
    assert window.store.get(r.id).tasks[0].completed_at==r.tasks[0].completed_at


def test_complete_exit_during_confirmation_cancels_reopen_and_preserves_saved_state(window,qapp):
    r=sample(window,True);before=asdict(r);path=window.store.path
    choose_task_confirmation(qapp,window.workspace,lambda:click(window,r.tasks[0].id),answer='exit')
    deadline=0
    while window.thread.isRunning() and deadline<100:
        QTest.qWait(10);deadline+=1
    assert not window.thread.isRunning()
    reopened=ShippingStore(path)
    try:assert asdict(reopened.get(r.id))==before
    finally:reopened.close()
