from copy import deepcopy
from dataclasses import asdict
import pytest
from PySide6.QtCore import Qt,QDate,QTimer
from PySide6.QtTest import QTest
from shipping_store import Shipment,Item
from shipping_dashboard import memberships,actions,WorkAction,project,attach_context

DAY='2034-06-21'

def record(store,**changes):
    values=dict(customer='합성 현황',shipping_company='jiwoo',request_date=DAY,loading_date=DAY,
        loading_time='11:00',unloading_date=DAY,arrival_request='15:00 도착',loading_place='충북 음성군 대소읍',unloading_place='서울 성수동',
        items=[Item('합성 품목','4','박스')])
    values.update(changes);return store.save(Shipment(**values))

def row(**changes):
    value=asdict(Shipment(customer='합성',request_date=DAY,loading_date=DAY,loading_time='11:00',unloading_date=DAY,
        arrival_request='15:00',loading_place='충북 음성',unloading_place='서울'))
    value.update(dispatch_states=[{'state':'pending','excluded':False}],dashboard_tasks=[],proof_status={'warning':False},
        pending_titles=[],dispatch_on_date=True,sort_gaps=())
    value.update(changes);return value

@pytest.mark.parametrize('changes,member,expected',[
    ({},'dispatch',True),({'shipment_type':'visit'},'dispatch',False),({'status':'completed'},'dispatch',False),
    ({'dispatch_states':[{'state':'done','excluded':False}]},'dispatch',False),
    ({'dispatch_states':[{'state':'na','excluded':False}]},'dispatch',False),
    ({'dispatch_on_date':False,'morning_dispatch_on_date':True},'dispatch',True),
    ({'dispatch_on_date':False},'dispatch',False),
    ({'dashboard_dispatch_confirmed':True},'dispatch',False),
    ({},'delivery',True),({'unloading_date':'2034-06-20'},'delivery',True),
    ({'unloading_date':'2034-06-22'},'delivery',False),({'unloading_date':''},'delivery',False),
    ({'dashboard_date_holds':('unloading_date',)},'delivery',False),
    ({'dashboard_delivery_at':'2034-06-21T10:00'},'delivery',False),
    ({'shipment_type':'visit','visit_date':DAY},'delivery',True),
    ({'shipment_type':'visit','visit_date':''},'delivery',False),
    ({'proof_status':{'warning':True}},'proof',True),
    ({'status':'completed','proof_status':{'warning':True}},'proof',True),
    ({'status':'cancelled','proof_status':{'warning':True}},'proof',False),
    ({'loading_place':''},'schedule',True),({'arrival_request':'오전 중'},'schedule',False),
    ({'regional_result':{'conflict':True}},'schedule',True),
    ({'dashboard_date_holds':('loading_date',)},'schedule',True),
    ({'dashboard_tasks':[dict(title='전표 마감',state='pending',excluded=False)]},'closing',True),
    ({'dashboard_tasks':[dict(title='전표 마감',state='na',excluded=False)]},'closing',False),
    ({'dashboard_tasks':[dict(title='전표 마감',state='done',excluded=False)]},'closing',False),
    ({'dashboard_tasks':[dict(title='전표 마감',state='pending',excluded=True)]},'closing',False),
    ({'dashboard_pallet':'no','dashboard_tasks':[dict(title='전표 마감',state='pending',excluded=False)]},'closing',False),
])
def test_memberships_are_read_only(changes,member,expected):
    value=row(**changes);before=deepcopy(value)
    assert (member in memberships(value,DAY))==expected
    assert value==before

def test_overlapping_calendar_rows_are_only_counted_once():
    value=row();groups=project([value,dict(value)],DAY)
    assert len(groups['all'])==len(groups['delivery'])==1

def test_same_named_custom_tasks_keep_distinct_navigation_targets():
    tasks=[dict(title='맞춤 확인',id=value,state='pending',excluded=False) for value in ('one','two')]
    value=row(dashboard_tasks=tasks,pending_titles=['맞춤 확인','맞춤 확인'])
    assert {a.field for a in actions(value,DAY) if a.target=='task'}=={'one','two'}

