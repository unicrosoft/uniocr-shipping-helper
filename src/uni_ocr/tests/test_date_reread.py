"""Date pixels supply literal candidates; classification owns the intake-year policy."""
from shipping_store import SCHEMA_VERSION
from qa_company import synthetic_company
from dataclasses import replace,asdict
from copy import deepcopy
from io import BytesIO
import json,hashlib
import pytest
from PIL import Image
from core import Word
from request_document import SourceInput,PageOverride,build_packet,RequestError
from request_classification import classify
from request_split import registration_evidence
from shipping_store import ShippingStore
from date_reread import targets,run,KEY,literal,confirmed,MAX_TARGETS
from test_request_document import packet,words

TEXT='두레로에서11/1이(화)오후1시~2시 방문출고 입니다.'

def evidence(text=TEXT,year='요청일: 2026-11-06'):
    return packet(['출고요청',year,'거래처: 가상 상사','특이사항: '+text])

class Engine:
    def __init__(self,outputs=('11/10(화)','11/10(화)'),confidence=.96,fail=False):
        self.outputs=iter(outputs);self.calls=0;self.confidence=confidence;self.fail=fail
    def recognize(self,image):
        self.calls+=1
        if self.fail:raise RuntimeError('synthetic optional read failure')
        return [Word(next(self.outputs),((2,2),(min(90,image.width-2),2),(min(90,image.width-2),min(25,image.height-2)),(2,min(25,image.height-2))),0,0,self.confidence)]

def reread(p,engine):
    source=p.sources[0];page=source.pages[0];image=Image.open(BytesIO(page.image))
    records=run(image,page,targets(page.words),engine,source.sha256)
    return replace(p,engine={**p.engine,KEY:records})

def test_matching_pixel_reads_fill_date_without_rewriting_original_text_or_geometry():
    p=evidence();base=deepcopy(p);engine=Engine();supplemented=reread(p,engine)
    r=classify(supplemented);assert r.record.visit_date=='2026-11-10' and engine.calls==2
    assert p==base and supplemented.sources==p.sources
    assert r.record.special==classify(p).record.special
    c=r.candidates['visit_date'][0]
    assert c.original_value=='11/10(화)' and '11/1이' in c.raw_line and c.words

@pytest.mark.parametrize('outputs,confidence',[
    (('11/10(화)','11/17(화)'),.99), (('11/10(화)','11/10(화)'),.89),
    (('11/10(화)',''),.99),(('11/10(화)','11/10(수)'),.99),
    (('11/10(화) 11/17(화)','11/10(화)'),.99), (('11/20(화)','11/20(화)'),.99),
    (('11/1이(화)','11/1이(화)'),.99),
])
def test_disagreeing_low_confidence_missing_or_incompatible_reads_keep_unknown(outputs,confidence):
    assert classify(reread(evidence(),Engine(outputs,confidence))).record.visit_date==''

@pytest.mark.parametrize('year',['','요청일: 2027-11-06'])
def test_missing_year_or_weekday_conflict_is_not_repaired_by_current_date(year):
    r=classify(reread(evidence(year=year),Engine())).record
    assert r.visit_date==('2026-11-10' if not year else '') and r.visit_start=='13:00'

@pytest.mark.parametrize('key,value',[
    ('source_sha256','wrong'),('image_sha256','wrong'),('anchor','wrong'),('page',1),('bounds',[0,0,20,20]),('version',99),
])
def test_stale_or_unrelated_saved_evidence_is_never_applied(key,value):
    p=reread(evidence(),Engine());p.engine[KEY][0][key]=value
    assert classify(p).record.visit_date==''

def test_optional_retry_failure_keeps_original_packet_and_uncertain_date():
    p=evidence();supplemented=reread(p,Engine(fail=True))
    assert p.sources==supplemented.sources and classify(supplemented).record.visit_date==''

def test_cancel_between_reads_never_yields_partial_evidence():
    p=evidence();s=p.sources[0];page=s.pages[0];engine=Engine()
    with pytest.raises(RequestError):run(Image.open(BytesIO(page.image)),page,targets(page.words),engine,s.sha256,cancelled=lambda:engine.calls>0)
    assert engine.calls==1

def test_clear_date_negation_and_general_documents_do_not_add_ocr_calls():
    assert not targets(evidence(TEXT.replace('11/1이','11/10')).sources[0].pages[0].words)
    assert not targets(evidence(TEXT+' 방문출고 아님').sources[0].pages[0].words)
    assert not targets(packet(['상차일:11/1이(화)']).sources[0].pages[0].words)

def test_reread_budget_is_bounded_per_page():
    p=packet([TEXT for _ in range(12)])
    assert len(targets(p.sources[0].pages[0].words))==MAX_TARGETS

def test_cached_ocr_intake_adds_evidence_without_replacing_user_ocr(tmp_path):
    p=evidence();page=p.sources[0].pages[0];image=Image.open(BytesIO(page.image)).convert('RGB')
    engine=Engine();original=words(['최초 원문 그대로'])
    override=PageOverride(image.copy(),0,page.words,original)
    built=build_packet((SourceInput(name='synthetic.png',image=image,overrides={0:override}),),engine=engine)
    assert built.sources[0].pages[0].words==page.words and built.sources[0].pages[0].original_words==original
    assert classify(built).record.visit_date=='2026-11-10' and engine.calls==2
    path=tmp_path/'synthetic.sqlite3';store=ShippingStore(path)
    d=classify(built);saved=store.register_request(synthetic_company(d.record),registration_evidence(built,d),automatic=True)
    store.close();store=ShippingStore(path);archive=store.request_evidence(saved.id)
    assert archive['packet']==built and classify(archive['packet']).record.visit_date=='2026-11-10'
    assert store.get(saved.id).visit_date=='2026-11-10' and store.connection.execute('PRAGMA user_version').fetchone()[0]==SCHEMA_VERSION
    store.close()

def test_full_year_weekday_and_invalid_calendar_dates_must_match():
    for raw in ('2026/11/1이(화)','2026/02/2이(월)'):
        p=evidence(TEXT.replace('11/1이(화)',raw))
        text='2026/11/1(화)' if '11/' in raw else '2026/02/29(월)'
        assert classify(reread(p,Engine((text,text)))).record.visit_date==''
