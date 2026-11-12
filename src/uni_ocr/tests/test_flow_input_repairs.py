"""Narrow input-boundary regressions found in the synthetic integrated workflow."""
from dataclasses import asdict
from copy import deepcopy
import pytest
from request_classification import classify,date_value
from test_request_document import packet
from test_request_layout import form
from shipping_store import Shipment,Item
from uni_data.proof_comparison import compare


@pytest.mark.parametrize('value,expected',[
    ('2026-11-1211:00',('2026-11-12','11:00')),
    ('2026-11-1215:00',('2026-11-12','15:00')),
    ('2026-02-2800:00',('2026-02-28','00:00')),
    ('2028-02-2923:59',('2028-02-29','23:59')),
    ('2026-11-12 11:00',('2026-11-12','11:00')),
    ('2026-11-121:00',('','')),  # Day 1 / 21:00 or day 12 / 01:00.
    ('2026-11-311:00',('','')),  # November 3 / 11:00 is the only valid split.
    ('2026-02-2911:00',('','')),
    ('2026-11-1224:00',('','')),
    ('2026-11-1211:60',('','')),
    ('2026-11-1211:0',('','')),
    ('2026-11-1211:00 도착',('','')),
    ('2026-11-12오후1시',('','')),
])
def test_only_unique_fixed_width_joined_datetime_is_proposed(value,expected):
    assert date_value(value)==expected


def test_explicit_joined_schedules_do_not_create_an_arrival_request_or_edit_words():
    source=packet(['상차일:2026-11-1211:00','하차일:2026-11-1215:00'])
    before=deepcopy(source);draft=classify(source);r=draft.record
    assert (r.loading_date,r.loading_time,r.unloading_date,r.unloading_time)==('2026-11-12','11:00','2026-11-12','15:00')
    assert r.arrival_request=='' and source==before
    assert draft.candidates['loading_date'][0].value=='2026-11-1211:00'


@pytest.mark.parametrize('value,kind', [('용차 1톤 카고','hired'),('자차 5톤','own'),('자차 또는 용차','unknown'),('용차 미정','unknown')])
def test_explicit_vehicle_literal_and_only_unambiguous_transport(value,kind):
    source=packet(['차량: '+value]);draft=classify(source)
    assert draft.record.vehicle==value and draft.record.transport==kind
    assert source.sources[0].pages[0].words==source.sources[0].pages[0].original_words


def test_vehicle_caption_in_remarks_never_becomes_another_field():
    draft=classify(packet(['특이사항: 차량: 용차 1톤 카고로 변경 가능 여부 확인']))
    assert draft.record.vehicle=='' and draft.record.transport=='unknown'
    assert draft.record.special=='차량: 용차 1톤 카고로 변경 가능 여부 확인'


def test_multiline_special_preserves_ocr_literal_and_evidence_indices():
    source=form([('특이사항: 지게차 상차',70,100),('파레트 적재 후 전표 전달',70,150),('샘플 2개 준비',70,200),('상차지: 합성 상차장',70,250)])
    before=deepcopy(source);draft=classify(source);r=draft.record
    assert r.special=='지게차 상차\n파레트 적재 후 전표 전달\n샘플 2개 준비'
    assert r.loading_place=='합성 상차장' and source==before
    evidence=draft.candidates['special'][0]
    assert len({source.sources[0].pages[0].words[i].line for i in evidence.words})==3
    assert '\n파레트 적재 후 전표 전달' in evidence.raw_line


@pytest.mark.parametrize('boundary',[
    '연락처: 010-0000-0000','합성 담당 010-0000-0000','sample@example.invalid',
    '품목 수량 단위','종이컵 | 24 | 박스','다른항목: 연결 금지',
])
def test_special_stops_at_contact_caption_and_table_boundaries(boundary):
    source=form([('특이사항: 취급 주의',70,100),(boundary,70,150),('경계 뒤 문장',70,200)])
    assert classify(source).record.special=='취급 주의'