def test_native_preparation_menu_after_refresh(store,workspace,qapp):
    from menu_verification import choose_action
    record(store);workspace.refresh()
    choose_action(qapp,workspace.filter_button,workspace.preparation_only)
    assert workspace.dashboard_filter=='dispatch' and workspace.dashboard.cards['dispatch'].isChecked()
    choose_action(qapp,workspace.filter_button,workspace.preparation_only)
    assert workspace.dashboard_filter=='all'

def test_cards_and_filters_share_same_rows_without_writes(store,workspace,qapp):
    a=record(store,urgent=True);b=record(store,customer='방문',shipment_type='visit',visit_date=DAY,visit_start='09:00',visit_place='합성 장소')
    record(store,status='cancelled',cancel_reason='합성 취소')
    before=store.connection.total_changes
    workspace.refresh();base=[r['id'] for r in workspace.rows]
    for key,card in workspace.dashboard.cards.items():
        wanted=[r['id'] for r in workspace.dashboard_groups[key]]
        QTest.mouseClick(card,Qt.MouseButton.LeftButton);qapp.processEvents()
        assert [r['id'] for r in workspace.rows]==wanted
        assert card.value.text()==f'{len(wanted)}건'
        assert workspace.dashboard.cards['all'].value.text()==f'{len(base)}건'
    assert store.connection.total_changes==before
    assert a.id in base and b.id in base and len(base)==3

def test_updates_filter_selection_and_calendar_rules(store,workspace,qapp):
    first=record(store,unloading_date='2034-06-20');future=record(store,customer='미래',unloading_date='2034-07-20')
    workspace.refresh();workspace.selected_id=first.id;workspace.refresh();workspace.set_dashboard_filter('delivery')
    assert [r['id'] for r in workspace.rows]==[first.id] and workspace.current.id==first.id
    from delivery_storage import set_completed,read
    set_completed(store,first,True,read(store,first.id)['revision']);workspace.refresh()
    assert not workspace.rows and workspace.current is None and workspace.dashboard.cards['delivery'].value.text()=='0건'
    workspace.set_dashboard_filter('all');assert len(workspace.rows)==2
    workspace.day.setDate(QDate(2034,7,20));assert future.id in [r['id'] for r in workspace.rows]

def test_task_changes_recompute_closing_without_auto_complete(store,workspace):
    value=record(store);workspace.refresh();workspace.set_dashboard_filter('closing')
    assert len(workspace.rows)==1
    task=next(t for t in value.tasks if t.title=='전표 마감');value.tasks=[t for t in value.tasks if t.id!=task.id]
    store.save(value);workspace.refresh()
    assert not workspace.rows and workspace.dashboard.cards['closing'].value.text()=='0건'

def test_pallet_exemption_keeps_original_task_and_history(store,workspace):
    from uni_data import proof_storage
    value=record(store);workspace.refresh();workspace.set_dashboard_filter('closing')
    assert len(workspace.rows)==1
    before=asdict(store.get(value.id))
    proof_storage.set_pallet(store,value,'no',0);workspace.refresh()
    assert not workspace.rows and asdict(store.get(value.id))==before
    proof_storage.set_pallet(store,value,'yes',1);workspace.refresh()
    assert len(workspace.rows)==1 and any(a.label=='전표 마감' for a in workspace.detail.priority_label.actions)

@pytest.mark.parametrize('field',['loading_place','loading_date','loading_time','unloading_place','arrival_request','visit_date','visit_start'])
def test_navigation_opens_correct_field_without_filling_unknown(store,workspace,qapp,field):
    value=record(store,shipment_type='visit' if field.startswith('visit') else 'general',visit_place='합성',visit_date='',visit_start='',loading_date='',loading_time='')
    workspace.refresh()
    if field.startswith('visit'):workspace.set_dashboard_filter('schedule')  # Missing visit day is not a confirmed daily schedule.
    seen=[]
    def inspect():
        editor=workspace.editor
        assert editor.record.id==value.id and editor.tabs.currentIndex()==0
        focus=editor.focusWidget();seen.append(focus)
        assert focus is not None and (focus==editor.inputs[field] if field in editor.inputs else '지정' in focus.accessibleName())
        assert not editor.loading.value() and not editor.loading.time_value()
        editor.reject()
    QTimer.singleShot(60,inspect)
    workspace.navigate_work(value.id,WorkAction('합성 이동','edit',field))
    assert seen and store.get(value.id).loading_date==''

