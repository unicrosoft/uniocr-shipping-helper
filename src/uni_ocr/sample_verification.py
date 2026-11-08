"""Explicit local sample QA. Originals/OCR live only in RAM and a disposable DB.

No screenshots, transcription logs, private fixtures or document bytes are emitted.
The caller supplies a local manifest containing paths and content-free expectations.
"""
from qa_company import synthetic_company,selected_review
from dataclasses import asdict
from contextlib import contextmanager
import hashlib,json,tempfile,time
from pathlib import Path
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication,QDialog
from request_verification import window_for,close,wait
from request_document import SourceInput
from request_kind import packet_kind
from request_classification import classify
from request_split import classify_many
from request_review import RecognitionDialog,RequestReview,AttachmentPreview
from shipping_store import Shipment,ShippingStore
from row_location import locate_row


@contextmanager
def close_before_cleanup(callback):
    try:yield
    finally:callback()


def run(config_path):
    from qa_crash_diagnostics import SampleDiagnostics
    with SampleDiagnostics(Path(config_path).resolve().parent) as diagnostic:
        return _run(config_path,diagnostic)


def _run(config_path,diagnostic):
    config_path=Path(config_path).resolve()
    config=json.loads(config_path.read_text(encoding='utf-8'))
    root=config_path.parent
    report={'passed':False,'cases':[],'checks':0,'production_db_opened':False,
            'raw_ocr_logged':False,'originals_unchanged':False,'temporary_db_removed':False}
    report['diagnostics']=diagnostic.metadata()
    report['date_basis_counts']={key:0 for key in ('explicit','current_year','context','needs_review')}
    app=QApplication.instance() or QApplication([])
    def check(value,stage):
        report['stage']=stage
        if not value:raise AssertionError(stage)
        report['checks']+=1
    previous_ready=RecognitionDialog.ready
    captured=[]
    def ready(dialog,packet):
        captured.append(packet);previous_ready(dialog,packet)
    RecognitionDialog.ready=ready
    window=None
    temp_path=None
    try:
        with tempfile.TemporaryDirectory(prefix='sample-qa-',dir=root) as temporary,close_before_cleanup(lambda:close(app,window) if window is not None else None):
            temp_path=Path(temporary)
            assert temp_path.resolve().parent==root.resolve() and temp_path.name.startswith('sample-qa-')
            window=window_for(temp_path);window.show();app.processEvents()
            old=window.store.save(synthetic_company(Shipment(customer='보존 확인용 합성 출고',memo='유지할 합성 메모')))
            old_data=asdict(old);expected_records={};archives={};raw_packets={}
            for item in config['cases']:
                number=item['id'];report['case']=number;path=Path(item['path'])
                check(hashlib.sha256(path.read_bytes()).hexdigest()==item['sha256'],'input fingerprint')
                before={r['id'] for r in window.store.list()};captured.clear();handled=[];errors=[]
                def inspect():
                    dialog=window.request_dialog
                    if not isinstance(dialog,(RequestReview,AttachmentPreview)):return
                    timer.stop();handled.append(True)
                    try:
                        check(item['mode']!='request','non-request stays auxiliary')
                        check({r['id'] for r in window.store.list()}==before,'no automatic non-request save')
                        if isinstance(dialog,RequestReview):
                            value=dialog.value()
                            check(item['mode']=='manual' and not dialog.automatic and not value.customer and not value.items,'purchase order is manual and empty')
                        else:check(item['mode']=='attachment','statement is view-only')
                    except Exception as exc:errors.append(exc)
                    finally:dialog.reject()
                timer=QTimer(window);timer.setInterval(20);timer.timeout.connect(inspect);timer.start()
                start=time.perf_counter()
                diagnostic.checkpoint('before_ocr',number,report['checks'])
                try:window.import_requests((SourceInput(path=str(path)),))
                finally:timer.stop();timer.deleteLater()
                diagnostic.checkpoint('after_ocr',number,report['checks'])
                if errors:raise errors[0]
                check(len(captured)==1,'local OCR completed once')
                packet=captured[0];raw_packets[number]=packet
                check(packet_kind(packet)==item['mode'],'printed document kind')
                check(all(p.words and p.words==p.original_words for s in packet.sources for p in s.pages),'raw OCR retained')
                current={r['id'] for r in window.store.list()};new=current-before
                check(len(new)==len(item['rows']),'shipment count per printed row')
                check(bool(handled)==(item['mode']!='request'),'manual/view-only flow reached')
                drafts=classify_many(packet)
                check(len(drafts)==len(new),'same classification in registration and review')
                saved=[]
                for draft,expected in zip(drafts,item['rows']):
                    candidates=[window.store.get(identifier) for identifier in new]
                    candidate=next((r for r in candidates if window.store.request_evidence(r.id)['classification'].get('row_scope',{}).get('row')==
                                    (draft.row_scope or {}).get('row') and [i.quantity for i in r.items]==expected['quantities']),None)
                    check(candidate is not None,'quantity connected to its own shipment row')
                    record=candidate;new.remove(record.id);saved.append(record)
                    check([i.quantity for i in record.items]==expected['quantities'],'expected printed quantities')
                    if expected.get('requires_unloading'):check(bool(record.unloading_place),'explicit destination retained')
                    for key,value in expected['fields'].items():
                        check(getattr(record,key)==value,'expected field: '+key)
                    check([i.name for i in record.items]==[i.name for i in draft.record.items],'item names saved without alteration')
                    evidence=window.store.request_evidence(record.id);archived=evidence['packet']
                    from request_dates import read_provenance
                    traces=read_provenance(evidence['classification']['date_provenance'])
                    check(all(entry['value']==getattr(record,key) for key,entry in traces.items()),'date basis matches registered fields')
                    check(all(entry['kind']==draft.date_provenance[key]['kind'] and entry['raw_values']==draft.date_provenance[key]['raw_values']
                              for key,entry in traces.items()),'date basis and raw inputs preserved')
                    archived_sources={s.id:s for s in archived.sources}
                    check(all(origin['source_id'] in archived_sources and origin['page']<len(archived_sources[origin['source_id']].pages)
                              and all(0<=index<len(archived_sources[origin['source_id']].pages[origin['page']].words) for index in origin['words'])
                              for entry in traces.values() for key in ('origins','year_evidence') for origin in entry[key]),'date origins remain bound to original pages after row remap')
                    for entry in traces.values():report['date_basis_counts'][entry['kind']]+=1
                    if 'estimated_dates' in expected:
                        check(set(draft.year_estimates)==set(expected['estimated_dates']),'only yearless dates carry estimation provenance')
                        check(evidence['classification'].get('year_estimates',{})==draft.year_estimates,'year estimate basis archived with proposal')
                        check(all(value==packet.engine.get('year_reference_date') for value in draft.year_estimates.values()),'estimate uses captured intake day')
                    check(archived.sources[0].data==packet.sources[0].data and archived.sources[0].pages==packet.sources[0].pages,'archived original bytes and all OCR coordinates')
                    check(window.store.intake(record.id)['state']=='unreviewed','automatic intake remains unreviewed')
                    check(all(c.words and all(0<=i<len(packet.sources[0].pages[c.page].words) for i in c.words)
                              for values in draft.candidates.values() for c in values),'candidate source indices')
                    if draft.row_scope:
                        check(locate_row(packet,draft.row_scope) is not None,'correct original row can be located')
                    expected_records[record.id]=asdict(record);archives[record.id]=evidence
                check(not new,'no extra unmatched registration')
                check(asdict(window.store.get(old.id))==old_data,'existing synthetic record unchanged')
                for record in saved:
                    review=selected_review(RequestReview(window.store,window.store.request_evidence(record.id)['packet'],window,
                        record=record,archive=window.store.request_evidence(record.id)))
                    try:
                        review.show();app.processEvents();visible=review.value()
                        check(all(getattr(visible,key)==getattr(record,key) for key in
                            ('request_date','loading_date','loading_time','unloading_date','unloading_time',
                             'arrival_request','visit_date','visit_start','visit_end')),'review retains all registered dates and literal time requests')
                        estimates=window.store.request_evidence(record.id)['classification'].get('year_estimates',{})
                        check(all('접수 연도 추정' in review.review_labels[key].text() and basis in review.review_labels[key].toolTip()
                                  for key,basis in estimates.items()),'review visibly distinguishes estimated years')
                    finally:review.done(0);review.deleteLater();app.processEvents()
                if saved:
                    check(window.pages.currentIndex()==0 and window.workspace.current.id in {r.id for r in saved},'registered row visible in daily view')
                    first=saved[0]
                    dialog=selected_review(RequestReview(window.store,window.store.request_evidence(first.id)['packet'],window,
                        record=first,archive=window.store.request_evidence(first.id)))
                    try:
                        if first.items:
                            source,page=dialog.evidence.page_refs[0]
                            index=next(i for i,w in enumerate(page.words) if w.text==first.items[0].quantity or w.text==first.items[0].quantity+'박스')
                            dialog.evidence.view.select([index]);dialog.evidence.copy_selection()
                            wait(app,lambda:app.clipboard().text()==page.words[index].text)
                            check(True,'copy keeps literal OCR quantity')
                    finally:dialog.done(0);dialog.deleteLater();app.processEvents()
                report['cases'].append({'id':number,'mode':item['mode'],'auto_shipments':len(saved),'seconds':round(time.perf_counter()-start,3),
                    'words':sum(len(p.words) for s in packet.sources for p in s.pages),
                    'dated_shipments':sum(bool(r.loading_date or r.unloading_date or r.visit_date) for r in saved),
                    'year_estimated_shipments':sum(bool(window.store.request_evidence(r.id)['classification'].get('year_estimates')) for r in saved)})
                diagnostic.checkpoint('case_complete',number,report['checks'])
            # The actual statement accompanies its actual request; it contributes no fields.
            request=raw_packets[config['combined']['request']]
            selected=[next(i for i in config['cases'] if i['id']==config['combined'][key]) for key in ('request','statement')]
            before={r['id'] for r in window.store.list()};captured.clear()
            diagnostic.checkpoint('combined_ocr',0,report['checks'])
            window.import_requests(tuple(SourceInput(path=item['path']) for item in selected))
            check(len(captured)==1,'combined files complete existing GUI OCR flow')
            combined=captured[0]
            draft=classify_many(combined)[0]
            check(len(classify_many(combined))==1,'statement never creates another automatic shipment')
            check(asdict(draft.record)['items']==asdict(classify(request).record)['items'],'statement cannot contaminate request items')
            new={r['id'] for r in window.store.list()}-before
            check(len(new)==1,'combined request and statement produce exactly one GUI intake')
            combined_saved=window.store.get(new.pop())
            combined_archive=window.store.request_evidence(combined_saved.id)
            check([s.data for s in combined_archive['packet'].sources]==[s.data for s in combined.sources],'request and statement originals stored together')
            expected_records[combined_saved.id]=asdict(combined_saved);archives[combined_saved.id]=combined_archive
            # Complete one real sample checklist; unrelated sample records keep their state.
            first=window.store.get(next(iter(expected_records)));first.tasks[0].state='done'
            first=window.store.save(synthetic_company(first));expected_records[first.id]=asdict(first)
            check(first.tasks[0].completed_at!='','checklist completion time saved')
            db=window.store.path
            close(app,window);window=None
            diagnostic.checkpoint('database_reopen',0,report['checks'])
            reopened=ShippingStore(db)
            try:
                check(all(asdict(reopened.get(identifier))==value for identifier,value in expected_records.items()),'reopened shipment dates items and checklist')
                check(all(reopened.request_evidence(identifier)==archive for identifier,archive in archives.items()),'reopened archive originals and OCR unchanged')
                check(asdict(reopened.get(old.id))==old_data,'seed unchanged after database reopen')
            finally:reopened.close()
            check(all(hashlib.sha256(Path(i['path']).read_bytes()).hexdigest()==i['sha256'] for i in config['cases']),'all input files unchanged')
            report['originals_unchanged']=True
            report['automatic_shipments']=sum(c['auto_shipments'] for c in report['cases'])
            report['combined_attachment_test']=True
            report['screen_ratio']=window.devicePixelRatioF() if window is not None else app.primaryScreen().devicePixelRatio()
        report['temporary_db_removed']=not temp_path.exists()
        check(report['temporary_db_removed'],'private test DB removed')
        report['passed']=True
        diagnostic.checkpoint('finished',0,report['checks'])
    except Exception as exc:
        report['error_type']=type(exc).__name__
    finally:
        RecognitionDialog.ready=previous_ready
        if window is not None:close(app,window)
        if temp_path is not None:report['temporary_db_removed']=not temp_path.exists()
        (root/'sample-verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    return 0 if report['passed'] else 1
