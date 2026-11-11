"""Explicit, local-only proof-flow QA. No private fixture or business DB path in source."""
from collections import Counter
from contextlib import contextmanager
from dataclasses import asdict
from datetime import datetime
import hashlib,json,sys,tempfile,time
from pathlib import Path
from uuid import uuid4
from PySide6.QtCore import QDate,QTimer,Qt,QEvent
from PySide6.QtWidgets import QFileDialog,QMessageBox,QDialog
from PySide6.QtTest import QTest


def fingerprint(path):
    stat=path.stat()
    with path.open('rb') as stream:digest=hashlib.file_digest(stream,'sha256').hexdigest()
    return {'sha256':digest,'size':stat.st_size,'mtime_ns':stat.st_mtime_ns}


@contextmanager
def response(owner,name,value):
    previous=getattr(owner,name);setattr(owner,name,lambda *a,**k:value)
    try:yield
    finally:setattr(owner,name,previous)


def run(app,config_path):
    from shipping_store import ShippingStore,Shipment,Item
    from shipping_ui import ShippingWorkspace
    from shipping_sort_settings import SortSettings
    from proof_ui import ProofDialog
    from uni_data import proof_review,proof_storage,delivery_storage
    config_path=Path(config_path).resolve()
    config=json.loads(config_path.read_text(encoding='utf-8'))
    if set(config)!={'sample','sha256','shipment'}:raise ValueError('Invalid QA configuration')
    source=Path(config['sample']).resolve();before=fingerprint(source)
    if before['sha256']!=config['sha256']:raise ValueError('QA sample fingerprint differs')
    root=config_path.parent/('proof-flow-'+datetime.now().strftime('%Y%m%d-%H%M%S')+'-'+uuid4().hex[:6]);root.mkdir()
    report={'passed':False,'frozen':bool(getattr(sys,'frozen',False)),'checks':[],
        'raw_ocr_logged':False,'screenshots_saved':False,'business_database_opened':False,
        'library_suites_run':False,'sample_sha256':before['sha256']}
    def check(value,label):
        report['checks'].append({'check':label,'passed':bool(value)})
        if not value:raise AssertionError(label)
    def wait(predicate,label):
        end=time.monotonic()+60
        while time.monotonic()<end:
            app.processEvents()
            if predicate():return
            time.sleep(.01)
        raise AssertionError(label)
    store=workspace=manager=None;temporary=None;started=time.perf_counter()
    app.setQuitOnLastWindowClosed(False)
    try:
        with tempfile.TemporaryDirectory(prefix='proof-qa-',dir=root) as folder:
            temporary=Path(folder)
            def allow_test_databases_only(event,args):
                if event=='sqlite3.connect' and not Path(args[0]).resolve().is_relative_to(temporary):
                    raise PermissionError('QA allows only its disposable database')
            sys.addaudithook(allow_test_databases_only)
            try:
                store=ShippingStore(temporary/'test.sqlite3')
                values=dict(config['shipment']);values['items']=[Item(**item) for item in values['items']]
                record=store.save(Shipment(**values));original_items=asdict(record)['items']
                untouched=store.save(Shipment(customer='보존 확인용 합성 출고',shipping_company='jiwoo'));untouched_before=asdict(untouched)
                proof_storage.set_pallet(store,record,'no',0);delivery_storage.set_completed(store,record,True,0)
                task=next(t for t in record.tasks if t.title=='영수증 처리')
                workspace=ShippingWorkspace(store,sort_settings=SortSettings(temporary/'workspace.ini'))
                workspace.show();workspace.day.setDate(QDate.fromString(record.unloading_date or record.request_date,'yyyy-MM-dd'));workspace.refresh()
                manager=ProofDialog(store,record,'receipt',workspace,task_id=task.id,on_saved=lambda _:workspace.refresh());manager.show();app.processEvents()
                QTest.mouseClick(manager.complete_button,Qt.MouseButton.LeftButton)
                check(next(t for t in store.get(record.id).tasks if t.id==task.id).state=='pending' and bool(manager.error.text()),'missing attachment blocks receipt completion')
                manager.kind.setCurrentIndex(manager.kind.findData('statement'))
                with response(QFileDialog,'getOpenFileNames',([str(source)],'')):QTest.mouseClick(manager.add_button,Qt.MouseButton.LeftButton)
                check(len(manager.rows)==1,'attachment UI preserves one original statement')
                identifier=manager.rows[0]['id']
                wait(lambda:manager.ocr.process is not None or proof_review.statuses(store,record.id)[identifier]['state']=='failed','OCR starts')
                wait(lambda:not manager.ocr.running,'OCR finishes')
                data=proof_review.read(store,record.id,identifier);raw=data['raw']
                check(data['state']=='ready' and raw and raw['offline'],'existing offline OCR completes')
                comparison=data['comparison'];fields=comparison['fields']
                quantities=[f for f in fields if f['field']=='수량'];names=[f for f in fields if f['field']=='품목명']
                from difflib import SequenceMatcher
                report['name_diagnostics']=[{'same_as_expected':f['actual']==item.name,
                    'similarity':round(SequenceMatcher(None,f['actual'],item.name).ratio(),3),
                    'actual_length':len(f['actual']),'expected_length':len(item.name),'linked':bool(f['expected'])}
                    for f,item in zip(names,record.items)]
                report['comparison']={'fields':dict(Counter(f['field'] for f in fields)),
                    'states':dict(Counter(f['state'] for f in fields)),'missing':comparison['missing'],
                    'pages':len(raw['pages']),'words':sum(len(p['words']) for p in raw['pages'])}
                report['geometry_diagnostics']={}
                from uni_data.proof_comparison import _physical_rows,_header_columns,_table_section
                for page in raw['pages']:
                    physical=_physical_rows(page['words'])
                    headers=[(i,_header_columns(words)) for i,words in enumerate(physical)]
                    heads=[(i,col) for i,col in headers if col is not None]
                    report['geometry_diagnostics'][str(page['index'])]={'visual_rows':len(physical),'headers':len(heads),
                        'roles':[[role for _,role,_ in columns] for _,columns in heads],
                        'table_rows':[len(_table_section(page,physical[i],columns,physical[i+1:])) for i,columns in heads]}
                check(len(names)==len(record.items)==len(quantities),'table links exactly the expected item and quantity rows')
                check([f['actual'] for f in quantities]==[item.quantity for item in record.items],'quantity values belong to their own rows')
                from uni_data.proof_comparison import normalized
                check(all(q['expected']==item.quantity if normalized(name['actual'])==normalized(item.name)
                          else not name['expected'] and not q['expected'] and q['state']=='확인 필요'
                          for name,q,item in zip(names,quantities,record.items)),
                      'exact item names link correctly; OCR spelling differences stay unassigned and require review')
                dates=[f for f in fields if f['field']=='문서 일자']
                check(bool(dates) and all(f['state']=='확인 필요' for f in dates),'table document dates remain literal manual-review references')
                check(hashlib.sha256(proof_review.original(store,record.id,identifier).data).hexdigest()==before['sha256'],'stored attachment bytes unchanged')
                check(next(t for t in store.get(record.id).tasks if t.id==task.id).state=='pending','OCR never completes checklist automatically')
                check(proof_review.summaries(store)[record.id]['warning'],'unreviewed evidence remains visible as warning')
                report['comparison']={'fields':dict(Counter(f['field'] for f in fields)),
                    'states':dict(Counter(f['state'] for f in fields)),'missing':comparison['missing'],
                    'pages':len(raw['pages']),'words':sum(len(p['words']) for p in raw['pages'])}
                errors=[];inspected=[]
                def inspect_review():
                    dialog=manager.review_dialog
                    if dialog is None or not dialog.isVisible():return
                    timer.stop()
                    try:
                        check(bool(dialog.raw.toPlainText()) and bool(dialog.view.words),'review shows original and raw OCR')
                        check(dialog.table.rowCount()==len(fields),'actual review table contains extracted fields')
                        index=fields.index(quantities[0]);dialog.focus_source(index,0)
                        selected=[dialog.view.words[i] for i in dialog.view.selected]
                        check(len({w.line for w in selected})>=2 and quantities[0]['actual'] in [w.text for w in selected],
                              'comparison click highlights the original physical row across OCR regions')
                        dialog.note.setPlainText('로컬 시험: 원본 대조 후 사용자 확인 조작 모사')
                        with response(QMessageBox,'question',QMessageBox.StandardButton.Yes):QTest.mouseClick(dialog.confirm_button,Qt.MouseButton.LeftButton)
                        check(bool(proof_review.read(store,record.id,identifier)['verified_at']),'explicit human-confirmation action persists')
                        check(next(t for t in store.get(record.id).tasks if t.id==task.id).state=='pending','human confirmation does not auto-complete checklist')
                        inspected.append(True)
                    except Exception:errors.append(True)
                    finally:dialog.note.clear();dialog.reject()
                timer=QTimer(manager);timer.setInterval(20);timer.timeout.connect(inspect_review);timer.start()
                manager.open_review();timer.stop()
                check(bool(inspected) and not errors,'review returns safely to attachment manager')
                confirmed_at=proof_review.read(store,record.id,identifier)['verified_at']
                check(not proof_review.summaries(store)[record.id]['warning'],'review resolves warning on delivered non-pallet shipment')
                QTest.mouseClick(manager.complete_button,Qt.MouseButton.LeftButton);app.processEvents()
                completed=next(t for t in store.get(record.id).tasks if t.id==task.id)
                check(completed.state=='done' and bool(completed.completed_at) and manager.result()==QDialog.DialogCode.Accepted,'manual receipt completion records timestamp')
                workspace.refresh();app.processEvents()
                check(workspace.detail.task_toggles[task.id].isChecked(),'daily detail reflects saved completion')
                check(asdict(store.get(record.id))['items']==original_items and asdict(store.get(untouched.id))==untouched_before,'shipment items and unrelated record are preserved')
                manager.reject();manager.deleteLater();manager=None;workspace.close();workspace.deleteLater();workspace=None
                app.sendPostedEvents(None,QEvent.Type.DeferredDelete);app.processEvents();store.close();store=None
                store=ShippingStore(temporary/'test.sqlite3');reopened=proof_review.read(store,record.id,identifier)
                check(reopened['raw']==raw and reopened['verified_at']==confirmed_at,'reopen preserves original OCR and human confirmation')
                check(next(t for t in store.get(record.id).tasks if t.id==task.id).completed_at==completed.completed_at,'reopen preserves checklist completion timestamp')
                check(not proof_review.summaries(store)[record.id]['warning'],'reopen preserves resolved warning')
                check(hashlib.sha256(proof_review.original(store,record.id,identifier).data).hexdigest()==before['sha256'],'reopen preserves attached original')
                report['passed']=True
            finally:
                if manager is not None:manager.reject();manager.deleteLater()
                if workspace is not None:workspace.close();workspace.deleteLater()
                app.sendPostedEvents(None,QEvent.Type.DeferredDelete);app.processEvents()
                if store is not None:store.close()
    except Exception as exc:report['failure_type']=type(exc).__name__
    finally:
        report['temporary_database_removed']=temporary is not None and not temporary.exists()
        report['sample_unchanged']=fingerprint(source)==before
        report['elapsed_seconds']=round(time.perf_counter()-started,3)
        report['passed']=report['passed'] and report['temporary_database_removed'] and report['sample_unchanged']
        (root/'result.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    return 0 if report['passed'] else 1
