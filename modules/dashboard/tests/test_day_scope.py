"""Read-only day/delivery scope regressions using isolated shipping databases."""
from shipping_store import Shipment,Item
from dataclasses import asdict
import pytest
from PySide6.QtCore import QDate,Qt

DAY='2034-06-21'


def save(store,**changes):
    values=dict(customer='조회 범위 합성',shipping_company='jiwoo',request_date='2034-06-01',
        loading_date='2034-06-19',loading_time='16:00',unloading_date='2034-06-20',
        arrival_request='오전 중',loading_place='충북 음성 합성 상차장',unloading_place='서울 합성 창고',
        items=[Item('합성 종이컵','4','박스')])
    values.update(changes)
    return store.save(Shipment(**values))


def test_past_unconfirmed_is_counted_without_any_selected_day_date(store,workspace):
    record=save(store)
    before=store.connection.total_changes
    workspace.refresh()
    workspace.set_dashboard_filter('delivery')
    assert [row['id'] for row in workspace.rows]==[record.id]
    assert workspace.dashboard.cards['delivery'].value.text()=='1건'
    assert store.connection.total_changes==before


def test_request_date_alone_does_not_put_future_shipment_in_day_schedule(store,workspace):
    record=save(store,request_date=DAY,loading_date='2034-06-24',unloading_date='2034-06-25')
    workspace.refresh()
    assert record.id not in [row['id'] for row in workspace.rows]


def collect(workspace):
    from regional_dispatch import Policy
    from shipping_day_scope import collect
    return collect(workspace.store,DAY,workspace.sort_mode,Policy(workspace.rules,workspace.clock(),workspace.rules_warning))


@pytest.mark.parametrize('changes,expected',[
    ({},True),({'unloading_date':'2025-01-02'},True),({'unloading_date':DAY},True),
    ({'unloading_date':'2034-06-22'},False),({'unloading_date':''},False),
    ({'status':'cancelled','cancel_reason':'합성 취소'},False),({'status':'completed'},True),
    ({'shipment_type':'visit','visit_date':'2034-06-20'},True),
    ({'shipment_type':'visit','visit_date':DAY},True),
    ({'shipment_type':'visit','visit_date':''},False),
    ({'shipment_type':'visit','visit_date':'2034-06-22'},False),
])
def test_delivery_boundary_uses_the_relevant_confirmed_date(store,workspace,changes,expected):
    record=save(store,**changes);before=list(store.connection.iterdump())
    ids=[r['id'] for r in collect(workspace)['delivery']]
    assert (record.id in ids)==expected
    assert list(store.connection.iterdump())==before and not store.connection.in_transaction


def test_same_day_and_cross_day_schedules_are_unique_and_do_not_mutate(store,workspace):
    a=save(store,loading_date=DAY,unloading_date=DAY)
    b=save(store,loading_date=DAY,unloading_date='2034-06-22')
    c=save(store,shipment_type='visit',visit_date=DAY,visit_start='10:00',loading_date='2034-05-01')
    snapshot=list(store.connection.iterdump());workspace.refresh()
    assert {r['id'] for r in workspace.rows}=={a.id,b.id,c.id} and len(workspace.rows)==3
    assert next(r for r in workspace.rows if r['id']==a.id)['date_reasons']==('loading','unloading')
    assert next(r for r in workspace.rows if r['id']==c.id)['date_reasons']==('visit',)
    workspace.day.setDate(QDate(2034,6,22))
    assert [r['id'] for r in workspace.rows]==[b.id]
    assert list(store.connection.iterdump())==snapshot


def test_queue_and_delivery_card_collect_more_than_one_page_in_same_order(store,workspace):
    from proof_queue_data import capture,rows
    for index in range(251):save(store,customer=f'과거 미확인 합성 {index}')
    snapshot=list(store.connection.iterdump());workspace.refresh();workspace.set_dashboard_filter('delivery')
    ids=[r['id'] for r in workspace.rows]
    assert len(ids)==251 and len(set(ids))==251
    assert workspace.dashboard.cards['delivery'].value.text()=='251건'
    assert workspace.dashboard.cards['delivery'].hint.text()=='지난 251\n선택일 0'
    assert capture(store,workspace.review_scope)==tuple(ids)
    assert [row['id'] for row in rows(store,tuple(ids))]==ids
    assert list(store.connection.iterdump())==snapshot


