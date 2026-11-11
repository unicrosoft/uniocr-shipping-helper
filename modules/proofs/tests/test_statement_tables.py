"""Proof-feature regressions, without a library-wide suite or private fixtures."""
from copy import deepcopy
import pytest
from shipping_store import Shipment,Item
from uni_data.proof_comparison import compare


def page(*,scale=1,offset=0,split_headers=False):
    words=[]
    def word(text,x,y,width=70,confidence=.99,line=None):
        words.append({'text':text,'polygon':[[x*scale+offset,y*scale],[(x+width)*scale+offset,y*scale],
            [(x+width)*scale+offset,(y+20)*scale],[x*scale+offset,(y+20)*scale]],
            'line':len(words) if line is None else line,'order':0,'confidence':confidence})
    for x,text in ((20,'년/월/일'),(180,'품목명'),(400,'규격'),(600,'수량'),(730,'단가'),(850,'금액')):
        if text=='품목명' and split_headers:
            for n,t in enumerate(('품','목','명')):word(t,x+n*20,100,18,line=50)
        else:word(text,x,100)
    for y,name,quantity,code in ((145,'합성 컵','12','A100'),(205,'합성 뚜껑','24','B200')):
        word('26/11/20',20,y,80);word(name,180,y,100);word('25p*20/box',400,y-7,140)
        word('코드:'+code,400,y+17,110);word(quantity,600,y,70)
        word('9,999',730,y);word('119,988',850,y,90)
    word('합계',180,265);word('36',600,265)
    word('전화',180,750);word('123',600,750)
    return {'index':0,'width':int(1100*scale+offset),'height':int(1000*scale),'words':words}


def record():
    return Shipment(customer='합성 거래처',items=[Item('합성 컵','12','박스','25p*20/box 코드:A100'),
                                                Item('합성 뚜껑','24','박스','25p*20/box 코드:B200')])


@pytest.mark.parametrize('scale,offset',[(1,0),(.6,17),(2.2,400)])
def test_separate_ocr_regions_form_columns_and_keep_wrapped_specs_in_own_row(scale,offset):
    source=page(scale=scale,offset=offset);before=deepcopy(source)
    result=compare(record(),[source],kind='statement')
    names=[f for f in result['fields'] if f['field']=='품목명']
    quantities=[f for f in result['fields'] if f['field']=='수량']
    specs=[f for f in result['fields'] if f['field']=='규격']
    assert [f['actual'] for f in names]==['합성 컵','합성 뚜껑']
    assert [f['actual'] for f in quantities]==['12','24']
    assert all(f['state']=='일치' for f in names+quantities+specs)
    assert [f['actual'] for f in specs]==[i.specification for i in record().items]
    assert len(quantities[0]['lines'])>=2 and set(quantities[0]['lines']).isdisjoint(quantities[1]['lines'])
    dates=[f for f in result['fields'] if f['field']=='문서 일자']
    assert len(dates)==2 and all(f['actual']=='26/11/20' and f['state']=='확인 필요' for f in dates)
    assert source==before


def test_header_fragments_share_geometry_without_changing_original_words():
    source=page(split_headers=True);before=deepcopy(source)
    fields=compare(record(),[source],kind='statement')['fields']
    assert [f['actual'] for f in fields if f['field']=='수량']==['12','24']
    assert source==before


@pytest.mark.parametrize('text',['1O','12+3','미정'])
def test_uncertain_quantities_are_not_replaced_or_taken_from_price_column(text):
    source=page();next(w for w in source['words'] if w['text']=='12')['text']=text
    fields=compare(record(),[source],kind='statement')['fields']
    quantities=[f for f in fields if f['field']=='수량']
    assert quantities[0]['actual']==text and quantities[0]['state']=='확인 필요'
    assert quantities[1]['actual']=='24'


def test_low_confidence_header_keeps_comparison_uncertain():
    source=page();next(w for w in source['words'] if w['text']=='수량')['confidence']=.4
    fields=compare(record(),[source],kind='statement')['fields']
    assert all(f['state']=='확인 필요' for f in fields if f['field']=='수량')


@pytest.mark.parametrize('confidence,expected',[(.5,2),(.99,0)])
def test_one_character_header_candidate_requires_uncertainty_and_exact_adjacent_headers(confidence,expected):
    source=page();word=next(w for w in source['words'] if w['text']=='품목명');word.update(text='품록명',confidence=confidence)
    before=deepcopy(source);fields=compare(record(),[source],kind='statement')['fields']
    quantities=[f for f in fields if f['field']=='수량']
    assert len(quantities)==expected
    assert all(f['state']=='확인 필요' and '불확실한 표 머리글' in f['reason'] for f in quantities)
    assert source==before
    source['words']=[w for w in source['words'] if w['text']!='규격']
    assert not [f for f in compare(record(),[source],kind='statement')['fields'] if f['field']=='수량']


def test_missing_header_and_quantity_do_not_borrow_from_another_row():
    source=page();source['words']=[w for w in source['words'] if w['text']!='12']
    fields=compare(record(),[source],kind='statement')['fields']
    assert [f['actual'] for f in fields if f['field']=='수량']==['24']
    source['words']=[w for w in source['words'] if w['text']!='수량']
    assert not [f for f in compare(record(),[source],kind='statement')['fields'] if f['field']=='수량']


def test_item_spelling_difference_never_forces_a_quantity_match_to_another_item():
    source=page();next(w for w in source['words'] if w['text']=='합성 컵')['text']='합셩 컵'
    before=deepcopy(source);fields=compare(record(),[source],kind='statement')['fields']
    names=[f for f in fields if f['field']=='품목명'];quantities=[f for f in fields if f['field']=='수량']
    assert names[0]['actual']=='합셩 컵' and not names[0]['expected']
    assert quantities[0]['actual']=='12' and not quantities[0]['expected'] and quantities[0]['state']=='확인 필요'
    assert quantities[1]['expected']=='24' and source==before


def test_original_line_identity_still_selects_all_words_of_comparison_row(qapp,store):
    from proof_review_ui import ProofReviewDialog
    source=page();field=next(f for f in compare(record(),[source],kind='statement')['fields'] if f['field']=='수량')
    from uni_data.evidence import read_words
    class View:
        words=read_words(source['words'])
        def select(self,selected):self.selected=selected
    class Page:
        def setValue(self,value):assert value==1
    class Review:
        fields=[field];page=Page();view=View()
    review=Review();ProofReviewDialog.focus_source(review,0,0)
    chosen=[review.view.words[i] for i in review.view.selected]
    assert len({w.line for w in chosen})>=2
    assert '12' in [w.text for w in chosen] and '24' not in [w.text for w in chosen]


def test_queued_proof_work_does_not_outlive_its_qobject(qapp,store,monkeypatch):
    import sys
    from PySide6.QtCore import QEvent
    from proof_ocr import ProofOCR
    record=store.save(Shipment(customer='합성',shipping_company='jiwoo'))
    errors=[];monkeypatch.setattr(sys,'excepthook',lambda *args:errors.append(args[0]))
    owner=ProofOCR(store,record.id);owner.enqueue([]);owner.deleteLater()
    qapp.sendPostedEvents(None,QEvent.Type.DeferredDelete);qapp.processEvents()
    assert not errors
