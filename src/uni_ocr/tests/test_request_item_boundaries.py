"""Synthetic regressions for explicit box headers and lost OCR whitespace."""
from dataclasses import replace
import pytest
from request_classification import classify
from request_split import classify_many
from test_request_document import packet
from test_request_layout import form


@pytest.mark.parametrize('caption,unit', [('수량(박스)','박스'),('수 량 ( 박 스 )','박스'),('수량(BOX)','box')])
def test_box_header_keeps_each_product_quantity_and_original_indices(caption,unit):
    source=form([('품명',80,100),(caption,650,100),('비고',1100,100),
        ('합성품 가',80,200),('12',650,200),('적재 주의',1100,200),
        ('합성품 나',80,260),('144',650,260),('연락 요청',1100,260)])
    before=source
    result=classify(source)
    assert [(i.name,i.quantity,i.unit) for i in result.record.items]==[('합성품 가','12',unit),('합성품 나','144',unit)]
    assert source==before
    for field in ('item_name','item_quantity','item_unit'):
        assert result.candidates[field]
        assert all(0<=i<len(source.sources[0].pages[0].words) for c in result.candidates[field] for i in c.words)


def test_korean_box_header_continuation_pages_keep_both_items():
    first=form([('품명',80,100),('수량(박스)',650,100),('비고',1100,100),('합성품 가',80,200),('200',650,200)])
    second=form([('품명',80,100),('수량(박스)',650,100),('비고',1100,100),('합성품 나',80,200),('24',650,200)])
    source=replace(first,sources=(replace(first.sources[0],pages=(first.sources[0].pages[0],replace(second.sources[0].pages[0],index=1))),))
    drafts=classify_many(source)
    assert len(drafts)==1
    assert [(i.name,i.quantity,i.unit) for i in drafts[0].record.items]==[('합성품 가','200','박스'),('합성품 나','24','박스')]


@pytest.mark.parametrize('quantity',['8','0012','1,200','12.5'])
@pytest.mark.parametrize('name',['합성컵가','합성 컵 가'])
@pytest.mark.parametrize('separator',['',' '])
def test_complete_joined_item_chain_uses_explicit_numeric_quantity_and_unit(quantity,name,separator):
    raw=f'품목:{name}수량:{quantity}{separator}단위:박스'
    source=packet([raw]);before=source
    result=classify(source)
    assert [(i.name,i.quantity,i.unit) for i in result.record.items]==[(name,quantity,'박스')]
    assert source==before
    for field in ('item_name','item_quantity','item_unit'):
        candidate=result.candidates[field][0]
        assert candidate.words and candidate.raw_line in raw
        assert candidate.raw_line==' '.join(source.sources[0].pages[0].words[i].text for i in candidate.words)
    assert set(i for key in ('item_name','item_quantity','item_unit') for i in result.candidates[key][0].words)==set(range(len(source.sources[0].pages[0].words)))


def test_letter_spaced_fullwidth_joined_labels_and_multiple_rows_remain_separate():
    source=packet(['품명:합성컵가수 량：8단 위：박스','품목:합성컵나수량:40단위:개'])
    result=classify(source)
    assert [(i.name,i.quantity,i.unit) for i in result.record.items]==[('합성컵가','8','박스'),('합성컵나','40','개')]


@pytest.mark.parametrize('tail',['수량:미정단위:박스','수량:2+3단위:박스','수량:12,34단위:박스',
    '수량:8단위:', '수량8단위:박스','수량:8단위박스', '수량:8수량:9단위:박스','수량:8단위:박스단위:개'])
def test_uncertain_or_duplicate_joined_labels_do_not_invent_an_item(tail):
    assert classify(packet(['품목:합성품'+tail])).record.items==[]


def test_joined_labels_inside_special_remain_original_prose():
    raw='특이사항: 품목:합성컵수량:8단위:박스'
    result=classify(packet([raw])).record
    assert result.items==[] and result.special==raw.removeprefix('특이사항: ')


@pytest.mark.parametrize('caption',['수 량','단 위'])
def test_joined_chain_respects_approved_caption_role(tmp_path,caption):
    from shipping_store import ShippingStore
    store=ShippingStore(tmp_path/'synthetic.sqlite3')
    try:
        store.approve_dictionary('label',caption,'customer')
        quantity='수 량' if caption=='수 량' else '수량'
        unit='단 위' if caption=='단 위' else '단위'
        result=classify(packet([f'품목:합성품{quantity}:8{unit}:박스']),store.dictionary_entries())
        assert result.record.items==[]
    finally:store.close()


def test_approved_korean_box_header_target_is_not_overridden(tmp_path):
    from shipping_store import ShippingStore
    store=ShippingStore(tmp_path/'synthetic.sqlite3')
    try:
        store.approve_dictionary('label','수량(박스)','recipient')
        source=form([('품명',80,100),('수량(박스)',650,100),('비고',1100,100),('합성품',80,200),('12',650,200)])
        assert classify(source,store.dictionary_entries()).record.items==[]
    finally:store.close()
