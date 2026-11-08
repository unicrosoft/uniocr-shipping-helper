"""Opt-in private sample verification. Never opens the normal shipping database."""
from qa_company import synthetic_company,selected_review
from dataclasses import replace,asdict
import hashlib,json,tempfile,time
from pathlib import Path
from PySide6.QtCore import QDate
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
from request_verification import window_for,close
from information_verification import select
from request_document import SourceInput,word_data
from request_review import RecognitionDialog,RequestReview
from request_classification import classify
from request_split import registration_evidence
from shipping_store import ShippingStore,Shipment
from date_reread import KEY,literal
from request_document import read_words

def run(config_path):
    config_path=Path(config_path).resolve();config=json.loads(config_path.read_text(encoding='utf-8'))
    root=config_path.parent;path=Path(config['path']);app=QApplication.instance() or QApplication([])
    report={'passed':False,'checks':[],'production_db_opened':False,'raw_ocr_logged':False,'temporary_db_removed':False}
    win=None;temporary_path=None
    def check(value,caption):
        if not value:raise AssertionError(caption)
        report['checks'].append(caption)
    try:
        check(hashlib.sha256(path.read_bytes()).hexdigest()==config['sha256'],'input fingerprint matches approved sample')
        with tempfile.TemporaryDirectory(prefix='date-sample-',dir=root) as temporary:
            temporary_path=Path(temporary)
            assert temporary_path.parent==root and temporary_path.name.startswith('date-sample-')
            try:
                win=window_for(temporary_path);win.show();app.processEvents()
                seed=win.store.save(synthetic_company(Shipment(customer='보존 확인용 합성 출고')));before=asdict(seed)
                start=time.perf_counter();recognition=RecognitionDialog((SourceInput(path=str(path)),),win)
                check(bool(recognition.exec()) and recognition.packet is not None,'same local OCR completes actual sample')
                packet=recognition.packet;report['seconds']=round(time.perf_counter()-start,3)
                check(all(p.words==p.original_words for s in packet.sources for p in s.pages),'first OCR words text geometry confidence retained')
                without=replace(packet,engine={k:v for k,v in packet.engine.items() if k!=KEY})
                base=classify(without);draft=classify(packet)
                check(base.record.visit_date=='','damaged first-pass date remains unknown without independent reads')
                check(draft.record.special==base.record.special,'special instructions remain literal first-pass OCR')
                for key,value in config['expected'].items():check(getattr(draft.record,key)==value,'expected field '+key)
                check(any(i.quantity==config['quantity'] for i in draft.record.items),'quantity connection unchanged')
                entries=packet.engine.get(KEY,[])
                check(len(entries)==1 and len(entries[0]['reads'])==2,'only one damaged date region is reread twice')
                check([literal(read_words(r['words'])) for r in entries[0]['reads']]==[config['literal']]*2,'two high-confidence image reads agree')
                saved=win.store.register_request(synthetic_company(draft.record),registration_evidence(packet,draft),automatic=True)
                archive=win.store.request_evidence(saved.id)
                check(archive['packet']==packet and archive['packet'].sources[0].data==path.read_bytes(),'archive retains original bytes initial OCR and separate date evidence')
                check(next(t for t in saved.tasks if t.title=='배차 접수').state=='na','visit dispatch NA retained')
                win.shipping_button.click();w=win.workspace;w.day.setDate(QDate.fromString(saved.visit_date,'yyyy-MM-dd'));w.refresh();select(w,saved.id);QTest.qWait(30)
                check(w.current.visit_date==config['expected']['visit_date'] and w.detail.basic_info.isVisible(),'registered visit appears on correct daily date')
                review=selected_review(RequestReview(win.store,packet,win,record=saved,archive=archive));review.show();app.processEvents()
                check(review.visit_date.value()==config['expected']['visit_date'],'review date is automatically filled')
                source_candidates=[review.candidates.topLevelItem(i) for i in range(review.candidates.topLevelItemCount())]
                check(any('재인식 2회 일치' in item.toolTip(1) for item in source_candidates),'review explains date reread separately from first OCR')
                review.done(0);review.deleteLater();app.processEvents()
                check(asdict(win.store.get(seed.id))==before,'unrelated synthetic shipment unchanged')
                db=win.store.path;report['screen_ratio']=win.devicePixelRatioF();close(app,win);win=None
                store=ShippingStore(db)
                try:
                    check(store.request_evidence(saved.id)==archive,'archive originals and date evidence survive closing and reopening DB')
                    check(store.get(saved.id)==saved and classify(store.request_evidence(saved.id)['packet']).record.visit_date==saved.visit_date,'saved date and archived evidence reproduce same classification')
                    check(store.connection.execute('PRAGMA user_version').fetchone()[0]==5,'current database format preserved')
                finally:store.close()
            finally:
                if win is not None:close(app,win);win=None
        report['temporary_db_removed']=not temporary_path.exists()
        check(report['temporary_db_removed'],'disposable private sample database removed')
        check(hashlib.sha256(path.read_bytes()).hexdigest()==config['sha256'],'original document file unchanged')
        report['passed']=True
    except Exception as exc:report['error_type']=type(exc).__name__;report['error_stage']=str(exc) if isinstance(exc,AssertionError) else 'sample verification failed'
    finally:
        if win is not None:close(app,win)
        if temporary_path is not None:report['temporary_db_removed']=not temporary_path.exists()
        (root/'date-verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    return 0 if report['passed'] else 1
