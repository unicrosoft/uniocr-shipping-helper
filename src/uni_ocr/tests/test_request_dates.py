from shipping_store import SCHEMA_VERSION
from qa_company import synthetic_company,selected_review
from dataclasses import replace
import pytest
from request_classification import classify
from test_request_document import packet
from test_request_tables import shipping_form
from test_daily_intake import window
from test_app import qapp


def test_header_year_completes_date_without_changing_raw_candidate_or_request_day():
    source=shipping_form();r=classify(source)
    assert r.record.unloading_date=='2030-06-04' and not r.record.request_date
    # Keep the printed weekday too, so an OCR weekday conflict cannot be discarded.
    assert r.candidates['unloading_date'][0].value=='6/4 화요일'
    assert source.sources[0].pages[0].words==source.sources[0].pages[0].original_words
    assert any('명시된 연도 2030' in s for s in r.warnings)


@pytest.mark.parametrize('stamp,partial,expected',[
    ('2032-01-01','2/29','2032-02-29'),('2031-01-01','2/29',''),
    ('2030-12-31','1/2','2030-01-02'),('2030-06-01','6월 4일','2030-06-04'),
    ('2030-06-01','6/4 (화) 11시','2030-06-04'),('2030-06-01','6/4 (월)',''),
    ('2030-06-01','내일',''),('2030-06-01','6/4 또는 6/5',''),
    ('2030','6/4','2026-06-04'),('2030-02-30','6/4',''),('MODEL2030','6/4','2026-06-04')])
def test_only_valid_explicit_calendar_year_is_used(stamp,partial,expected):
    r=classify(packet([stamp,'상차일: '+partial])).record
    assert r.loading_date==expected
    assert r.loading_time==('11:00' if '11시' in partial and expected else '')


def test_years_never_cross_separate_sources():
    r=classify(packet(['2030-06-01'],extra=(['하차일: 6/4'],)))
    assert r.record.unloading_date=='2026-06-04' and r.year_estimates=={'unloading_date':'2026-11-07'}


def test_years_can_cross_pages_of_same_pdf_source():
    source=packet(['2030-06-01']);other=packet(['하차일: 6/4'])
    page=replace(other.sources[0].pages[0],index=1)
    source=replace(source,sources=(replace(source.sources[0],pages=source.sources[0].pages+(page,)),))
    assert classify(source).record.unloading_date=='2030-06-04'


def test_conflicting_years_block_partial_dates_but_keep_explicit_dates():
    r=classify(packet(['2030-06-01','2031-06-01','상차일: 6/4','하차일: 2030-06-05']))
    assert not r.record.loading_date and r.record.unloading_date=='2030-06-05'


def test_known_product_or_note_date_is_not_document_year():
    for line in ('품목: 2030-06-01 수량: 1','특이사항: 2030-06-01'):
        d=classify(packet([line,'상차일: 6/4']))
        assert d.record.loading_date=='2026-06-04' and d.year_estimates=={'loading_date':'2026-11-07'}


@pytest.mark.parametrize('dates',['6/4 또는 6/5','2030-06-04 또는 6/5'])
def test_multiple_delivery_dates_are_not_reduced_to_the_first_date(dates):
    r=classify(packet(['2030-06-01','1.배송일: '+dates+' 11시 도착']))
    assert not r.record.unloading_date and dates in r.record.special


@pytest.mark.parametrize('reference,raw,expected',[
    ('2026-11-07','11/10(화)','2026-11-10'),('2026-11-07','11월 27일','2026-11-27'),
    ('2026-12-31','1/2',''),('2027-01-01','12/31','2027-12-31'),
    ('2028-01-01','2/29','2028-02-29'),('2026-11-07','2/29',''),
    ('2026-11-07','11/10(수)',''),('2026-11-07','11/31',''),
    ('2026-11-07','내일',''),('2026-11-07','11/10 또는 11/11',''),
    ('2026-11-07','11/1이(화)',''),('2026-11-07','','')])