@pytest.mark.parametrize('x,y',[(70,500),(800,150)])
def test_special_does_not_collect_far_or_another_column(x,y):
    assert classify(form([('특이사항: 취급 주의',70,100),('별도 문장',x,y)])).record.special=='취급 주의'


def test_label_on_one_line_and_indented_multiline_value():
    source=form([('특이사항:',30,100),('취급 주의',30,140),('전표 전달',30,180)])
    assert classify(source).record.special=='취급 주의\n전표 전달'


@pytest.mark.parametrize('boundary',['010-0000-0000','합성담당 010-0000-0000','품목 수량 단위'])
def test_empty_special_caption_never_pairs_with_a_contact_or_table(boundary):
    assert classify(form([('특이사항:',30,100),(boundary,30,140)])).record.special==''


def test_explicit_vehicle_respects_an_approved_label_role(tmp_path):
    from shipping_store import ShippingStore
    store=ShippingStore(tmp_path/'synthetic.db')
    try:
        rule=store.approve_dictionary('label','차량','special')
        draft=classify(packet(['차량: 용차 1톤 카고']),store.dictionary_entries())
        assert draft.record.vehicle=='' and draft.record.transport=='unknown'
        assert draft.record.special=='용차 1톤 카고' and draft.candidates['special'][0].dictionary_ids==(rule.id,)
    finally:store.close()


def proof_pages(lines):
    page=packet(lines).sources[0].pages[0]
    return [dict(index=0,words=[asdict(w) for w in page.words])]


def test_clear_pallet_slip_short_labels_stay_literal_unconfirmed_candidates():
    pages=proof_pages(['파레트 전표','파레트 종류: AJ','규격: 1100x1100','수량: 1'])
    original=deepcopy(pages);record=Shipment(items=[Item('컵','24','박스')]);before=deepcopy(record)
    result=compare(record,pages,kind='pallet_slip')
    fields={f['field']:f for f in result['fields']}
    assert fields['파레트 규격']['actual']=='1100x1100' and fields['파레트 수량']['actual']=='1'
    assert all(fields[k]['state']=='확인 필요' and not fields[k]['expected'] for k in ('파레트 종류','파레트 규격','파레트 수량'))
    assert pages==original and record==before


@pytest.mark.parametrize('kind',['statement','receipt'])
def test_short_product_quantity_is_never_reclassified_as_pallet(kind):
    result=compare(Shipment(items=[Item('컵','24','박스')]),proof_pages(['파레트 전표','품목명: 컵 | 규격: 6.5온스 | 수량: 24']),kind=kind)
    assert not any(f['field'].startswith('파레트') for f in result['fields'])


def test_mixed_item_section_stops_short_pallet_aliases_until_explicit_context_returns():
    pages=proof_pages(['파레트 전표','규격: 1100x1100','수량: 1','품목명: 컵','규격: 6.5온스','수량: 24'])
    result=compare(Shipment(),pages,kind='pallet_slip')
    assert [f['actual'] for f in result['fields'] if f['field']=='파레트 수량']==['1']
    assert [f['actual'] for f in result['fields'] if f['field']=='파레트 규격']==['1100x1100']


def test_short_pallet_labels_without_clear_context_require_raw_review():
    result=compare(Shipment(),proof_pages(['규격: 6.5온스','수량: 24']),kind='pallet_slip')
    assert not any(f['field'].startswith('파레트') for f in result['fields'])


def test_explicit_pallet_label_inside_an_item_row_does_not_reopen_short_alias_context():
    result=compare(Shipment(),proof_pages(['파레트 전표','품목명: 컵 | 파레트 종류: AJ','규격: 6.5온스','수량: 24']),kind='pallet_slip')
    assert not any(f['field'] in ('파레트 규격','파레트 수량') for f in result['fields'])
