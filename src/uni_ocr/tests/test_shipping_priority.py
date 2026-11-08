from qa_company import synthetic_company
from copy import deepcopy
from dataclasses import asdict
import pytest
from shipping_arrival import arrival
from shipping_priority import ordered,morning_due,dispatch_state
from shipping_store import Shipment,ShippingStore

DAY='2026-11-10'


def row(identifier,**values):
    result=dict(id=identifier,status='active',shipment_type='general',urgent=False,created_at='same',
        registration_order=int(identifier) if identifier.isdigit() else 0,request_date=DAY,
        loading_date='',loading_time='',unloading_date='',unloading_time='',arrival_request='',
        loading_place='',unloading_place='',visit_date='',visit_start='',visit_end='',dispatch_day='',dispatch_clock='',
        dispatch_states=[{'state':'pending','excluded':0}])
    result.update(values);return result


@pytest.mark.parametrize('raw,expected,period',[
    ('오전 중',None,'am'),('오전 도착',None,'am'),('오전',None,'am'),('오후 중',None,'pm'),
    ('09:00까지',540,'am'),('11시 도착',660,'am'),('6시 하차',360,'am'),('1시 도착',780,'pm'),
    ('오전 9시~11시',540,'am'),('09:00~11:00 도착',540,'am'),('오전 9~10시',540,'am'),
    ('오전 11시~오후 1시',660,''),('오후 1시~2시',780,'pm'),('12시 도착',None,''),
    ('12:00',720,'pm'),('오전 불가',None,''),('오전 또는 오후',None,''),('25:00',None,''),
    ('09:00 또는 11:00',None,''),('오전 11시~9시',None,''),('',None,''),('전화 후 도착',None,'')])
def test_readonly_arrival_interpretation(raw,expected,period):
    value=row('1',arrival_request=raw);before=deepcopy(value)
    clock=arrival(value)
    assert (clock.minute,clock.period)==(expected,period)
    assert value==before


@pytest.mark.parametrize('raw,stored,expected,period',[
    ('','09:00',540,'am'),('오전 중','09:00',None,'am'),('오전 중','14:00',None,''),
    ('09:00 도착','10:00',None,'am'),('09:00 도착','14:00',None,''),
    ('09:00~11:00','10:00',540,'am'),('09:00~11:00','13:00',None,''),
    ('오후 중','09:00',None,''),('전화 후 도착','09:00',None,'')])
def test_conflicting_or_vague_text_never_invents_sort_clock(raw,stored,expected,period):
    result=arrival(row('1',arrival_request=raw,unloading_time=stored))
    assert (result.minute,result.period)==(expected,period)


def test_default_today_visit_arrival_tomorrow_am_then_dispatch_and_closed():
    values=[row('9',urgent=True,dispatch_day=DAY),row('8',status='completed',shipment_type='visit',visit_date=DAY,visit_start='07:00'),
        row('7',unloading_date='2026-11-11',arrival_request='오전 중',urgent=True),
        row('6',unloading_date='2026-11-11',arrival_request='11시 도착',urgent=True),
        row('5',unloading_date='2026-11-11',arrival_request='09:00까지'),
        row('4',unloading_date=DAY,arrival_request='오전 중',urgent=True),
        row('3',unloading_date=DAY,arrival_request='11시 도착',urgent=True),
        row('2',unloading_date=DAY,arrival_request='09:00 도착'),
        row('1',shipment_type='visit',visit_date=DAY,visit_start='08:00')]
    before=deepcopy(values);result=ordered(values,DAY)
    assert [r['id'] for r in result]==['1','2','3','4','5','6','7','9','8']
    assert result[4]['priority_label']=='오늘 배차 필요'
    assert values==before


def test_visits_use_start_time_and_unknown_visits_never_become_today():
    values=[row('3',shipment_type='visit',visit_date=DAY,urgent=True),
        row('2',shipment_type='visit',visit_date=DAY,visit_start='14:00',visit_end='15:00',urgent=True),
        row('1',shipment_type='visit',visit_date=DAY,visit_start='09:00',visit_end='11:00'),
        row('4',shipment_type='visit',visit_date='')]
    assert [r['id'] for r in ordered(values,DAY)]==['1','2','3','4']


def test_complete_na_excluded_and_missing_dispatch_tasks_are_not_morning_due():
    for states in ([{'state':'done','excluded':0}],[{'state':'na','excluded':0}],[{'state':'pending','excluded':1}],[]):
        value=row('1',unloading_date='2026-11-11',arrival_request='오전 중',dispatch_states=states)
        assert not morning_due(value,DAY)
    assert dispatch_state(row('1',dispatch_states=[{'state':'done','excluded':0},{'state':'pending','excluded':0}]))=='pending'


