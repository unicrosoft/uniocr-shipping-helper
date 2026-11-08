"""Opt-in synthetic OCR/UI QA; receipt dates are simulated, not the system clock."""
from qa_company import synthetic_company,selected_review
from dataclasses import replace,asdict
import json,tempfile
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont
from PySide6.QtCore import QDate
from PySide6.QtWidgets import QApplication
from request_document import SourceInput
from request_review import RecognitionDialog,RequestReview
from request_classification import classify
from request_split import registration_evidence
from request_dates import REFERENCE,BASIS_CAPTIONS,read_provenance
from request_verification import window_for,close,wait
from shipping_store import ShippingStore,Shipment
from core import selection_text


def run(destination):
    root=Path(destination).resolve();root.mkdir(parents=True,exist_ok=False)
    app=QApplication.instance() or QApplication([])
    report={'passed':False,'checks':[],'synthetic_only':True,'simulated_receipt_dates':True,
            'production_db_opened':False,'temporary_db_removed':False}
    window=None;temporary_path=None
    def check(value,caption):
        if not value:raise AssertionError(caption)
        report['checks'].append(caption)
    cases=(
        ('boundary',['요청일: 2026-12-30','상차일: 1/2'],'2026-12-30','loading_date','needs_review',''),
        ('explicit',['요청일: 2026-12-30','상차일: 2027-01-02'],'2026-12-30','loading_date','explicit','2027-01-02'),
        ('context',['요청일: 2030-06-01','상차일: 6/4'],'2026-11-07','loading_date','context','2030-06-04'),
        ('current',['상차일: 11/10'],'2026-11-07','loading_date','current_year','2026-11-10'),
        ('visit',['요청일: 2026-12-30','특이사항: 합성창고에서 1/2 오후 1시~2시 방문출고 입니다.'],
         '2026-12-30','visit_date','needs_review',''),
    )
    try:
        with tempfile.TemporaryDirectory(prefix='synthetic-date-basis-',dir=root) as temporary:
            temporary_path=Path(temporary);window=window_for(temporary_path);window.show();app.processEvents()
            try:
                seed=window.store.save(synthetic_company(Shipment(customer='보존 확인용 합성 출고')));seed_before=asdict(seed)
                expected={};archives={};kinds=set()
                font=ImageFont.truetype('C:/Windows/Fonts/malgun.ttf',48)
                for name,lines,reference,field,kind,value in cases:
                    image=Image.new('RGB',(2400,1100),'white');draw=ImageDraw.Draw(image)
                    for row,line in enumerate(['합성 출고 요청서','거래처: 합성 연도 검사',*lines]):
                        draw.text((70,60+row*160),line,font=font,fill='black')
                    path=temporary_path/(name+'.png');image.save(path)
                    recognition=RecognitionDialog((SourceInput(path=str(path)),),window)
                    check(bool(recognition.exec()) and recognition.packet is not None,name+' local synthetic OCR')
                    # Replace only test receipt metadata. Document bytes and OCR stay unchanged.
                    packet=replace(recognition.packet,engine={**recognition.packet.engine,REFERENCE:reference})
                    draft=classify(packet);trace=draft.date_provenance[field];kinds.add(trace['kind'])
                    check(getattr(draft.record,field)==value and trace['kind']==kind,name+' date and basis')
                    check(trace['reference_date']==reference and bool(trace['origins']),name+' captured reference and source anchors')
                    if name in ('boundary','visit'):check(trace['reason']=='year_boundary',name+' year boundary reason')
                    check(all(p.words==p.original_words for s in packet.sources for p in s.pages),name+' literal OCR retained')
                    saved=window.store.register_request(synthetic_company(draft.record),registration_evidence(packet,draft),automatic=True)
                    archive=window.store.request_evidence(saved.id)
                    check(archive['packet']==packet and read_provenance(archive['classification']['date_provenance'])==draft.date_provenance,name+' original and trace archived')
                    review=selected_review(RequestReview(window.store,packet,window,record=saved,archive=archive))
                    try:
                        review.show();app.processEvents()
                        title=review.review_labels[field]
                        check(('연도 확인 필요' in title.text()) if not value else BASIS_CAPTIONS[kind] in title.toolTip(),name+' visible review basis')
                        if name=='boundary':
                            candidate=draft.candidates[field][0];page=packet.sources[0].pages[candidate.page]
                            literal=selection_text([page.words[i] for i in candidate.words])
                            review.evidence.view.select(candidate.words);review.evidence.copy_selection()
                            wait(app,lambda:app.clipboard().text()==literal)
                            check('1/2' in literal and '2027' not in literal,'copy keeps source partial date')
                            review.loading.known.setChecked(True);review.loading.day.setDate(QDate(2027,1,2));app.processEvents()
                            check('연도 확인 필요' not in title.text(),'manual year correction shown separately')
                            review.save();saved=window.store.get(saved.id)
                            check(saved.loading_date=='2027-01-02' and window.store.request_evidence(saved.id)==archive,'manual correction preserves initial trace')
                        if name=='visit':check(saved.visit_start=='13:00' and saved.visit_end=='14:00','visit time range retained')
                    finally:review.done(0);review.deleteLater();app.processEvents()
                    expected[saved.id]=asdict(saved);archives[saved.id]=archive
                check(kinds==set(BASIS_CAPTIONS),'all four date categories exercised')
                check(asdict(window.store.get(seed.id))==seed_before,'unrelated synthetic record preserved')
                report['screen_ratio']=window.devicePixelRatioF();db=window.store.path
                close(app,window);window=None;store=ShippingStore(db)
                try:
                    check(all(asdict(store.get(identifier))==value for identifier,value in expected.items()),'database reopen retains saved dates')
                    check(all(store.request_evidence(identifier)==value for identifier,value in archives.items()),'database reopen retains original OCR and date decisions')
                    check(store.connection.execute('PRAGMA user_version').fetchone()[0]==5,'current database format preserved')
                    report['reopen']={'passed':True,'checks':report['checks'][-3:]}
                finally:store.close()
            finally:
                if window is not None:close(app,window);window=None
        report['temporary_db_removed']=not temporary_path.exists()
        check(report['temporary_db_removed'],'temporary synthetic database removed');report['passed']=True
    except Exception as exc:
        report['error_type']=type(exc).__name__
        report['error_stage']=str(exc) if isinstance(exc,AssertionError) else 'date basis verification failed'
    finally:
        if window is not None:close(app,window)
        if temporary_path is not None:report['temporary_db_removed']=not temporary_path.exists()
        (root/'date-basis-verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    return 0 if report['passed'] else 1
