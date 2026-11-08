"""Invented content and relative layouts, never copies of business documents."""
from dataclasses import replace
import pytest
from test_request_layout import form
from request_classification import classify


def shipping_form():
    return form([('수신: 합성담당',60,60),('2030-06-01',700,60),
        ('상호',70,180),('품목/제품/규격',300,180),('수량',650,180),('내용',850,180),
        ('시험컵 A',260,240),('3',650,240),('박스',700,240),
        ('가상거래처',50,280),('시험컵 B',260,300),('12박스',650,300),
        ('1.배송일: 6/4 화요일 11시 도착',260,400),
        ('2. 차량: 1톤 수작업',260,440),('3.배송지: 합성시 가상로 99',260,480),
        ('* 출발시 전화 요청',260,520)])


def test_table_headers_not_values_customer_and_items_pair_across_columns():
    source=shipping_form();before=source.sources[0].pages[0].words
    r=classify(source)
    assert r.record.customer=='가상거래처' and r.record.recipient=='합성담당'
    assert [(i.name,i.quantity,i.unit) for i in r.record.items]==[('시험컵 A','3','박스'),('시험컵 B','12','박스')]
    assert source.sources[0].pages[0].words==before
    for choices in r.candidates.values():
        for c in choices:assert c.words and all(0<=i<len(before) for i in c.words)


def test_numbered_delivery_instructions_address_and_arrival_keep_literal_meaning():
    r=classify(shipping_form()).record
    assert r.unloading_place=='합성시 가상로 99' and r.arrival_request=='11시 도착'
    assert '1톤 수작업' in r.special and '출발시 전화' in r.special
    assert r.transport=='unknown' and r.driver=='' and r.loading_date=='' and r.unloading_date=='2030-06-04'


def test_departure_is_not_arrival_and_before_arrival_is_not_exact_clock():
    r=classify(form([('1.배송일: 6/4 오전일찍 출발',30,100),
        ('2.배송지: 합성 창고 12시전 도착요망',30,140)])).record
    assert r.arrival_request=='12시전 도착요망' and r.unloading_place=='합성 창고'
    assert r.loading_date==r.unloading_date==r.loading_time==r.unloading_time==''


def test_production_form_multiline_product_quantity_header_unit_and_notes():
    source=form([('발주자',40,100),('접수자',180,100),('작업주문일',330,100),
        ('품 명',550,100),('박스',750,100),('수량',930,90),('(box)',930,116),('출고일',1120,100),
        ('가상발주',40,200),('가상접수',180,200),('6/1',330,200),
        ('6.5',550,175),('합성제품',550,200),('500개입',550,225),('포장용',750,200),('120',930,200),
        ('6/4(화)오후',1120,175),('6/5(수)오전',1120,205),
        ('* 합성 주의 문구',550,300),('주의해야 할 사항',100,330),
        ('* 합성 주소와 전달 사항',550,330),('000-000-0000',550,365)])
    r=classify(source).record
    assert [(i.name,i.quantity,i.unit) for i in r.items]==[('6.5 합성제품 500개입','120','box')]
    assert r.customer==r.recipient==r.request_date==r.loading_date==r.unloading_date==''
    assert '합성 주의 문구' in r.special and '000-000-0000' in r.special


@pytest.mark.parametrize('factor,dx,dy',[(.7,90,120),(1,0,0),(2,150,70)])
def test_table_processing_uses_relative_geometry_and_original_indices(factor,dx,dy):
    source=shipping_form();page=source.sources[0].pages[0]
    words=tuple(replace(w,polygon=tuple((x*factor+dx,y*factor+dy) for x,y in w.polygon)) for w in page.words)
    source=replace(source,sources=(replace(source.sources[0],pages=(replace(page,words=words),)),))
    result=classify(source)
    assert result.record.customer=='가상거래처' and len(result.record.items)==2


def test_unrelated_or_missing_quantity_cannot_create_table_items():
    r=classify(form([('상호',30,100),('품명',300,100),('수량',650,100),('내용',900,100),
        ('가상회사',30,160),('수량 없는 상품',300,160),('미정',650,160)])).record
    assert r.items==[]