def test_delivery_changes_deletion_restore_and_other_cards_keep_legacy_rules(store,workspace):
    from delivery_storage import set_completed,read
    from shipping_dashboard import attach_context,project
    from regional_calendar import ordered
    from regional_dispatch import Policy
    from uni_data.proof_review import summaries
    record=save(store)
    future=save(store,request_date=DAY,loading_date='2034-06-22',loading_time='11:00',unloading_date='2034-06-22')
    policy=Policy(workspace.rules,workspace.clock(),workspace.rules_warning)
    legacy=store.list(on_date=DAY,dispatch_policy=policy);attach_context(store,legacy)
    proof=summaries(store,[r['id'] for r in legacy])
    for row in legacy:row['proof_status']=proof.get(row['id'],{})
    old=project(ordered(legacy,DAY,workspace.sort_mode,policy.now),DAY)
    new=collect(workspace)
    for key in ('dispatch','proof','schedule','closing'):
        assert [r['id'] for r in new[key]]==[r['id'] for r in old[key]]
    assert future.id in {r['id'] for r in new['dispatch']} and future.id not in {r['id'] for r in new['all']}
    set_completed(store,record,True,0);assert record.id not in {r['id'] for r in collect(workspace)['delivery']}
    set_completed(store,record,False,read(store,record.id)['revision'])
    assert record.id in {r['id'] for r in collect(workspace)['delivery']}
    store.set_trashed(record.id,record.version,True)
    assert record.id not in {r['id'] for r in collect(workspace)['delivery']}
    store.set_trashed(record.id,store.get(record.id).version,False)
    assert record.id in {r['id'] for r in collect(workspace)['delivery']}


def test_date_hold_keeps_confirmed_loading_but_never_creates_delivery_due(store,workspace):
    from io import BytesIO
    from hashlib import sha256
    from request_document import RequestPacket,SourceEvidence,PageEvidence
    from request_storage import RegistrationEvidence
    from PIL import Image
    stream=BytesIO();Image.new('RGB',(80,80),'white').save(stream,format='PNG');image=stream.getvalue()
    page=PageEvidence(0,80,80,0,image,(),())
    packet=RequestPacket((SourceEvidence('a'*32,'합성 날짜 근거.png','image/png',image,sha256(image).hexdigest(),(page,)),),{'engine':'synthetic','offline':True})
    record=Shipment(customer='날짜 근거 합성',shipping_company='jiwoo',loading_date=DAY,unloading_date='2034-06-20')
    trace=dict(kind='needs_review',reason='invalid_or_conflicting',value=record.unloading_date,reference_date=DAY,
        raw_values=['서로 다른 날짜'],interpreted_values=[record.unloading_date],origins=[],year_evidence=[])
    saved=store.register_request(record,RegistrationEvidence(packet,{'proposed':asdict(record),'date_provenance':{'unloading_date':trace}}))
    snapshot=list(store.connection.iterdump());groups=collect(workspace)
    row=next(r for r in groups['all'] if r['id']==saved.id)
    assert row['date_reasons']==('loading',) and saved.id not in {r['id'] for r in groups['delivery']}
    assert list(store.connection.iterdump())==snapshot


def test_missing_schedule_registration_focus_uses_existing_global_inquiry(store,workspace):
    record=save(store,loading_date='',loading_time='',unloading_date='')
    before=asdict(store.get(record.id));workspace.focus_registered(record)
    assert workspace.mode=='search' and workspace.current.id==record.id
    assert not workspace.day_scope_label.isVisible()
    assert asdict(store.get(record.id))==before


def test_card_and_date_switch_do_not_discard_unsaved_editor_memo(store,workspace,qapp):
    from shipping_ui import ShipmentEditor
    record=save(store,loading_date=DAY,unloading_date=DAY);workspace.refresh()
    editor=ShipmentEditor(store,record,workspace);workspace.editor=editor
    editor.memo.setPlainText('저장하지 않은 합성 메모')
    old_id=workspace.selected_id;old_day=workspace.day.date()
    workspace.set_dashboard_filter('delivery');workspace.day.setDate(old_day.addDays(1))
    assert workspace.dashboard_filter=='all' and workspace.day.date()==old_day
    assert workspace.selected_id==old_id and editor.memo.toPlainText()=='저장하지 않은 합성 메모'
    assert workspace.set_mode('search') is False and workspace.mode=='day'
    assert store.get(record.id).memo==''
    workspace.editor=None;editor.deleteLater();qapp.processEvents()


def test_failed_candidate_read_keeps_previous_card_and_rows(store,workspace,monkeypatch):
    import shipping_day_scope
    from shipping_store import ShippingError
    record=save(store,loading_date=DAY,unloading_date=DAY);workspace.refresh()
    def fail(*_):raise ShippingError('합성 읽기 실패')
    monkeypatch.setattr(shipping_day_scope,'collect',fail)
    workspace.set_dashboard_filter('delivery')
    assert workspace.dashboard_filter=='all' and [r['id'] for r in workspace.rows]==[record.id]
    workspace.day.setDate(QDate(2034,6,22))
    assert workspace.day.date()==QDate(2034,6,21)