def test_other_preparation_requires_same_day_and_stable_registration_ties():
    values=[row('3',dispatch_day='2026-11-09'),row('2',dispatch_day=DAY),row('1',dispatch_day=DAY)]
    assert [r['id'] for r in ordered(values,DAY)]==['1','2','3']
    for mode in ('priority','arrival','registered'):
        equal=[row('2'),row('1')]
        assert [r['id'] for r in ordered(equal,DAY,mode)]==['1','2']


def test_arrival_and_registration_modes_keep_closed_last_without_mutating_data():
    values=[row('1',unloading_date='2026-11-11',arrival_request='10:00'),row('2',unloading_date=DAY,arrival_request='11:00'),
        row('3',unloading_date=DAY,arrival_request='09:00'),row('4',status='cancelled',unloading_date='2020-01-01')]
    assert [r['id'] for r in ordered(values,DAY,'arrival')]==['3','2','1','4']
    assert [r['id'] for r in ordered(values,DAY,'registered')]==['1','2','3','4']


def test_calendar_morning_membership_dedup_and_task_changes_are_readonly(tmp_path):
    store=ShippingStore(tmp_path/'synthetic.sqlite3')
    try:
        r=store.save(synthetic_company(Shipment(customer='합성 오전',unloading_date='2026-11-11',arrival_request='오전 중')))
        before=asdict(r);history=store.history(r.id);dump='\n'.join(store.connection.iterdump())
        rows=store.list(on_date=DAY)
        assert len(rows)==1 and rows[0]['morning_dispatch_on_date'] and rows[0]['date_reasons']==('morning_dispatch',)
        assert ordered(rows,DAY)[0]['priority_label']=='오늘 배차 필요'
        assert asdict(store.get(r.id))==before and store.history(r.id)==history and '\n'.join(store.connection.iterdump())==dump
        r.request_date=DAY;r.loading_date=DAY;r=store.save(synthetic_company(r))
        assert len(store.list(on_date=DAY))==1
        task=next(t for t in r.tasks if t.title=='배차 접수');task.state='done';r=store.save(synthetic_company(r))
        assert not store.list(on_date=DAY)[0]['morning_dispatch_on_date']
        r.request_date='';r.loading_date='';r=store.save(synthetic_company(r))
        assert not store.list(on_date=DAY)
        assert len(store.list(on_date='2026-11-11'))==1
    finally:store.close()


def test_manual_future_preparation_is_preserved_when_morning_rule_adds_day(tmp_path):
    store=ShippingStore(tmp_path/'synthetic.sqlite3')
    try:
        r=store.save(synthetic_company(Shipment(customer='합성 지정일',unloading_date='2026-11-11',arrival_request='오전 도착')))
        plan=store.save_dispatch_plan(r.id,'2026-11-12','15:00',shipment_version=r.version)
        history=store.dispatch_history(r.id);dump='\n'.join(store.connection.iterdump())
        rows=store.list(on_date=DAY)
        assert len(rows)==1 and rows[0]['morning_dispatch_on_date'] and rows[0]['dispatch_day']=='2026-11-12'
        assert store.dispatch_plan(r.id)==plan and store.dispatch_history(r.id)==history
        assert '\n'.join(store.connection.iterdump())==dump
    finally:store.close()


def test_unconfirmed_calendar_day_never_defaults_to_today():
    for day in ('','2026-02-30',None):
        assert not morning_due(row('1',unloading_date='2026-11-11',arrival_request='오전 중'),day)
        with pytest.raises(ValueError):ordered([row('1')],day)


def test_same_timestamp_registration_uses_insertion_order_not_uuid(tmp_path):
    store=ShippingStore(tmp_path/'synthetic.sqlite3')
    try:
        first=store.save(synthetic_company(Shipment(id='z-first',customer='합성 먼저',request_date=DAY)))
        second=store.save(synthetic_company(Shipment(id='a-second',customer='합성 나중',request_date=DAY)))
        # Synthetic collision: UUID lexical order is deliberately opposite to registration.
        store.connection.execute('UPDATE shipments SET created_at=?',('2026-11-10T09:00:00',))
        store.connection.commit()
        dump='\n'.join(store.connection.iterdump())
        for mode in ('priority','arrival','registered'):
            assert [r['id'] for r in ordered(store.list(on_date=DAY),DAY,mode)]==[first.id,second.id]
        assert '\n'.join(store.connection.iterdump())==dump
    finally:store.close()
