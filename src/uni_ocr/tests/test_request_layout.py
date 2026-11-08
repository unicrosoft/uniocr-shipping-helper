from dataclasses import replace
import pytest
from core import Word
from request_classification import classify
from test_request_document import packet


def form(blocks):
    original=packet([]);words=[]
    for line,(text,x,y) in enumerate(blocks):
        for order,token in enumerate(text.split()):
            width=len(token)*13
            words.append(Word(token,((x,y),(x+width,y),(x+width,y+26),(x,y+26)),line,order,.96))
            x+=width+13
    page=replace(original.sources[0].pages[0],words=tuple(words),original_words=tuple(words))
    return replace(original,sources=(replace(original.sources[0],pages=(page,)),))


def test_table_labels_and_values_in_different_ocr_blocks_fill_both_columns():
    source=form([('거래처명',30,100),('합성상사',250,100),('수신인',800,100),('가상담당',1050,100),
                 ('상차일',30,180),('2026-10-30',250,180),('하차일',800,180),('2026-10-31',1050,180),
                 ('도착 요청시간',30,260),('오전 중',250,260),('운송 구분',800,260),('용차',1050,260),
                 ('특이사항',30,340),('취급 주의',250,340)])
    r=classify(source).record
    assert (r.customer,r.recipient,r.loading_date,r.unloading_date)==('합성상사','가상담당','2026-10-30','2026-10-31')
    assert r.arrival_request=='오전 중' and r.transport=='hired' and r.special=='취급 주의'


def test_letter_spaced_builtin_labels_and_date_suffixes_are_supported():
    r=classify(packet(['거 래 처 명 : 합성A','수 신 인 : 가상수신','상 차 일 자 : 2026-10-30',
        '하 차 일 자 : 2026-10-31','도 착 요 청 시 간 : 10:30까지','운 송 구 분 : 자차','특 이 사 항 : 가상 주의'])).record
    assert r.customer=='합성A' and r.recipient=='가상수신'
    assert r.loading_date=='2026-10-30' and r.unloading_date=='2026-10-31'
    assert r.arrival_request=='10:30까지' and r.transport=='own' and r.special=='가상 주의'


def test_label_only_block_pairs_with_close_aligned_value_below():
    source=form([('거래처명:',30,100),('합성 아래값',30,143),('수신인:',30,250),('가상담당',30,293)])
    result=classify(source)
    assert result.record.customer=='합성 아래값' and result.record.recipient=='가상담당'
    assert result.candidates['customer'][0].words and source.sources[0].pages[0].words[0].text=='거래처명:'


@pytest.mark.parametrize('blocks',[
    [('거래처명',30,100),('연결하면 안 됨',30,300)],
    [('거래처명',30,100),('연결하면 안 됨',700,143)],
    [('거래처명',30,100),('수신인: 가상담당',30,143)],
])
def test_unrelated_or_ambiguous_lower_rows_are_not_customer_values(blocks):
    assert classify(form(blocks)).record.customer==''


def test_multicolumn_remarks_do_not_consume_next_labeled_cell_or_reinterpret_remarks():
    source=form([('특이사항: 기사명: 아직 미정',30,100),('운송구분: 용차',800,100)])
    result=classify(source)
    # Remarks are preserved; an embedded label in their text is never treated as a separate field.
    assert result.record.driver=='' and '기사명:' in result.record.special
    assert result.record.transport=='hired'


def test_unknown_year_and_conflicting_values_still_require_review():
    source=form([('상차일',30,100),('10/30',250,100),('거래처',30,180),('합성A',250,180),
                 ('거래처',30,260),('합성B',250,260)])
    result=classify(source)
    assert result.record.loading_date=='2026-10-30' and result.record.customer==''
    assert result.year_estimates=={'loading_date':'2026-11-07'}
    assert len(result.candidates['customer'])==2


