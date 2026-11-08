from dataclasses import replace
from datetime import datetime
import pytest
from dispatch_rules import defaults
from dispatch_request import recommended_origin,request_text
from regional_dispatch import evaluate
from shipping_store import Shipment,Item,ShippingError


@pytest.mark.parametrize('address',[defaults().daeso,defaults().sinnaero])
def test_both_confirmed_origins_use_eumseong_rule_and_exact_request_address(address):
    record=Shipment(customer='합성',loading_place=address,unloading_place='경기도 수원시 합성로 1',
        unloading_date='2026-11-10',arrival_request='15:00까지',items=[Item('합성','2','박스')])
    result=evaluate(record,defaults(),datetime(2026,11,10,8,30))
    assert result.clock=='10:00' and result.travel_minutes==180
    assert '상차지: '+address in request_text(record)


def test_changing_default_candidate_never_rewrites_confirmed_original_place():
    original=Shipment(loading_place='충북 음성군 합성로 2',items=[Item('상조 용품')])
    custom=replace(defaults(),sinnaero='충북 음성 신내로 64-15')
    assert not recommended_origin(original.items,custom,original.loading_place)
    assert original.loading_place=='충북 음성군 합성로 2'
    assert recommended_origin(original.items,custom)==custom.sinnaero


@pytest.mark.parametrize('address',['','음성','충북 음성'])
def test_missing_exact_address_never_copies_province_as_loading_place(address):
    with pytest.raises(ShippingError,match='상차지'):request_text(Shipment(loading_place=address))


def test_visit_excludes_request_copy_and_request_preserves_ranges_notes_without_inference():
    with pytest.raises(ShippingError):request_text(Shipment(shipment_type='visit',loading_place=defaults().daeso))
    record=Shipment(loading_place=defaults().daeso,arrival_request='오전 중',special='파렛트 적재\n2차 하차',
        items=[Item('합성','10','박스','규격 A','품목 비고')])
    text=request_text(record)
    assert '도착 요청: 오전 중' in text and '상차 예정: 미정' in text and record.special in text
    assert '규격 A' in text and '품목 비고' in text and not record.loading_date
