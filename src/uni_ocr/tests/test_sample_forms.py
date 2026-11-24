"""Synthetic reproductions of format failures; no business names or originals."""
from shipping_store import SCHEMA_VERSION
from qa_company import synthetic_company
from dataclasses import replace,asdict
import pytest
from PySide6.QtWidgets import QDialog
from request_classification import classify
from request_split import classify_many,registration_evidence
from request_schedule import dispatch_schedule,calendar_prefix,transport_value
from request_kind import packet_kind
from test_request_layout import form
from test_request_document import packet
from test_daily_intake import window,accept_packet
from test_app import qapp


def single_dispatch(raw='2030-06-04 화요일',order='2030-06-01'):
    data=form([('생산/출고요청서',100,20),('작업주문일',40,100),('품명',400,100),
        ('수량(BOX)',700,100),('출고일',1000,100),
        (order,40,200),('합성품',400,200),('24',700,200),(raw,1000,200),
        ('주의해야 할 사항',40,330),('* 출고처: 가상납품센터',400,330)])
    # Numeric/date values are centred under the printed last-column caption.
    from request_layout import bounds
    page=data.sources[0].pages[0];entries=[(i,w) for i,w in enumerate(page.words) if w.line==8]
    a,_,b,_=bounds(entries);dx=1019.5-(a+b)/2
    words=tuple(replace(w,polygon=tuple((x+dx,y) for x,y in w.polygon)) if w.line==8 else w for w in page.words)
    page=replace(page,words=words,original_words=words)
    return replace(data,sources=(replace(data.sources[0],pages=(page,)),))


@pytest.mark.parametrize('caption',['납품일','남품일'])
def test_numbered_delivery_caption_with_fuzzy_time_keeps_day_and_raw(caption):
    data=packet(['2030-06-01',f'1.{caption}: 6/4 화요일 점심시간 피해서','2.차량: 1톤 용차'])
    before=data;r=classify(data)
    assert r.record.unloading_date=='2030-06-04' and r.record.unloading_time==''
    assert r.record.transport=='hired' and '점심시간 피해서' in r.record.special and data==before


@pytest.mark.parametrize('caption',['납품지','남품지','도착지'])
def test_numbered_explicit_destination_is_not_lost_with_alternate_caption(caption):
    data=packet([f'3.{caption}: 합성시 가상로 17'])
    r=classify(data)
    assert r.record.unloading_place=='합성시 가상로 17' and not r.record.loading_place
    assert not r.record.customer and data.sources[0].pages[0].words==data.sources[0].pages[0].original_words


@pytest.mark.parametrize('vehicle,expected',[('5톤 자차','own'),('용차 1톤','hired'),('5톤자차or 용차','unknown'),('수작업','unknown')])
def test_transport_needs_one_explicit_kind(vehicle,expected):
    assert classify(packet(['2.차량: '+vehicle])).record.transport==expected


def test_single_dispatch_column_full_date_and_explicit_destination():
    data=single_dispatch();drafts=classify_many(data)
    assert len(drafts)==1 and drafts[0].row_scope['row_count']==1
    r=drafts[0].record
    assert r.loading_date=='2030-06-04' and r.loading_time==''
    assert r.unloading_place=='가상납품센터' and not r.customer and not r.loading_place
    assert [(i.name,i.quantity) for i in r.items]==[('합성품','24')]


def test_order_date_in_table_supplies_year_without_becoming_request_or_loading_day():
    r=classify_many(single_dispatch('6/4(화)오후 5톤용차'))[0].record
    assert r.loading_date=='2030-06-04' and r.loading_time=='' and not r.request_date
    assert r.transport=='hired' and '오후' in r.special


def test_explicit_loading_and_unloading_in_same_cell_are_separate_without_invented_hours():
    r=classify_many(single_dispatch('6/3(월)오후상차 6/4(화)오전하차 5톤용차'))[0].record
    assert r.loading_date=='2030-06-03' and r.unloading_date=='2030-06-04'
    assert r.loading_time==r.unloading_time=='' and r.transport=='hired'


@pytest.mark.parametrize('raw',['6/3(월)오후 6/4(화)오전','6/4(11수)오후','6/4 또는 6/5'])
def test_ambiguous_multiple_dates_and_malformed_ocr_are_not_repaired(raw):
    r=classify_many(single_dispatch(raw))[0].record
    assert r.loading_date==r.unloading_date=='' and raw in r.special


def test_no_year_is_borrowed_from_attachment_or_current_date():
    source=single_dispatch('6/4(화)오후',order='6/1')
    attachment=packet(['거래명세서','상차일: 2040-01-01','거래처: 혼입금지'])
    data=replace(source,sources=source.sources+attachment.sources)
    r=classify_many(data)[0].record
    assert not r.loading_date and not r.customer and not r.loading_place