def test_missing_year_uses_saved_intake_year_only_for_a_valid_literal_day(reference,raw,expected):
    p=packet(['상차일: '+raw]);p=replace(p,engine={**p.engine,'year_reference_date':reference})
    before=p;d=classify(p)
    assert d.record.loading_date==expected and p==before and not d.record.request_date
    assert d.year_estimates==({'loading_date':reference} if expected else {})
    if expected:
        assert d.candidates['loading_date'][0].value==raw and '추정' in '\n'.join(d.warnings)


@pytest.mark.parametrize('raw',['2025-11-10','2027-11-10'])
def test_printed_year_has_priority_over_current_year(raw):
    d=classify(packet(['상차일: '+raw]))
    assert d.record.loading_date==raw and not d.year_estimates


@pytest.mark.parametrize('metadata',[None,False,2026,'20261107','not-a-date','2026-02-30'])
def test_damaged_saved_reference_does_not_silently_choose_today(metadata):
    p=packet(['상차일: 11/10','하차일: 2030-06-04'])
    # Printed years are usable even if optional fallback metadata is damaged.
    d=classify(replace(p,engine={**p.engine,'year_reference_date':metadata}))
    assert d.record.loading_date=='2030-11-10' and not d.year_estimates
    d=classify(replace(packet(['상차일: 11/10']),engine={'year_reference_date':metadata}))
    assert not d.record.loading_date and not d.year_estimates


def test_legacy_packet_reference_is_captured_once_without_mutating_original(monkeypatch):
    import request_dates
    from datetime import date
    p=replace(packet(['상차일: 11/10']),engine={'offline':True});before=p
    monkeypatch.setattr(request_dates,'today',lambda:date(2026,11,7))
    d=classify(p)
    assert d.record.loading_date=='2026-11-10' and d.year_estimates['loading_date']=='2026-11-07' and p==before


def test_ocr_intake_reference_and_archive_do_not_drift_after_new_year(tmp_path,monkeypatch):
    from datetime import date
    import request_dates
    from request_document import build_packet,SourceInput
    from test_request_document import words
    from request_split import registration_evidence
    from shipping_store import ShippingStore
    from PIL import Image
    current=[date(2026,12,31)]
    monkeypatch.setattr(request_dates,'today',lambda:current[0])
    path=tmp_path/'synthetic.png';Image.new('RGB',(1600,2000),'white').save(path)
    class Engine:
        def recognize(self,image):
            current[0]=date(2027,1,1)
            return words(['상차일: 11/10'])
    p=build_packet((SourceInput(path=str(path)),),engine=Engine())
    assert p.engine['year_reference_date']=='2026-12-31'
    d=classify(p);assert d.record.loading_date=='2026-11-10'
    db=tmp_path/'synthetic.sqlite3';store=ShippingStore(db)
    try:saved=store.register_request(synthetic_company(d.record),registration_evidence(p,d),automatic=True)
    finally:store.close()
    store=ShippingStore(db)
    try:
        archive=store.request_evidence(saved.id)
        assert archive['classification']['year_estimates']=={'loading_date':'2026-12-31'}
        assert classify(archive['packet']).record.loading_date=='2026-11-10'
        assert store.get(saved.id).loading_date=='2026-11-10' and archive['packet'].sources==p.sources
        assert store.connection.execute('PRAGMA user_version').fetchone()[0]==SCHEMA_VERSION
    finally:store.close()


def test_review_shows_estimate_and_cancel_keeps_saved_date_and_original(window,qapp,monkeypatch):
    from datetime import date
    import request_dates
    from request_split import registration_evidence
    from request_review import RequestReview
    from PySide6.QtCore import QDate
    p=packet(['출고요청','상차일: 11/10']);d=classify(p)
    saved=window.store.register_request(synthetic_company(d.record),registration_evidence(p,d),automatic=True)
    archive=window.store.request_evidence(saved.id)
    monkeypatch.setattr(request_dates,'today',lambda:date(2027,1,1))
    review=selected_review(RequestReview(window.store,p,window,record=saved,archive=archive))
    try:
        review.show();qapp.processEvents()
        assert review.loading.value()=='2026-11-10' and '접수 연도 추정' in review.review_labels['loading_date'].text()
        assert '2026-11-07' in review.review_labels['loading_date'].toolTip()
        review.loading.day.setDate(QDate(2027,11,10));qapp.processEvents()
        assert '추정' not in review.review_labels['loading_date'].text()
    finally:review.done(0);review.deleteLater();qapp.processEvents()
    assert window.store.get(saved.id)==saved and window.store.request_evidence(saved.id)==archive