def test_distinct_table_customers_across_pages_still_conflict():
    a=shipping_form();b=shipping_form();page=b.sources[0].pages[0]
    words=tuple(replace(w,text='다른가상회사') if w.text=='가상거래처' else w for w in page.words)
    other=replace(b.sources[0],pages=(replace(page,words=words),))
    r=classify(replace(a,sources=(a.sources[0],other)))
    assert r.record.customer=='' and len(r.candidates['customer'])==2


def test_approved_extra_caption_target_overrides_default_table_mapping(tmp_path):
    from shipping_store import ShippingStore
    store=ShippingStore(tmp_path/'synthetic.sqlite3')
    try:
        rule=store.approve_dictionary('label','상호','recipient')
        source=form([('상호',30,100),('품명',300,100),('수량',650,100),('내용',900,100),
            ('합성수신',30,160),('시험품',300,160),('3',650,160)])
        r=classify(source,store.dictionary_entries())
        assert r.record.customer=='' and r.record.recipient=='합성수신'
        assert r.candidates['recipient'][0].dictionary_ids==(rule.id,)
    finally:store.close()


def test_multiple_customers_in_separate_item_rows_are_not_concatenated():
    source=form([('상호',30,100),('품명',300,100),('수량',650,100),('내용',900,100),
        ('가상A',30,160),('시험품A',300,160),('3',650,160),
        ('가상B',30,220),('시험품B',300,220),('4',650,220)])
    r=classify(source)
    assert r.record.customer=='' and len(r.candidates['customer'])==2


def test_inline_quantity_unit_header_and_wrapped_customer_keep_source_spacing():
    source=form([('상호',30,100),('품명',300,100),('수량(box)',650,100),('내용',900,100),
        ('가상회사',30,155),('시험품',300,170),('3',650,170),('분점',30,185)])
    r=classify(source).record
    assert r.customer=='가상회사 분점' and len(r.items)==1
    assert r.items[0].name=='시험품' and r.items[0].quantity=='3' and r.items[0].unit=='box'


def test_table_footer_does_not_become_product_or_quantity():
    source=shipping_form();r=classify(source).record
    assert len(r.items)==2 and all('배송일' not in i.name and '전화' not in i.name for i in r.items)


def test_spaced_approved_table_caption_stays_literal(tmp_path):
    from shipping_store import ShippingStore
    store=ShippingStore(tmp_path/'synthetic.sqlite3')
    try:
        store.approve_dictionary('label','상 호','recipient')
        r=classify(shipping_form(),store.dictionary_entries())
        assert r.record.customer=='가상거래처' and r.record.recipient=='합성담당'
    finally:store.close()


def test_approved_delivery_label_keeps_target_literal_value_and_evidence(tmp_path):
    from shipping_store import ShippingStore
    store=ShippingStore(tmp_path/'synthetic.sqlite3')
    try:
        rule=store.approve_dictionary('label','배송지','loading_place')
        source=form([('1.배송일: 6/4 오전일찍 출발',30,100),
            ('2.배송지: 합성 창고 12시전 도착요망',30,140)])
        r=classify(source,store.dictionary_entries())
        assert r.record.loading_place=='합성 창고 12시전 도착요망'
        assert r.record.unloading_place==r.record.arrival_request==''
        assert r.candidates['loading_place'][0].dictionary_ids==(rule.id,)
        assert r.dictionary==(rule,)
    finally:store.close()


def test_approved_remarks_label_does_not_conflict_with_implicit_footer_notes(tmp_path):
    from shipping_store import ShippingStore
    store=ShippingStore(tmp_path/'synthetic.sqlite3')
    try:
        store.approve_dictionary('label','전달문','special')
        r=classify(form([('1.배송일: 6/4 오전일찍 출발',30,100),('전달문: 승인한 안내',30,140)]),store.dictionary_entries())
        assert r.record.special=='승인한 안내' and len(r.candidates['special'])==1
    finally:store.close()