@pytest.mark.parametrize('suffix',[' / 방문상차 / 아주파렛트 맞교환',', 5톤 자차 오전','(가상본사)'])
def test_production_dispatch_to_means_unloading_and_operational_notes_stay_in_special(suffix):
    data=packet(['생산/출고요청서','주의해야 할 사항','* 출고처: 합성납품처'+suffix])
    r=classify(data).record
    assert r.unloading_place=='합성납품처'+('(가상본사)' if suffix.startswith('(') else '')
    assert not r.customer and not r.loading_place and suffix.strip() in r.special


@pytest.mark.parametrize('title,mode',[('발 주 서','manual'),('거래 명세서','attachment')])
def test_non_requests_do_not_produce_automatic_drafts_or_company_role_guesses(title,mode):
    data=packet([title,'상호: 합성공급자','거래처: 외부표현','하차일: 2040-01-01','품목: 혼입금지 수량: 9'])
    assert packet_kind(data)==mode and classify_many(data)==()
    r=classify(data).record
    assert not r.customer and not r.items and not r.unloading_date


def test_statement_same_pdf_page_indices_and_archive_are_preserved(window):
    source=single_dispatch();invoice=packet(['거래명세서','거래처: 혼입금지','품목: 다른품 수량: 999'])
    other=replace(invoice.sources[0].pages[0],index=1)
    data=replace(source,sources=(replace(source.sources[0],pages=source.sources[0].pages+(other,)),))
    draft=classify_many(data)[0]
    assert [(i.name,i.quantity) for i in draft.record.items]==[('합성품','24')]
    saved=window.store.register_request(synthetic_company(draft.record),registration_evidence(data,draft),automatic=True)
    assert window.store.request_evidence(saved.id)['packet'].sources[0].pages==data.sources[0].pages
    assert all(c.page==0 for vs in draft.candidates.values() for c in vs)


@pytest.mark.parametrize('save',[False,True])
def test_purchase_order_uses_manual_review_and_never_auto_saves(window,qapp,monkeypatch,save):
    from request_review import RequestReview
    data=packet(['발주서','상호: 추정금지','품목: 자동입력금지 수량: 123'])
    accept_packet(monkeypatch,data)
    def edit(dialog):
        assert not window.store.list() and not dialog.automatic
        assert not dialog.value().customer and not dialog.value().items
        if save:
            dialog.shipping_company.setCurrentIndex(dialog.shipping_company.findData('jiwoo'))
            dialog.inputs['customer'].setText('직접 입력한 합성 거래처');dialog.save()
            return QDialog.DialogCode.Accepted
        return QDialog.DialogCode.Rejected
    monkeypatch.setattr(RequestReview,'exec',edit)
    window.import_requests(())
    assert len(window.store.list())==int(save) and window.request_dialog is None
    if save:
        r=window.store.get(window.store.list()[0]['id'])
        assert r.customer=='직접 입력한 합성 거래처' and window.store.intake(r.id) is None
        assert window.store.request_evidence(r.id)['packet']==data


def test_statement_alone_is_view_only_and_never_registers(window,monkeypatch):
    from request_review import AttachmentPreview
    data=packet(['거래명세서','거래처: 생성금지']);accept_packet(monkeypatch,data)
    def inspect(dialog):
        assert dialog.evidence.packet==data and not window.store.list()
        return QDialog.DialogCode.Rejected
    monkeypatch.setattr(AttachmentPreview,'exec',inspect)
    window.import_requests(())
    assert not window.store.list() and window.request_dialog is None


def test_dot_bullet_dispatch_destination_and_vehicle_are_not_lost():
    r=classify(packet(['생산/출고요청서','주의해야 할 사항','.출고처: 합성센터, 5톤 자차 오전'])).record
    assert r.unloading_place=='합성센터' and r.transport=='own' and not r.loading_place


def test_printed_loading_day_survives_an_unparsed_vehicle_time_tail_without_clock_guess():
    r=classify(packet(['2030-06-01','1.상차일: 6/3 월요일 1톤 당착 3시도작'])).record
    assert r.loading_date=='2030-06-03' and not r.loading_time and not r.arrival_request


def test_visit_instructions_remain_source_text_when_digit_is_not_a_digit():
    data=packet(['2030-06-01','1. 합성업체에서 6/1O(월) 오후1시~2시 방문출고 입니다.','2. 거래명세서 첨부'])
    r=classify(data).record
    assert not r.loading_date and not r.unloading_date and '6/1O' in r.special


def test_approved_order_date_caption_role_prevents_reusing_it_as_document_year(tmp_path):
    from shipping_store import ShippingStore
    store=ShippingStore(tmp_path/'synthetic.sqlite3')
    try:
        store.approve_dictionary('label','작업주문일','special')
        r=classify_many(single_dispatch('6/4(화)오후'),store.dictionary_entries())[0].record
        assert not r.loading_date
    finally:store.close()