def test_legacy_record_only_fills_on_request_and_persists_estimate_provenance(window,qapp,monkeypatch):
    from datetime import date
    import request_dates,json
    from shipping_store import Shipment
    from request_storage import RegistrationEvidence
    from request_review import RequestReview
    p=replace(packet(['상차일: 11/10']),engine={'offline':True})
    original={'candidates':{},'warnings':[],'proposed':{},'dictionary':[]}
    saved=window.store.register_request(synthetic_company(Shipment(customer='기존 합성 건')),RegistrationEvidence(p,original),automatic=True)
    archive=window.store.request_evidence(saved.id)
    monkeypatch.setattr(request_dates,'today',lambda:date(2026,11,7))
    review=selected_review(RequestReview(window.store,p,window,record=saved,archive=archive))
    try:
        assert review.loading.value()=='' and not window.store.get(saved.id).loading_date
        review.autofill_button.click();qapp.processEvents()
        assert review.loading.value()=='2026-11-10' and '접수 연도 추정' in review.review_labels['loading_date'].text()
        assert not window.store.get(saved.id).loading_date
        review.save()
    finally:review.done(0);review.deleteLater();qapp.processEvents()
    saved=window.store.get(saved.id)
    assert saved.loading_date=='2026-11-10' and window.store.request_evidence(saved.id)==archive
    assignments=json.loads(window.store.intake(saved.id)['assignments_json'])
    assert assignments[-1]['evidence']['year_estimates']=={'loading_date':'2026-11-07'}
    monkeypatch.setattr(request_dates,'today',lambda:date(2027,1,1))
    review=selected_review(RequestReview(window.store,p,window,record=saved,archive=archive))
    try:
        assert review.loading.value()=='2026-11-10' and '접수 연도 추정' in review.review_labels['loading_date'].text()
        assert '2026-11-07' in review.review_labels['loading_date'].toolTip()
    finally:review.done(0);review.deleteLater();qapp.processEvents()


@pytest.mark.parametrize('reference',['2026-12-01','2026-12-20','2026-12-31'])
@pytest.mark.parametrize('field,caption',[('loading_date','상차일'),('unloading_date','하차일')])
@pytest.mark.parametrize('header',['','요청일: 2026-12-30'])
@pytest.mark.parametrize('raw',['1/2','1/31','1월 1일'])
def test_december_intake_yearless_january_is_review_required_even_with_document_year(reference,field,caption,header,raw):
    p=packet([header,caption+': '+raw]);p=replace(p,engine={**p.engine,'year_reference_date':reference});before=p
    d=classify(p);entry=d.date_provenance[field]
    assert getattr(d.record,field)=='' and field not in d.year_estimates and p==before
    assert entry['kind']=='needs_review' and entry['reason']=='year_boundary' and entry['value']==''
    assert entry['reference_date']==reference and entry['raw_values']==[raw] and entry['origins']
    assert any('연도 확인 필요' in warning for warning in d.warnings)


@pytest.mark.parametrize('raw,expected',[('2027-1-2','2027-01-02'),('2026-1-2','2026-01-02')])
def test_explicit_january_year_is_never_replaced_by_rollover_guess(raw,expected):
    p=packet(['하차일: '+raw]);p=replace(p,engine={**p.engine,'year_reference_date':'2026-12-30'})
    d=classify(p)
    assert d.record.unloading_date==expected and not d.year_estimates
    assert d.date_provenance['unloading_date']['kind']=='explicit' and not d.date_provenance['unloading_date']['year_evidence']


@pytest.mark.parametrize('lines,kind,value',[
    (['상차일: 2027-11-10'],'explicit','2027-11-10'),
    (['상차일: 11/10'],'current_year','2026-11-10'),
    (['2030-06-01','상차일: 6/4'],'context','2030-06-04'),
    (['상차일: 11/31'],'needs_review',''),
    ([], 'needs_review',''),
])
def test_date_basis_distinguishes_literal_year_intake_year_context_and_review(lines,kind,value):
    from request_dates import read_provenance
    d=classify(packet(lines));entry=d.date_provenance['loading_date']
    assert entry['kind']==kind and entry['value']==value
    assert read_provenance(d.evidence()['date_provenance'])==d.date_provenance
    if kind=='context':assert {e['year'] for e in entry['year_evidence']}=={2030}
    original=d.evidence();original['date_provenance']['loading_date']['kind']='tampered'
    assert d.date_provenance['loading_date']['kind']==kind


