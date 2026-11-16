from dataclasses import replace
import pytest
from design_state import DesignState,Origin

def origin(page=0,indices=(1,),text='QA-하차처',fingerprint='page-a'):
    return Origin('synthetic-request',page,'used',indices,tuple(((10,10),(80,10),(80,40),(10,40)) for _ in indices),text,fingerprint,'주의사항')
def ready(existing='',grouped=False):
    m=DesignState(existing,grouped);m.page_fingerprint='page-a';m.select(origin());return m

def test_empty_selection_is_disabled_without_touching_existing_field():
    m=DesignState('원래 하차지')
    with pytest.raises(ValueError):m.prepare()
    assert m.field_value==m.initial_value=='원래 하차지' and not m.pending_assignments

def test_selection_candidate_apply_and_final_saved_boundary_are_separate():
    m=ready();raw=m.candidate_origin;m.edit_candidate('QA-사용자 보정 하차지')
    assert m.field_value==m.initial_value=='' and raw.text=='QA-하차처'
    m.apply(m.prepare())
    assert m.field_value=='QA-사용자 보정 하차지' and m.initial_value==''
    assert m.pending_assignments[-1]['text']==raw.text and m.pending_assignments[-1]['word_indices']==raw.word_indices
    assert m.pending_assignments[-1]['applied_value']==m.field_value

def test_replacement_requires_confirmation_and_cancellation_preserves_inputs():
    m=ready('기존 하차지');intent=m.prepare()
    with pytest.raises(ValueError):m.apply(intent)
    assert m.field_value=='기존 하차지' and m.candidate=='QA-하차처'
    m.apply(intent,True);assert m.field_value=='QA-하차처' and m.pending_assignments[-1]['before']=='기존 하차지'

def test_same_phrase_on_different_pages_or_positions_keeps_distinct_origins():
    a=origin();b=origin(page=1,fingerprint='page-b');c=origin(indices=(3,))
    assert len({a,b,c})==3
    m=ready();m.edit_candidate('수정');m.page_fingerprint='page-b';m.select(b)
    assert m.stale and m.candidate=='수정'
    with pytest.raises(ValueError):m.prepare()
    m.refresh_candidate();assert m.prepare().origin.page==1

def test_multiline_text_is_not_silently_completed_or_joined():
    m=ready();text='QA-장소\n합성시 시험로 123';m.select(origin(indices=(1,2),text=text))
    m.apply(m.prepare());assert m.field_value==text and m.pending_assignments[-1]['text']==text

def test_cancel_selection_never_changes_the_form_or_original_origin():
    m=ready('기존');raw=m.candidate_origin;m.edit_candidate('수정 후보');m.cancel_selection()
    assert m.field_value=='기존' and m.candidate=='' and raw.text=='QA-하차처'

def test_source_failure_and_changed_ocr_fingerprint_prevent_apply():
    m=ready();m.edit_candidate('보정');m.page_available=False
    with pytest.raises(ValueError):m.prepare()
    assert m.candidate=='보정' and not m.pending_assignments
    m.page_available=True;m.page_fingerprint='new-ocr'
    with pytest.raises(ValueError):m.prepare()

def test_scope_context_and_form_changes_invalidate_a_confirmation_intent():
    m=ready('이전',True);intent=m.prepare();m.revision+=1
    with pytest.raises(ValueError):m.apply(intent,True)
    assert m.field_value=='이전' and m.other_value=='QA-다른 출고의 기존 하차지'
    m.revision-=1;m.field_value='확인 중 수정'
    with pytest.raises(ValueError):m.apply(intent,True)

def test_group_apply_only_records_current_members_without_dispatch_or_closing():
    m=ready(grouped=True);m.apply(m.prepare());entry=m.pending_assignments[-1]
    assert len(entry['members'])==2 and entry['context']=='review-a'
    assert m.other_value=='QA-다른 출고의 기존 하차지'
    assert m.dispatch_state==m.close_state=='pending'

def test_conflicting_row_candidates_need_explicit_confirmation():
    m=ready(grouped=True);m.conflicting=True;intent=m.prepare()
    with pytest.raises(ValueError):m.apply(intent)
    m.apply(intent,True);assert len(m.pending_assignments)==1

def test_unsaved_context_transition_stays_until_explicit_discard():
    m=ready();m.edit_candidate('미저장');assert not m.change_context('other',('다른 품목',),existing='B 장소')
    assert m.context=='review-a' and m.candidate=='미저장'
    assert m.change_context('other',('다른 품목',),existing='B 장소',discard=True)
    assert m.field_value=='B 장소' and not m.selection and not m.pending_assignments

@pytest.mark.parametrize('bad',[replace(origin(),word_indices=()),replace(origin(),source_id='foreign'),replace(origin(),word_indices=(-1,))])
def test_invalid_word_reference_does_not_apply(bad):
    m=ready();m.select(bad)
    with pytest.raises(ValueError):m.prepare()

def test_long_candidate_keeps_all_text_without_mutating_raw_selection():
    m=ready();text='QA-긴 하차지 '+('원문 대조 '*200);m.edit_candidate(text);m.apply(m.prepare())
    assert m.field_value==text and m.pending_assignments[-1]['text']=='QA-하차처'
