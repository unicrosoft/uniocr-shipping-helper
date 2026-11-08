from copy import deepcopy
from datetime import datetime
import pytest
from regional_dispatch import Policy
from dispatch_rules import defaults
from regional_calendar import ordered

D='2026-11-10';NOW=datetime(2026,11,10,12,0)


def row(name,**changes):
    value=dict(id=name,status='active',shipment_type='general',loading_date=D,loading_time='10:00',
        unloading_date=D,unloading_time='',arrival_request='15:00',visit_date='',visit_start='',
        loading_place=defaults().daeso,unloading_place='경기 수원시 합성로1',urgent=False,
        created_at='2026-11-01T08:00:00+09:00',registration_order=1,
        dispatch_states=[{'state':'pending','excluded':False}],dispatch_date_holds=())
    value.update(changes);return value


def sort(values):
    from regional_calendar import annotate
    annotated=[]
    for value in values:
        value=deepcopy(value);annotate(value,None,Policy(defaults(),NOW));annotated.append(value)
    return ordered(annotated,D,'priority',NOW)


def test_dates_then_visit_normal_and_afternoon_next_day_groups():
    data=[row('night15',loading_time='15:00',unloading_date='2026-11-11'),
          row('normal17',loading_time='17:00'),row('visit11',shipment_type='visit',visit_date=D,visit_start='11:00'),
          row('earlier',loading_date='2026-11-09',loading_time='18:00',unloading_date=D),
          row('night13',loading_time='13:00',unloading_date='2026-11-11'),
          row('normal09',loading_time='09:00'),row('later',loading_date='2026-11-11'),
          row('visit08',shipment_type='visit',visit_date=D,visit_start='08:00')]
    before=deepcopy(data)
    assert [r['id'] for r in sort(data)]==['earlier','visit08','visit11','normal09','normal17','night13','night15','later']
    assert data==before


def test_unknown_clocks_follow_known_clocks_within_each_group_and_unknown_dates_last():
    data=[row('unknown-date',loading_date='',loading_time='01:00'),row('normal-unknown',loading_time=''),
        row('night',loading_time='13:00',unloading_date='2026-11-11'),
        row('visit-unknown',shipment_type='visit',visit_date=D,visit_start=''),
        row('normal',loading_time='23:00'),row('visit',shipment_type='visit',visit_date=D,visit_start='23:00')]
    result=sort(data)
    assert [r['id'] for r in result]==['visit','visit-unknown','normal','normal-unknown','night','unknown-date']
    assert '상차일 확인 필요' in result[-1]['sort_gaps']
    assert '방문시간 확인 필요' in next(r for r in result if r['id']=='visit-unknown')['sort_gaps']


@pytest.mark.parametrize('clock,unload,overnight',[('11:59','2026-11-11',False),('12:00','2026-11-11',True),
    ('13:00',D,False),('13:00','2026-11-12',False),('','2026-11-11',False),('오후 중','2026-11-11',False)])
def test_overnight_requires_confirmed_afternoon_and_exact_next_calendar_day(clock,unload,overnight):
    result=sort([row('case',loading_time=clock,unloading_date=unload)])[0]
    assert result['sort_overnight'] is overnight
    assert result['loading_time']==clock and result['unloading_date']==unload


def test_uncertain_year_is_not_promoted_to_dated_or_overnight_group():
    data=[row('held-loading',dispatch_date_holds=('loading_date',)),
          row('held-unloading',loading_time='13:00',unloading_date='2026-11-11',dispatch_date_holds=('unloading_date',)),
          row('confirmed',loading_time='14:00',unloading_date='2026-11-11')]
    result=sort(data)
    assert [r['id'] for r in result]==['held-unloading','confirmed','held-loading']
    assert not result[0]['sort_overnight'] and '하차일 확인 필요' in result[0]['sort_gaps']


def test_equal_conditions_keep_registration_order_regardless_of_input_order_urgency_or_dispatch():
    data=[row('third',urgent=True,registration_order=3),row('first',registration_order=1),
          row('second',registration_order=2,dispatch_states=[{'state':'done','excluded':False}])]
    assert [r['id'] for r in sort(data)]==['first','second','third']


def test_closed_cases_remain_last_under_existing_rule():
    data=[row('cancelled',status='cancelled',loading_date='2026-11-01',registration_order=1),
          row('active',loading_date='2026-11-20'),row('completed',status='completed',registration_order=2)]
    result=sort(data)
    assert [r['id'] for r in result]==['active','cancelled','completed']
    assert all(not r['sort_gaps'] for r in result if r['status']!='active')


def test_overdue_warning_and_decision_remain_independent_of_display_order():
    from regional_calendar import annotate
    data=[row('later-due',loading_time='16:00'),row('early-complete',loading_time='09:00',dispatch_states=[{'state':'done','excluded':False}])]
    for value in data:annotate(value,None,Policy(defaults(),NOW))
    decision=deepcopy([r['regional_result'] for r in data]);original=deepcopy(data)
    for mode in ('priority','arrival','registered'):
        result=ordered(data,D,mode,NOW)
        assert {r['id']:r['regional_result'] for r in result}=={r['id']:r['regional_result'] for r in data}
        assert next(r for r in result if r['id']=='later-due')['priority_label']=='배차 시각 경과'
    assert [r['id'] for r in ordered(data,D,'priority',NOW)]==['early-complete','later-due']
    assert data==original and [r['regional_result'] for r in data]==decision


def test_unknown_visit_date_does_not_use_old_loading_date_or_make_a_shared_visit_group():
    data=[row('unknown-first',loading_date='',registration_order=1),
        row('unknown-visit',shipment_type='visit',visit_date='',visit_start='08:00',registration_order=2),
        row('confirmed',loading_time='23:00')]
    result=sort(data)
    assert [r['id'] for r in result]==['confirmed','unknown-first','unknown-visit']
    assert '방문일 확인 필요' in result[-1]['sort_gaps']


@pytest.mark.parametrize('loading,unloading',[('2026-11-30','2026-12-01'),('2026-12-31','2027-01-01')])
def test_confirmed_calendar_day_boundary_is_used_without_estimation(loading,unloading):
    value=row('boundary',loading_date=loading,unloading_date=unloading,loading_time='13:00')
    result=sort([value])[0]
    assert result['sort_overnight'] and result['loading_date']==loading and result['unloading_date']==unloading


@pytest.mark.parametrize('value',['','오후 중','13시','13:00~14:00','25:00','09:99'])
def test_unconfirmed_loading_clock_is_never_made_precise(value):
    result=sort([row('unknown',loading_time=value,unloading_date='2026-11-11')])[0]
    assert not result['sort_overnight'] and result['loading_time']==value
    assert '상차시간 확인 필요' in result['sort_gaps']