@pytest.mark.parametrize('reference,raw,expected',[
    ('2026-11-30','1/2','2026-01-02'),('2027-01-01','1/2','2027-01-02'),
    ('2026-12-30','2/1','2026-02-01'),('2026-12-30','12/31','2026-12-31')])
def test_boundary_policy_does_not_expand_to_other_receipt_or_schedule_months(reference,raw,expected):
    p=packet(['하차일: '+raw]);p=replace(p,engine={**p.engine,'year_reference_date':reference})
    assert classify(p).record.unloading_date==expected


@pytest.mark.parametrize('header',['','요청일: 2026-12-30'])
def test_visit_january_boundary_retains_time_place_and_original(header):
    p=packet([header,'특이사항: 합성창고에서 1/2(토) 오후1시~2시 방문출고 입니다.'])
    p=replace(p,engine={**p.engine,'year_reference_date':'2026-12-30'});before=p
    d=classify(p)
    assert d.record.shipment_type=='visit' and d.record.visit_date==''
    assert (d.record.visit_start,d.record.visit_end,d.record.visit_place)==('13:00','14:00','합성창고') and p==before
    assert d.date_provenance['visit_date']['reason']=='year_boundary' and not d.year_estimates
    assert d.date_provenance['visit_date']['raw_values']==['1/2(토)']


def test_row_basis_origins_and_year_sources_survive_id_remap_and_reopen(tmp_path):
    from test_sample_forms import single_dispatch
    from request_split import classify_many,registration_evidence
    from shipping_store import ShippingStore
    from request_intake import restore_classification
    p=single_dispatch('1/2',order='2026-12-30');p=replace(p,engine={**p.engine,'year_reference_date':'2026-12-30'})
    d=classify_many(p)[0]
    assert not d.record.loading_date and d.date_provenance['loading_date']['reason']=='year_boundary'
    db=tmp_path/'synthetic.sqlite3';store=ShippingStore(db)
    try:saved=store.register_request(synthetic_company(d.record),registration_evidence(p,d),automatic=True)
    finally:store.close()
    store=ShippingStore(db)
    try:
        archive=store.request_evidence(saved.id);trace=archive['classification']['date_provenance']['loading_date']
        sources={s.id:s for s in archive['packet'].sources}
        assert trace['kind']=='needs_review' and trace['reference_date']=='2026-12-30'
        for origin in trace['origins']+trace['year_evidence']:
            words=sources[origin['source_id']].pages[origin['page']].words
            assert all(0<=i<len(words) for i in origin['words'])
            if 'year' in origin:assert str(origin['year']) in ' '.join(words[i].text for i in origin['words'])
        restored=restore_classification(archive['classification'],store.get(saved.id))
        assert restored.date_provenance==archive['classification']['date_provenance']
        assert archive['packet'].sources[0].data==p.sources[0].data
        assert store.connection.execute('PRAGMA user_version').fetchone()[0]==SCHEMA_VERSION
    finally:store.close()


def test_boundary_label_and_manual_year_correction_preserve_initial_basis(window,qapp):
    from request_review import RequestReview
    from request_split import registration_evidence
    from PySide6.QtCore import QDate
    p=packet(['하차일: 1/2']);p=replace(p,engine={**p.engine,'year_reference_date':'2026-12-30'})
    d=classify(p);saved=window.store.register_request(synthetic_company(d.record),registration_evidence(p,d),automatic=True)
    archive=window.store.request_evidence(saved.id)
    review=selected_review(RequestReview(window.store,p,window,record=saved,archive=archive))
    try:
        review.show();qapp.processEvents()
        assert review.unloading.value()=='' and '연도 확인 필요' in review.review_labels['unloading_date'].text()
        review.unloading.known.setChecked(True);review.unloading.day.setDate(QDate(2027,1,2));qapp.processEvents()
        assert '연도 확인 필요' not in review.review_labels['unloading_date'].text()
        review.save()
    finally:review.done(0);review.deleteLater();qapp.processEvents()
    assert window.store.get(saved.id).unloading_date=='2027-01-02'
    assert window.store.request_evidence(saved.id)==archive and archive['classification']['date_provenance']['unloading_date']['reason']=='year_boundary'


