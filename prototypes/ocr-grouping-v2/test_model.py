"""Proposal contracts only. Tests use no production OCR, DB or shipping rules."""
from copy import deepcopy
from dataclasses import replace
import pytest
from model import Review,ActualPallets,RAW_HAND,RAW_RANGE,RAW_SPECIAL


def protect(m):
    return deepcopy((m.rows,m.actual,m.dispatch_state,m.receipt_state,m.pallet_close_state,m.existing_manual,m.existing_history))


def test_three_pallet_stages_and_request_example_are_independent():
    m=Review();before=protect(m)
    assert len(m.chosen)==2 and m.printed_boxes==m.total_boxes==864 and m.printed_pallets==12
    assert m.approved_pallets is None and m.actual is None
    m.confirm_group();m.approve_pallets()
    assert m.approved_pallets==12 and m.actual is None
    assert '파레트 : AJ 12p' in m.request_example()
    assert protect(m)==before


def test_source_quantity_stays_explicit_when_user_uses_a_different_request_quantity():
    m=Review();m.confirm_group();m.edit_pallets('10');m.approve_pallets()
    assert m.printed_pallets==12 and m.approved_pallets==10 and m.actual is None
    assert 'AJ 10p' in m.request_example()
    m.edit_pallets('11')
    assert m.approved_pallets==10 and 'AJ 10p' in m.request_example()
    assert '파레트 입력 변경 미적용' in m.warnings()
    m.approve_pallets();assert m.approved_pallets==11
    m.approve_pallets();assert m.approved_pallets is None and m.printed_pallets==12


@pytest.mark.parametrize('invalid',['','0','-1','abc','5+3'])
def test_invalid_pallet_input_never_approves(invalid):
    m=Review();m.edit_pallets(invalid)
    with pytest.raises(ValueError):m.approve_pallets()
    assert m.approved_pallets is None and m.printed_pallets==12


def test_actual_quantity_requires_a_separate_existing_evidence_snapshot():
    actual=ActualPallets(11,'QA-별도 증빙 확인 예시');m=Review(actual=actual);m.confirm_group();m.approve_pallets()
    assert m.actual==actual and m.approved_pallets==12
    assert any('실제 11판' in w for w in m.warnings())
    assert m.pallet_close_state=='pending'


def test_handwriting_needs_interpretation_and_same_dispatch_confirmation():
    m=Review();before=protect(m)
    assert m.total_boxes==864 and m.hand is None
    m.edit_hand('합성 추가컵','5','QA-사용자 판독 확인')
    with pytest.raises(ValueError):m.apply_hand()
    m.hand_checked=True;m.apply_hand()
    assert m.total_boxes==869 and m.printed_boxes==864 and m.hand.raw==RAW_HAND
    assert m.hand.source=='수기 문구 · 원문 하단'
    assert m.printed_pallets==12 and m.actual is None
    assert '[사용자 확인 수기 추가]' in m.request_example()
    assert protect(m)==before


def test_handwritten_edit_is_explicit_and_cancel_reverts_only_the_edit_or_addition():
    m=Review();m.hand_checked=True;m.apply_hand()
    m.edit_hand('수정 합성 추가컵','6','검수 메모 변경')
    assert m.total_boxes==869 and not m.hand_checked
    m.cancel_hand_edit();assert (m.hand_name,m.hand_boxes)==('합성 추가컵','5') and m.total_boxes==869
    m.edit_hand('수정 합성 추가컵','6','확인');m.hand_checked=True;m.apply_hand()
    assert m.total_boxes==870 and m.hand.name=='수정 합성 추가컵'
    m.remove_hand();assert m.total_boxes==864 and m.hand is None and m.hand_boxes=='6'
    assert m.rows[0].boxes==648 and m.rows[1].boxes==216


def test_candidate_destination_link_does_not_complete_an_address():
    m=Review();assert m.linked_destination is None
    m.link_destination();assert m.linked_destination=='QA-하차처-가상지점'
    assert '상세 주소 : 확인 필요' in m.request_example()
    m.edit_destination('QA-사용자 수정 장소')
    assert m.linked_destination is None and m.destination_input=='QA-사용자 수정 장소'
    assert '하차지 : 후보 연결 확인 필요' in m.request_example()


def test_date_range_is_never_split_and_typed_schedule_is_not_yet_approved():
    m=Review();before=protect(m)
    assert all(not v for v in m.schedule_input.values()) and m.approved_schedule is None
    assert RAW_RANGE in m.request_example() and '상차 예정 : 확인 필요' in m.request_example()
    m.schedule_input['loading_date']='2034-11-17'
    assert '상차 예정 : 2034-11-17' not in m.request_example()
    m.approve_schedule();assert '상차 예정 : 2034-11-17 / 시각 미정' in m.request_example()
    assert '하차 예정 : 확인 필요' in m.request_example()
    m.schedule_input['loading_date']='2034-11-18'
    assert '일정 수정 입력 미적용' in m.warnings()
    m.approve_schedule();assert m.approved_schedule['loading_date']=='2034-11-18'
    m.approve_schedule();assert m.approved_schedule is None and m.schedule_input['loading_time']==''
    assert protect(m)==before


def test_source_row_selection_retains_unselected_source_and_typed_corrections():
    m=Review();rows=m.rows;m.confirm_group();m.link_destination();m.approve_pallets()
    m.edit_destination('QA-보존할 장소');m.link_destination();m.select('row-b',False)
    assert len(m.rows)==2 and m.rows==rows and m.total_boxes==648 and m.printed_pallets==9
    assert not m.group_confirmed and m.approved_pallets is None and m.linked_destination is None
    assert m.destination_input=='QA-보존할 장소'
    m.select('row-a',False);assert not m.chosen
    with pytest.raises(ValueError):m.confirm_group()
    m.select('row-a',True);m.select('row-b',True);assert m.total_boxes==864


@pytest.mark.parametrize('field,value',[('destination','QA-다른 하차지'),('date_range','11/20'),('vehicle','1톤 용차')])
def test_conflicting_conditions_are_not_silently_grouped(field,value):
    seed=Review();other=replace(seed.rows[1],**{field:value});m=Review(rows=(seed.rows[0],other))
    with pytest.raises(ValueError):m.confirm_group()
    assert not m.group_confirmed and len(m.rows)==2 and m.total_boxes==864


def test_special_instruction_and_existing_manual_history_are_preserved():
    m=Review();before=protect(m);m.confirm_group();m.approve_pallets();m.hand_checked=True;m.apply_hand()
    text=m.request_example()
    assert RAW_SPECIAL in text and 'QA-파레트 전표처리' in text
    assert all(word not in text for word in ('전표 발행','전표 전달','전표 회수'))
    assert protect(m)==before and m.dispatch_state==m.receipt_state==m.pallet_close_state=='pending'