@pytest.mark.parametrize('raw',['5톤 자자or 용차','자차 또는 외부확인','자가OR용차'])
def test_alternative_with_unrecognized_other_kind_is_not_auto_chosen(raw):
    assert transport_value(raw)==''
    assert classify(packet(['2.차량: '+raw])).record.transport=='unknown'


def test_numbered_vehicle_kind_and_tonnage_without_caption_are_explicit():
    assert classify(packet(['2. 용차 1톤'])).record.transport=='hired'


def test_letter_inside_numeric_date_cannot_be_truncated_to_a_different_day():
    assert calendar_prefix('6/1O(월) 오전') is None
    assert dispatch_schedule('6/1O(월) 오전 5톤용차')=={}


@pytest.mark.parametrize('raw',['자자어용차','전용차','용차 아님','자차 확인 필요','용차?'])
def test_unrecognized_substring_or_negated_vehicle_kind_remains_unknown(raw):
    assert transport_value(raw)==''


def test_dot_warning_above_centered_caption_is_not_dropped():
    data=form([('생산/출고요청서',30,20),('주의해야 할 사항',30,300),
               ('.출고처: 합성센터, 5톤 자차 오전',400,295)])
    r=classify(data).record
    assert r.unloading_place=='합성센터' and r.transport=='own' and not r.loading_place


def test_request_and_statement_selection_uses_request_fields_but_archives_both(window,monkeypatch):
    request=packet(['출고요청서','거래처: 합성 요청 업체','품목: 시험품 수량: 12'])
    statement=packet(['거래명세서','거래처: 합성 공급 업체','품목: 혼입금지 수량: 999'])
    data=replace(request,sources=request.sources+statement.sources);accept_packet(monkeypatch,data)
    window.import_requests(())
    r=window.workspace.current
    assert len(window.store.list())==1 and r.customer=='합성 요청 업체'
    assert [(i.name,i.quantity) for i in r.items]==[('시험품','12')]
    assert window.store.request_evidence(r.id)['packet']==data


def test_labeled_destination_continues_into_aligned_street_line_but_not_contact():
    data=form([('3.배송지: 합성창고/인천',300,100),
        ('인천광역시 합성구 시험로 135',300,140),('가상 담당 000-000-0000',300,180)])
    before=data;r=classify(data)
    assert r.record.unloading_place=='합성창고/인천 인천광역시 합성구 시험로 135'
    assert '담당' not in r.record.unloading_place and '000-000-0000' in r.record.special
    assert len(r.candidates['unloading_place'][0].words)>len(data.sources[0].pages[0].words[:3]) and data==before


def test_manual_review_creation_failure_keeps_existing_data(window,monkeypatch):
    from shipping_store import Shipment,ShippingError
    old=window.store.save(synthetic_company(Shipment(customer='보존할 합성 건')));before=asdict(old)
    import request_review
    accept_packet(monkeypatch,packet(['발주서']))
    def fail(*args,**kwargs):raise ShippingError('합성 오류')
    monkeypatch.setattr(request_review,'RequestReview',fail)
    window.import_requests(())
    assert asdict(window.store.get(old.id))==before and len(window.store.list())==1
    assert window.request_dialog is None and '기존 자료는 유지' in window.workspace.notice.text()


@pytest.mark.parametrize('title,mode',[('발주서','manual'),('거래명세서','attachment')])
def test_untitled_continuation_page_cannot_turn_non_request_pdf_into_auto_shipment(title,mode):
    source=packet([title]);continuation=packet(['거래처: 자동 혼입 금지','품목: 시험품 수량: 99'])
    page=replace(continuation.sources[0].pages[0],index=1)
    data=replace(source,sources=(replace(source.sources[0],pages=source.sources[0].pages+(page,)),))
    assert packet_kind(data)==mode and classify_many(data)==()
    assert not classify(data).record.customer


@pytest.mark.parametrize('hour,expected',[(1,'13:00'),(2,'14:00'),(3,'15:00'),(4,'16:00'),(5,'17:00'),
    (6,'06:00'),(7,'07:00'),(8,'08:00'),(9,'09:00'),(10,'10:00'),(11,'11:00'),(12,'')])
@pytest.mark.parametrize('caption',['하차일: 2030-06-04 {hour}시','하차일: 2030-06-04\n도착요청시간: {hour}시 도착'])
def test_approved_bare_arrival_hour_convention_preserves_original(hour,expected,caption):
    data=packet(caption.format(hour=hour).splitlines());before=data
    draft=classify(data)
    assert draft.record.unloading_date=='2030-06-04' and draft.record.unloading_time==expected
    assert data==before and any(str(hour)+'시' in c.value for vs in draft.candidates.values() for c in vs)