def test_remarks_value_in_another_ocr_block_does_not_turn_into_a_driver():
    source=form([('특이사항',30,100),('기사명: 아직 미정',250,100),('운송구분: 용차',1000,100)])
    result=classify(source)
    assert result.record.driver=='' and result.record.special=='기사명: 아직 미정'
    assert result.record.transport=='hired'


def test_previously_approved_new_date_caption_keeps_its_explicit_target(tmp_path):
    from shipping_store import ShippingStore
    store=ShippingStore(tmp_path/'synthetic.sqlite3')
    try:
        rule=store.approve_dictionary('label','상차일자','unloading_date')
        result=classify(packet(['상차일자: 2026-10-31']),store.dictionary_entries())
        assert result.record.loading_date=='' and result.record.unloading_date=='2026-10-31'
        assert result.candidates['unloading_date'][0].dictionary_ids==(rule.id,)
    finally:store.close()


def test_literal_approved_spaced_caption_has_priority_over_builtin_flexible_match(tmp_path):
    from shipping_store import ShippingStore
    store=ShippingStore(tmp_path/'synthetic.sqlite3')
    try:
        rule=store.approve_dictionary('label','수 신 인','customer')
        result=classify(packet(['수 신 인: 합성 거래처']),store.dictionary_entries())
        assert result.record.customer=='합성 거래처' and result.record.recipient==''
        assert result.candidates['customer'][0].dictionary_ids==(rule.id,)
        compact=classify(packet(['수신인: 합성 수신인']),store.dictionary_entries())
        assert compact.record.customer=='' and compact.record.recipient=='합성 수신인'
    finally:store.close()


def test_geometric_grouping_preserves_original_words_and_precise_field_indices():
    source=form([('거래처',30,100),('합성A',250,100),('수신인',800,100),('담당B',1050,100)])
    before=source
    result=classify(source)
    assert source==before
    words=source.sources[0].pages[0].words
    assert [words[i].text for i in result.candidates['customer'][0].words]==['거래처','합성A']
    assert [words[i].text for i in result.candidates['recipient'][0].words]==['수신인','담당B']


@pytest.mark.parametrize('quantity', ['12', '0012', '1,200', '12.5'])
@pytest.mark.parametrize('caption', ['단위:', '단 위：'])
def test_joined_numeric_quantity_and_explicit_unit_split_without_touching_ocr(quantity,caption):
    source=packet([f'품목: 시험포장재 수량:{quantity}{caption}상자'])
    before=source
    draft=classify(source)
    assert [(i.name,i.quantity,i.unit) for i in draft.record.items]==[('시험포장재',quantity,'상자')]
    assert source==before
    for key in ('item_quantity','item_unit'):
        evidence=draft.candidates[key][0]
        words=source.sources[0].pages[0].words
        assert caption in evidence.raw_line
        assert any('단' in words[i].text for i in evidence.words)


@pytest.mark.parametrize('value', ['AB12단위:상자','12A단위:상자','12단위상자','12단위:',
    '12,34단위:상자','12단위:상자단위:개','2+3단위:상자'])
def test_unclear_joined_unit_keeps_literal_quantity(value):
    draft=classify(packet(['품목: 시험포장재 수량:'+value]))
    assert draft.record.items[0].quantity==value and draft.record.items[0].unit==''


def test_joined_unit_does_not_reinterpret_special_instructions_or_codes():
    raw='특이사항: 품목: CODE12단위:상자 수량:12단위:상자'
    draft=classify(packet([raw]))
    assert not draft.record.items and draft.record.special==raw.removeprefix('특이사항: ')


def test_approved_unit_caption_role_is_not_overridden(tmp_path):
    from shipping_store import ShippingStore
    store=ShippingStore(tmp_path/'synthetic.sqlite3')
    try:
        store.approve_dictionary('label','단 위','customer')
        draft=classify(packet(['품목: 시험포장재 수량:12단 위:상자']),store.dictionary_entries())
        assert draft.record.items[0].quantity=='12단 위:상자' and draft.record.items[0].unit==''
    finally:store.close()
