from dataclasses import asdict,replace
from io import BytesIO
from pathlib import Path
from uuid import uuid4
import hashlib
import threading
import pytest
from PIL import Image
from core import Word,Document,rotate_page
from request_document import (PageEvidence,SourceEvidence,RequestPacket,SourceInput,PageOverride,
                              BytesDocument,build_packet,png_bytes,RequestError)
from request_classification import classify,date_value,time_value


def words(lines):
    result=[]
    for line,text in enumerate(lines):
        x=20
        for order,token in enumerate(text.split()):
            width=len(token)*12
            result.append(Word(token,((x,20+line*40),(x+width,20+line*40),
                (x+width,45+line*40),(x,45+line*40)),line,order,.95))
            x+=width+12
    return tuple(result)


def packet(lines, *, extra=(), original=None):
    image=png_bytes(Image.new('RGB',(1600,2000),'white'))
    sources=[]
    for index,contents in enumerate((lines,*extra)):
        used=words(contents)
        page=PageEvidence(0,1600,2000,0,image,used,words(original) if original is not None else used)
        sources.append(SourceEvidence(uuid4().hex,f'가상 요청서 {index+1}.png','image/png',image,
                       hashlib.sha256(image).hexdigest(),(page,)))
    return RequestPacket(tuple(sources),{'engine':'synthetic test','offline':True,'year_reference_date':'2026-11-07'})


def test_labeled_fields_items_and_star_are_proposals_with_source_positions():
    source=packet(['요청일: 2026-10-27','수신인: 가상 수신','거래처명: 가상상사','상차지: 합성 상차장',
        '하차지: 합성 하차장','상차예정일: 2026-10-28 09:30','하차예정일: 2026-10-29',
        '도착요청시간: 오전 중','운송구분: 자차','지정기사명: 합성기사',
        '품목: 합성품목A 수량: 1O 단위: 상자','품목: 합성품목B 수량: 2.5 단위: kg','특이사항: ★ 취급 주의'])
    before=source
    result=classify(source)
    r=result.record
    assert (r.customer,r.recipient,r.loading_place,r.unloading_place)==('가상상사','가상 수신','합성 상차장','합성 하차장')
    assert (r.request_date,r.loading_date,r.loading_time,r.unloading_date,r.arrival_request)==(
        '2026-10-27','2026-10-28','09:30','2026-10-29','오전 중')
    assert r.transport=='own' and r.driver=='합성기사' and r.urgent
    assert [(i.name,i.quantity,i.unit) for i in r.items]==[('합성품목A','1O','상자'),('합성품목B','2.5','kg')]
    assert source==before and result.candidates['customer'][0].source_id==source.sources[0].id
    assert result.candidates['customer'][0].line==2 and result.candidates['customer'][0].words
    assert result.evidence()['proposed']['loading_date']=='2026-10-28'


def test_conflicting_fields_across_pages_are_not_silently_selected():
    source=packet(['거래처: 가상A','상차일: 2026-10-28'],extra=(['거래처: 가상B','상차일: 2026-10-29'],))
    result=classify(source)
    assert result.record.customer==result.record.loading_date==''
    assert len(result.candidates['customer'])==2 and any('서로 다른' in w for w in result.warnings)
    assert len({c.source_id for c in result.candidates['customer']})==2


def test_identical_repeated_labels_keep_all_evidence_without_duplicate_choice():
    result=classify(packet(['거래처: 가상A'],extra=(['거래처: 가상A'],)))
    assert result.record.customer=='가상A' and len(result.candidates['customer'])==2


@pytest.mark.parametrize('value',['10/28','내일','익일 오전','2026-02-30','2026-10-28 오후 중'])
def test_unconfirmed_date_is_not_guessed(value):
    result=classify(packet([f'상차일: {value}','상차시간: 09:30','특이사항: ★ 긴급']))
    if value=='10/28':
        assert result.record.loading_date=='2026-10-28' and result.record.loading_time=='09:30'
        assert result.year_estimates=={'loading_date':'2026-11-07'}
    else:assert result.record.loading_date==result.record.loading_time==''
    assert result.record.unloading_date==''
    assert result.record.urgent and result.candidates['loading_date'][0].value==value


@pytest.mark.parametrize('value,expected',[('09:30','09:30'),('오후 1:05','13:05'),('오전 12시','00:00'),
    ('오후 12시','12:00'),('25:00',''),('오전 중','')])