@pytest.mark.parametrize('raw,expected',[('오전 1시','01:00'),('오후 9시','21:00'),('13:25','13:25'),
    ('오후 12시','12:00'),('오전 12시','00:00'),('01:00','01:00'),('12:00','12:00'),
    ('1:00','13:00'),('1시 30분','13:30'),('25시',''),('1시 99분','')])
def test_arrival_convention_respects_explicit_period_and_clock_validity(raw,expected):
    from request_schedule import arrival_time_value
    assert arrival_time_value(raw)==expected


def test_loading_visit_and_manual_clock_parsers_keep_their_existing_meaning():
    from request_classification import time_value
    r=classify(packet(['상차일: 2030-06-04 1시','하차일: 2030-06-05 1시'])).record
    assert (r.loading_time,r.unloading_time)==('01:00','13:00')
    assert time_value('1시')=='01:00' and time_value('12시')=='12:00'


@pytest.mark.parametrize('arrival',['1시~2시 도착','1~2시 도착','2시까지 도착','오전 중','1시 또는 3시 도착'])
def test_range_deadline_and_alternatives_are_never_exact_arrival_points(arrival):
    data=packet(['하차일: 2030-06-04','도착요청시간: '+arrival]);r=classify(data).record
    assert r.unloading_date=='2030-06-04' and r.unloading_time=='' and r.arrival_request==arrival


def test_delivery_range_retains_both_endpoints_and_its_date_weekday():
    data=packet(['2030-06-01','1. 배송일: 6/4 화요일 2시~2시30분까지 도착']);r=classify(data)
    assert r.record.unloading_date=='2030-06-04' and r.record.unloading_time==''
    assert r.record.arrival_request=='2시~2시30분까지 도착'
    assert '화요일' in r.candidates['unloading_date'][0].value and data.sources[0].pages[0].words==data.sources[0].pages[0].original_words


def test_delivery_weekday_conflict_is_not_discarded_to_confirm_a_wrong_day():
    r=classify(packet(['2030-06-01','1. 배송일: 6/4 수요일 11시 도착'])).record
    assert r.unloading_date==r.unloading_time=='' and r.arrival_request=='11시 도착'


def test_labeled_arrival_clock_conflict_stays_unknown_without_changing_date():
    r=classify(packet(['하차일: 2030-06-04 9시','하차시간: 10시','도착요청시간: 1시 도착'])).record
    assert r.unloading_date=='2030-06-04' and r.unloading_time==''


def test_arrival_window_on_next_line_is_preserved_but_lunch_exclusion_is_not_a_clock():
    data=form([('2030-06-01',30,30),('1.납품일: 6/4 화요일',300,300),
        ('오전 08:30~15:00',300,340),('(점심시간 11:30~12:30 하차불가)',300,380)])
    r=classify(data).record
    assert r.unloading_date=='2030-06-04' and r.unloading_time==''
    assert r.arrival_request=='오전 08:30~15:00' and '하차불가' in r.special


def test_approved_arrival_rule_never_creates_a_missing_calendar_year():
    r=classify(packet(['1.배송일: 6/4 화요일 1시 도착'])).record
    assert not r.unloading_date and not r.unloading_time and r.arrival_request=='1시 도착'


def test_new_arrival_proposal_and_raw_archive_survive_reopen_without_rewriting_old_record(tmp_path):
    from shipping_store import Shipment,ShippingStore
    data=packet(['하차일: 2030-06-04','도착요청시간: 1시 도착']);before=data
    draft=classify_many(data)[0];path=tmp_path/'synthetic.sqlite3'
    store=ShippingStore(path)
    try:
        old=store.save(synthetic_company(Shipment(customer='기존 합성 출고',unloading_date='2030-06-04',unloading_time='01:00')))
        original=asdict(old)
        new=store.register_request(synthetic_company(draft.record),registration_evidence(data,draft),automatic=True)
    finally:store.close()
    store=ShippingStore(path)
    try:
        assert asdict(store.get(old.id))==original and store.get(new.id).unloading_time=='13:00'
        assert store.request_evidence(new.id)['packet']==before and data==before
        assert store.connection.execute('PRAGMA user_version').fetchone()[0]==SCHEMA_VERSION
    finally:store.close()


@pytest.mark.parametrize('raw',['11월27일','11월 27일','11/27'])
def test_yearless_dispatch_row_accepts_month_day_spelling_and_marks_intake_year(raw):
    data=single_dispatch(raw,order='11/5');before=data
    d=classify_many(data)[0]
    assert d.record.loading_date=='2026-11-27' and d.record.loading_time==''
    assert d.year_estimates=={'loading_date':'2026-11-07'} and data==before
    assert raw.replace(' ','') in d.candidates['loading_date'][0].value.replace(' ','')