def test_stale_action_and_unsaved_editor_are_protected(store,workspace,qapp):
    a=record(store);b=record(store,customer='다른 출고');workspace.refresh();workspace.selected_id=a.id;workspace.refresh()
    from shipping_ui import ShipmentEditor
    editor=ShipmentEditor(store,a,workspace);workspace.editor=editor;editor.show()
    try:
        editor.inputs['customer'].setText('아직 저장하지 않음')
        workspace.set_dashboard_filter('schedule')
        workspace.navigate_work(b.id,WorkAction('상차지','edit','loading_place'))
        assert workspace.dashboard_filter=='all' and editor.inputs['customer'].text()=='아직 저장하지 않음'
        workspace.navigate_work(a.id,WorkAction('상차지','edit','loading_place'))
        assert editor.focusWidget() is editor.inputs['loading_place']
        assert store.get(a.id).customer=='합성 현황'
    finally:workspace.editor=None;editor.deleteLater();qapp.processEvents()

@pytest.mark.parametrize('target',['dispatch','delivery','proof','task'])
def test_work_navigation_reaches_existing_control_without_completion(store,workspace,qapp,target):
    value=record(store);workspace.refresh();before=asdict(store.get(value.id));writes=store.connection.total_changes
    task=value.tasks[1]
    workspace.activateWindow();qapp.processEvents()
    assert QTest.qWaitForWindowActive(workspace,3000)
    workspace.navigate_work(value.id,WorkAction('이동',target,task.id if target=='task' else ''))
    qapp.processEvents()
    if target=='dispatch':assert workspace.detail.extra_section.toggle.isChecked() and workspace.detail.sections['dispatch'].toggle.isChecked()
    elif target=='delivery':assert workspace.detail.delivery_button.hasFocus()
    elif target=='proof':
        control=workspace.detail.proof_attention
        from PySide6.QtCore import QRect,QPoint
        viewport=workspace.workbench.work_scroll.viewport()
        assert viewport.rect().contains(QRect(control.mapTo(viewport,QPoint()),control.size()))
    else:assert workspace.detail.task_toggles[task.id].hasFocus()
    assert store.connection.total_changes==writes and asdict(store.get(value.id))==before

def test_action_read_failure_does_not_open_editor_or_change_selection(store,workspace,monkeypatch):
    from shipping_store import ShippingError
    value=record(store);workspace.refresh();before=workspace.selected_id
    monkeypatch.setattr(store,'get',lambda *_:(_ for _ in ()).throw(ShippingError('합성 읽기 실패')))
    workspace.navigate_work(value.id,WorkAction('상차지','edit','loading_place'))
    assert workspace.editor is None and workspace.selected_id==before and '합성 읽기 실패' in workspace.notice.text()

@pytest.mark.parametrize('count',[0,1,10,20])
def test_compact_responsive_cards_and_large_customer(store,workspace,qapp,count):
    for i in range(count):record(store,customer='긴 거래처명 '*18+str(i),special='긴 특이사항 원문\n'*30)
    workspace.refresh()
    for width in (520,620,1000,1350):
        workspace.resize(width,850);qapp.processEvents()
        assert workspace.splitter.height()>220
        for card in workspace.dashboard.cards.values():
            assert workspace.dashboard.rect().contains(card.geometry())
            assert card.width()>140 and card.height()==(56 if workspace.dashboard.columns==6 else 48)
        if count:
            from PySide6.QtWidgets import QLabel
            title=workspace.detail.findChild(QLabel,'detailCustomer')
            assert title and '56px' in workspace.styleSheet()
            assert workspace.detail.special_text.text()=='긴 특이사항 원문\n'*30
            panel=workspace.detail.priority_label
            workspace.detail.ensureWidgetVisible(panel.toggle);qapp.processEvents()
            assert len(panel.buttons)>2 and not panel.more.isVisible()
            panel.toggle.click();assert panel.more.isVisible()
            panel.toggle.click();assert not panel.more.isVisible()