@pytest.mark.parametrize('time_label,place_label',[
    ('상차시간','상차지'),('상 차 시 간','상 차 장 소'),('4. 상차시각','5. 상차장소'),
    ('* 상차시간','★ 상차지'),
])
def test_explicit_loading_fields_after_delivery_footer_keep_source_evidence(time_label,place_label):
    source=form([('1. 배송일: 2030-06-04 11시 도착',30,100),('* 출발시 전화 요청',30,140),
        ('상차일: 2030-06-03',30,180),(time_label+': 11:00',30,220),
        (place_label+': 충북 음성군 대소읍 합성로 12',30,260)])
    before=source.sources[0].pages[0]
    result=classify(source)
    assert result.record.loading_time=='11:00'
    assert result.record.loading_place=='충북 음성군 대소읍 합성로 12'
    assert result.record.loading_date=='2030-06-03' and result.record.unloading_date=='2030-06-04'
    assert result.record.arrival_request=='11시 도착'
    assert source.sources[0].pages[0]==before
    assert time_label in result.record.special and place_label in result.record.special
    for field in ('loading_time','loading_place'):
        candidate=result.candidates[field][0]
        assert candidate.words and candidate.raw_line and not candidate.dictionary_ids
        assert all(0<=i<len(before.words) for i in candidate.words)


def test_loading_footer_same_line_stops_at_other_explicit_labels():
    result=classify(form([('1. 배송일: 2030-06-04 11시 도착',30,100),
        ('상차일: 2030-06-03',30,130),
        ('상차지: 합성로 12 상차시간: 11:00 하차지: 다른 장소',30,160)]))
    assert result.record.loading_place=='합성로 12' and result.record.loading_time=='11:00'
    assert '하차지: 다른 장소' in result.record.special


@pytest.mark.parametrize('row',[
    '상차지 확인 후 전화', '상차시간 확인 필요', '안내 문구의 상차지: 합성로 12',
    '특이사항: 상차지: 합성로 12 상차시간: 11:00', '상차지:',
])
def test_footer_does_not_infer_loading_fields_from_unlabelled_or_nested_notes(row):
    result=classify(form([('1. 배송일: 2030-06-04 11시 도착',30,100),(row,30,160)]))
    assert result.record.loading_place==result.record.loading_time==''
    assert not result.candidates.get('loading_place') and not result.candidates.get('loading_time')
    assert row in result.record.special


@pytest.mark.parametrize('clock',['오전 중','오후 1시~2시','25:00','미정'])
def test_footer_uncertain_or_invalid_loading_time_is_not_an_exact_clock(clock):
    result=classify(form([('1. 배송일: 2030-06-04 11시 도착',30,100),
        ('상차일: 2030-06-03',30,130),('상차시간: '+clock,30,180)]))
    assert result.record.loading_time=='' and clock in result.record.special
    assert result.candidates['loading_time'][0].value==clock


def test_conflicting_footer_loading_fields_remain_unconfirmed():
    result=classify(form([('1. 배송일: 2030-06-04 11시 도착',30,100),
        ('상차일: 2030-06-03',30,130),('상차시간: 11:00',30,170),('상차시간: 14:00',30,210),
        ('상차지: 가상로 1',30,250),('상차지: 다른로 2',30,300)]))
    assert result.record.loading_time==result.record.loading_place==''
    assert len(result.candidates['loading_time'])==len(result.candidates['loading_place'])==2


def test_approved_footer_loading_label_still_overrides_builtin_target(tmp_path):
    from shipping_store import ShippingStore
    store=ShippingStore(tmp_path/'synthetic.sqlite3')
    try:
        rule=store.approve_dictionary('label','상차지 안내','recipient')
        result=classify(form([('1. 배송일: 2030-06-04 11시 도착',30,100),
            ('상차일: 2030-06-03',30,130),('상차지 안내: 합성 수신인',30,170),
            ('상차시간: 11:00',30,220)]),store.dictionary_entries())
        assert result.record.loading_place=='' and result.record.recipient=='합성 수신인'
        assert result.record.loading_time=='11:00'
        assert result.candidates['recipient'][0].dictionary_ids==(rule.id,)
    finally:store.close()
