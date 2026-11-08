from copy import deepcopy
from dataclasses import replace
from datetime import datetime
import pytest
from dispatch_rules import defaults,decode,encode,validate
from regional_dispatch import evaluate,adjust_to_work
from dispatch_regions import recognize

NOW=datetime(2026,11,9,8,30)

def row(**values):
    return dict(status='active',shipment_type='general',loading_place='충북 음성군 대소면 합성 공장',
        unloading_place='경기도 수원시 합성로 1',loading_date='',loading_time='',unloading_date='2026-11-09',
        unloading_time='',arrival_request='15:00까지',dispatch_states=[{'state':'pending','excluded':False}],**values)

def change(**values):
    result=row();result.update(values);return result


@pytest.mark.parametrize('place,province',[('충청북도 음성군 대소면','충북'),('경기도수원시 합성로1','경기'),
    ('서울특별시 강남구 합성로','서울'),('전북특별자치도 전주시 합성로','전북'),('경기도 광주시 합성로1','경기')])
def test_stated_provinces(place,province):assert recognize(place).province==province

@pytest.mark.parametrize('place',['','공장','기본 상차지','서울상사','서울 경기도 경유','광주시'])
def test_ambiguous_places_do_not_become_confirmed_origin(place):assert not recognize(place).province


@pytest.mark.parametrize('place,arrival,expected',[
    ('충북 청주시 합성로1','15:00','11:00'),('경기 수원시 합성로1','15:00까지','10:00'),
    ('서울특별시 강남구 합성로1','오후 중','')])
def test_initial_regions_and_vague_time(place,arrival,expected):
    value=change(unloading_place=place,arrival_request=arrival);original=deepcopy(value)
    result=evaluate(value,defaults(),NOW)
    assert result.clock==expected and value==original
    if expected:assert result.travel_minutes in (120,180) and result.inferred_loading
    else:assert not result.inferred_loading


def test_explicit_loading_uses_two_hours_and_safe_sixteen_rule():
    value=change(loading_date='2026-11-09',loading_time='11:00')
    result=evaluate(value,defaults(),NOW)
    assert (result.day,result.clock)==('2026-11-09','09:00') and not result.conflict
    value['loading_time']='16:00';result=evaluate(value,defaults(),NOW)
    assert result.clock=='11:00' and result.conflict and any('안전 권장' in s for s in result.reasons)
    assert value['loading_time']=='16:00'


@pytest.mark.parametrize('raw,expected', [('12:30','11:59'),('07:00','17:59'),('18:00','17:59'),('13:00','13:00')])
def test_work_and_lunch_previous_available_minute(raw,expected):
    result,reason=adjust_to_work(datetime.fromisoformat('2026-11-09T'+raw),defaults())
    assert result.strftime('%H:%M')==expected
    assert result.date().isoformat()==('2026-11-08' if raw=='07:00' else '2026-11-09')
    assert bool(reason)==(raw!='13:00')


@pytest.mark.parametrize('province',['전남','전북','경북','경남'])
def test_overnight_regions_use_confirmed_loading_not_entire_overnight_as_driving(province):
    value=change(unloading_place=province+' 합성시 합성로1',loading_date='2026-11-09',loading_time='16:00',
        unloading_date='2026-11-10',arrival_request='오전 중')
    result=evaluate(value,defaults(),NOW)
    assert (result.day,result.clock)==('2026-11-09','11:00') and result.travel_minutes is None and not result.inferred_loading
    value['loading_date']=value['loading_time']='';result=evaluate(value,defaults(),NOW)
    assert result.day=='2026-11-09' and not result.clock and not result.inferred_loading


def test_long_distance_same_day_is_a_warning_not_impossibility():
    result=evaluate(change(unloading_place='전남 화순군 합성로1',loading_date='2026-11-09',loading_time='11:00'),defaults(),NOW)
    assert result.clock=='09:00' and not result.conflict
    assert any('당일 하차 요청 예외' in s for s in result.warnings)


def test_missing_origin_or_unknown_travel_never_generates_reverse_loading():
    for update in ({'loading_place':''},{'loading_place':'경기도 성남시 합성로1'}, {'unloading_place':'전남 화순군 합성로1'}):
        result=evaluate(change(**update),defaults(),NOW)
        assert not result.clock and not result.inferred_loading and result.status=='insufficient'


@pytest.mark.parametrize('state,status',[('done','received'),('na','unnecessary')])
def test_received_and_unnecessary_have_no_new_dispatch(state,status):
    result=evaluate(change(dispatch_states=[{'state':state,'excluded':False}]),defaults(),NOW)
    assert result.status==status and not result.day and not result.clock


def test_visit_and_unconfirmed_year_are_excluded_from_calculation():
    assert evaluate(change(shipment_type='visit'),defaults(),NOW).status=='unnecessary'
    result=evaluate(change(loading_date='2026-11-09',loading_time='16:00',dispatch_date_holds=('unloading_date',)),defaults(),NOW)
    assert not result.day and not result.clock and not result.inferred_loading and not result.conflict


def test_recompute_changes_time_and_status_without_any_mutation():
    value=change(loading_date='2026-11-09',loading_time='11:00');before=deepcopy(value)
    early=evaluate(value,defaults(),NOW);late=evaluate(value,defaults(),datetime(2026,11,9,9,1))
    assert early.status=='today' and late.status=='due' and value==before
    changed=change(loading_date='2026-11-09',loading_time='16:00')
    assert evaluate(changed,defaults(),NOW).clock=='11:00'


def test_range_upper_bound_and_scheduled_time_are_not_confused_with_sort_start():
    result=evaluate(change(arrival_request='13:00~15:00'),defaults(),NOW)
    assert result.clock=='10:00' and result.inferred_loading.endswith('12:00')
    result=evaluate(change(arrival_request='오전 중',unloading_time='10:00'),defaults(),NOW)
    assert result.inferred_loading.endswith('07:00')
    result=evaluate(change(arrival_request='09:00',unloading_time='10:00'),defaults(),NOW)
    assert not result.inferred_loading and not result.clock


def test_all_rules_roundtrip_and_custom_lead_hours_and_route_change_results():
    rules=defaults();assert decode(encode(rules))==rules
    custom=replace(rules,lead=60,work_start=480)
    assert evaluate(change(loading_date='2026-11-09',loading_time='11:00'),custom,NOW).clock=='10:00'
    custom=replace(rules,routes=tuple(replace(r,maximum=120) if r.region=='경기' else r for r in rules.routes))
    assert evaluate(row(),custom,NOW).clock=='11:00'
    with pytest.raises(ValueError):validate(replace(rules,lunch_end=rules.lunch_start))
    with pytest.raises(ValueError):validate(replace(rules,lead=-1))
    assert not evaluate(row(),None,NOW).clock