@pytest.mark.parametrize('mutation',[
    lambda e:e.update(kind='unknown'),lambda e:e.update(reference_date='2026-02-30'),
    lambda e:e.update(origins=[{'source_id':'wrong','page':0,'words':[0]}]),
    lambda e:e.update(year_evidence=[{'source_id':'a'*32,'page':0,'words':[-1],'year':2026}]),
])
def test_invalid_date_provenance_is_rejected_without_changing_saved_values(mutation):
    from request_intake import restore_classification
    from shipping_store import ShippingError
    d=classify(packet(['상차일: 11/10']));e=d.evidence();before=d.record.loading_date
    mutation(e['date_provenance']['loading_date'])
    with pytest.raises(ShippingError):restore_classification(e,d.record)
    assert d.record.loading_date==before


def test_older_classification_without_date_basis_is_not_retroactively_guessed():
    from request_intake import restore_classification
    d=classify(packet(['상차일: 11/10']));e=d.evidence();e.pop('date_provenance')
    restored=restore_classification(e,d.record)
    assert restored.date_provenance=={} and restored.year_estimates==d.year_estimates



def test_empty_refill_records_boundary_review_attempt_without_changing_dates(window,qapp):
    import json
    from request_storage import RegistrationEvidence
    from request_review import RequestReview
    from shipping_store import Shipment
    p=packet(['상차일: 1/2']);p=replace(p,engine={**p.engine,'year_reference_date':'2026-12-30'})
    initial={'candidates':{},'warnings':[],'proposed':{},'dictionary':[]}
    saved=window.store.register_request(synthetic_company(Shipment(customer='기존 합성 출고')),RegistrationEvidence(p,initial),automatic=True)
    archive=window.store.request_evidence(saved.id)
    review=selected_review(RequestReview(window.store,p,window,record=saved,archive=archive))
    try:
        review.autofill_button.click();qapp.processEvents()
        assert not review.loading.value() and '연도 확인 필요' in review.review_labels['loading_date'].text()
        assert not window.store.get(saved.id).loading_date
        review.save()
    finally:review.done(0);review.deleteLater();qapp.processEvents()
    saved=window.store.get(saved.id);attempt=json.loads(window.store.intake(saved.id)['assignments_json'])[-1]
    assert attempt['fields']==[] and attempt['evidence']['date_provenance']['loading_date']['reason']=='year_boundary'
    assert not saved.loading_date and window.store.request_evidence(saved.id)==archive
    review=selected_review(RequestReview(window.store,p,window,record=saved,archive=archive))
    try:assert '연도 확인 필요' in review.review_labels['loading_date'].text() and not review.loading.value()
    finally:review.done(0);review.deleteLater();qapp.processEvents()


def test_scoped_visit_context_year_origins_map_back_to_full_original_page():
    from test_request_split import dispatch_form
    from request_split import classify_many,registration_evidence
    from core import Word
    p=dispatch_form();source=p.sources[0];page=source.pages[0]
    year_word=page.words[0]
    visit=Word('특이사항: 합성창고에서 6/4(화) 오후1시~2시 방문출고 입니다.',
        ((50,900),(1500,900),(1500,940),(50,940)),999,0,.99)
    words=page.words[1:]+(year_word,visit)
    page=replace(page,words=words,original_words=words)
    p=replace(p,sources=(replace(source,pages=(page,)),))
    drafts=classify_many(p)
    assert len(drafts)==4
    for d in drafts:
        assert d.record.visit_date=='2030-06-04'
        e=registration_evidence(p,d);sources={s.id:s for s in e.packet.sources}
        trace=e.classification['date_provenance']['visit_date']
        assert trace['kind']=='context' and trace['year_evidence']
        for origin in trace['year_evidence']:
            original=sources[origin['source_id']].pages[origin['page']].words
            assert '2030' in ' '.join(original[i].text for i in origin['words'])