def test_exact_time_conversion_only(value,expected):
    assert time_value(value)==expected


def test_unlabelled_text_and_mixed_codes_are_not_inferred_or_corrected():
    result=classify(packet(['LOCAL123 O0 I1 1O O1OI','가상 품목 30 상자','운송구분: 자차/용차']))
    assert result.record.customer=='' and not result.record.items and result.record.transport=='unknown'
    assert result.candidates['transport'][0].value=='자차/용차'


def test_adjacent_labeled_item_quantity_is_paired_but_not_across_unrelated_labels():
    result=classify(packet(['품목: 합성A','수량: 12','품목: 합성B','거래처: 합성상사','수량: 9']))
    assert [(i.name,i.quantity) for i in result.record.items]==[('합성A','12')]


@pytest.mark.parametrize('suffix',['.png','.jpg','.pdf'])
def test_immutable_byte_decode_matches_existing_renderer_and_preserves_original(tmp_path,suffix):
    image=Image.new('RGB',(901,401),'white');image.putpixel((123,45),(17,55,122))
    path=tmp_path/('synthetic'+suffix)
    image.save(path)
    data=path.read_bytes()
    original=Document(path);reader=BytesDocument(data,path.name)
    try:
        expected=original.render(0);actual=reader.render(0)
        assert expected.size==actual.size and expected.tobytes()==actual.tobytes()
    finally:original.close();reader.close()
    assert path.read_bytes()==data


def test_whole_pdf_recognizes_every_page_in_order(tmp_path):
    image=Image.new('RGB',(300,200),'white')
    file=tmp_path/'synthetic.pdf'
    image.save(file,save_all=True,append_images=[image,image])
    class Engine:
        calls=0
        def recognize(self,image):self.calls+=1;return list(words([f'쪽 {self.calls}']))
    engine=Engine()
    result=build_packet((SourceInput(path=str(file)),),engine=engine)
    assert engine.calls==3 and [p.index for p in result.sources[0].pages]==[0,1,2]
    assert result.sources[0].data==file.read_bytes()
    assert result.sources[0].sha256==hashlib.sha256(file.read_bytes()).hexdigest()


def test_existing_rotation_adopted_and_first_ocr_are_preserved_without_rerecognizing(tmp_path):
    image=Image.new('RGB',(300,200),'white')
    path=tmp_path/'synthetic.png';image.save(path)
    first=words(['原 O1OI']);adopted=words(['사용 O1OI'])
    override=PageOverride(image.copy(),1,adopted,first,True)
    class Never:
        def recognize(self,image):raise AssertionError('existing OCR was replaced')
    result=build_packet((SourceInput(path=str(path),overrides={0:override}),),engine=Never())
    page=result.sources[0].pages[0]
    assert page.words==adopted and page.original_words==first and page.enhanced
    assert (page.width,page.height,page.rotation)==(200,300,1)


def test_changed_file_rejects_cached_ocr_instead_of_attaching_wrong_original(tmp_path):
    path=tmp_path/'synthetic.png';Image.new('RGB',(300,200),'black').save(path)
    override=PageOverride(Image.new('RGB',(300,200),'white'),0,(),())
    with pytest.raises(RequestError,match='내용이 다릅니다'):
        build_packet((SourceInput(path=str(path),overrides={0:override}),))


def test_cancelled_whole_document_import_does_not_return_partial_packet(tmp_path):
    file=tmp_path/'synthetic.pdf';image=Image.new('RGB',(300,200),'white')
    image.save(file,save_all=True,append_images=[image])
    cancel=threading.Event()
    class Engine:
        def recognize(self,image):cancel.set();return []
    with pytest.raises(RequestError,match='취소'):
        build_packet((SourceInput(path=str(file)),),engine=Engine(),cancelled=cancel.is_set)
    assert list(tmp_path.iterdir())==[file]


def test_known_label_inside_remarks_is_not_misclassified_as_driver():
    result=classify(packet(['거래처: 합성상사','특이사항: 기사명: 미정으로 작성 후 연락']))
    assert result.record.driver==''
    assert result.record.special=='기사명: 미정으로 작성 후 연락'


def test_page_count_change_rejects_current_ocr_even_if_first_page_still_matches(tmp_path):
    image=Image.new('RGB',(300,200),'white');path=tmp_path/'synthetic.png';image.save(path)
    with pytest.raises(RequestError,match='페이지 수'):
        build_packet((SourceInput(path=str(path),expected_count=2),))
