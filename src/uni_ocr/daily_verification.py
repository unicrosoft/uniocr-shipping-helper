"""Opt-in daily-work QA with synthetic documents, real OCR, and a fresh process."""
from qa_company import synthetic_proofs
from qa_company import synthetic_company
from dataclasses import asdict
import json
from pathlib import Path
import subprocess
import sys
from PIL import Image
from PySide6.QtCore import QDate
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication,QFileDialog
from request_verification import window_for,wait,close,make_documents,drive
from request_document import SourceInput
from shipping_store import Shipment
from menu_verification import click_review


def run(destination):
    root=Path(destination).resolve();root.mkdir(parents=True,exist_ok=False)
    app=QApplication.instance() or QApplication([]);window=None;report={'passed':False,'checks':[],'synthetic_only':True}
    def check(value,label):
        if not value:raise AssertionError(label)
        report['checks'].append(label)
    try:
        files=make_documents(root);originals={p.name:p.read_bytes() for p in files}
        window=window_for(root);window.show();w=window.workspace
        check(window.pages.currentIndex()==0 and w.mode=='day' and w.day.date()==QDate.currentDate(),'launch defaults to today daily work')
        old=window.store.save(synthetic_company(Shipment(customer='이전 합성 출고')));old_data=asdict(old)
        w.preparation_only.setChecked(True);window.show_search()
        original_dialog=QFileDialog.getOpenFileNames
        try:
            QFileDialog.getOpenFileNames=staticmethod(lambda *a,**kw:([str(p) for p in files],''))
            w.request_button.click()
        finally:QFileDialog.getOpenFileNames=original_dialog
        check(window.request_dialog is None and len(window.store.list())==2,'real OCR automatically registers one case without manual review')
        record=w.current;identifier=record.id;archive=window.store.request_evidence(identifier)
        check(window.pages.currentIndex()==0 and w.mode=='day' and w.selected_id==identifier,'registered case returns selected in daily main')
        check(not w.preparation_only.isChecked(),'hiding preparation filter explicitly cleared on intake')
        check(window.store.intake(identifier)['state']=='unreviewed','new intake is unreviewed independently of active shipping state')
        check(len(archive['packet'].sources)==3 and [len(s.pages) for s in archive['packet'].sources]==[2,1,1],'whole PDF PNG JPG packet preserved as one case')
        check(all(s.data==originals[s.name] for s in archive['packet'].sources),'all source bytes unchanged')
        check(record.customer=='가상상사' and record.recipient=='가상담당자','real OCR auto fills customer and recipient')
        check(len(record.items)==1 and (record.items[0].quantity,record.items[0].unit)==('12','상자'),
              'real OCR splits explicit joined quantity and unit while preserving the document')
        check(record.loading_date=='2026-10-28' and record.loading_time=='09:30' and record.unloading_date=='2026-10-29','real OCR auto fills loading and unloading dates and time')
        check(record.arrival_request=='오전 중' and record.transport=='hired','real OCR auto fills arrival request and transport')
        check('취급 주의' in record.special,'real OCR auto fills special instructions')
        wait(app,lambda:w.detail.task_page.isVisible() and w.detail.task_page.width()>0)
        check('요청서 미검토' in w.daily_list.currentItem().text() and w.detail.task_page.isVisible(),'unreviewed card marker and checklist visibly rendered')
        w.detail.sections['intake'].toggle.click()
        check(w.detail.intake_label.isVisible() and '미검토' in w.detail.intake_label.text(),'folded intake details can be expanded')
        w.detail.sections['intake'].toggle.click()
        synthetic_proofs(window.store,record)
        task=record.tasks[-1];w.detail.task_toggles[task.id].click()
        latest=window.store.get(identifier)
        check(latest.tasks[-1].state=='done' and latest.tasks[-1].completed_at,'daily task can complete before OCR review')
        check(window.store.intake(identifier)['state']=='unreviewed','checklist action does not silently mark OCR reviewed')
        QTest.qWait(60)
        wait(app,lambda:w.detail.task_page.isVisible() and w.detail.task_page.height()>100)
        window.repaint();app.processEvents()
        window.grab().save(str(root/'daily.png'))
        def edit(dialog):
            check(dialog.existing and dialog.inputs['customer'].text()==latest.customer and dialog.loading.value()==latest.loading_date,'auxiliary review opens already populated saved values')
            dialog.inputs['recipient'].setText('나중에 수정한 수신인')
            dialog.grab().save(str(root/'review.png'));dialog.save()
            check(dialog.saved is not None,'later correction saves without reentering optional data')
        drive(app,window,lambda:click_review(app,w),'review',edit)
        saved=window.store.get(identifier)
        check(saved.recipient=='나중에 수정한 수신인' and saved.tasks[-1]==latest.tasks[-1],'later review preserves checklist and only requested field change')
        check(window.store.intake(identifier)['state']=='reviewed' and saved.status=='active','review state independent of shipping completion')
        check(window.store.request_evidence(identifier)==archive,'original OCR and initial classification remain immutable after review')
        window.import_requests((SourceInput(image=Image.new('RGB',(400,240),'white'),name='빈 합성 요청서.png'),))
        unknown=w.current
        check(unknown.customer==unknown.request_date==unknown.loading_date==unknown.unloading_date=='','unreadable fields remain empty with no guessed document dates')
        check(unknown.id!=identifier and window.store.intake(unknown.id)['state']=='unreviewed','unreadable document automatically preserved as separate unreviewed case')
        check('거래처 미확인' in w.daily_list.currentItem().text() and unknown.id in {r['id'] for r in w.rows},'unknown customer case visible on actual receipt day')
        w.intake_queue_button.click()
        check(w.mode=='search' and {r['id'] for r in w.rows}=={unknown.id},'global unreviewed queue excludes reviewed intake independently of dates')
        window.shipping_button.click()
        window.reveal_intake(unknown)
        def cancel(dialog):dialog.reject()
        drive(app,window,lambda:click_review(app,w),'review',cancel)
        check(window.store.intake(unknown.id)['state']=='unreviewed' and window.store.get(unknown.id).customer=='','review cancel retains registered unknown case')
        window.resize(640,480);app.processEvents()
        check(window.width()==640 and w.request_button.isVisible() and w.detail.extra_section.toggle.isVisible(),'daily actions reachable in narrow window')
        window.grab().save(str(root/'narrow.png'))
        check(asdict(window.store.get(old.id))==old_data,'previous shipping data preserved')
        backup=window.store.backup(root/'backup.sqlite3');window.store.restore(backup)
        check(window.store.request_evidence(identifier)==archive and window.store.intake(unknown.id)['state']=='unreviewed','backup restore retains raw originals and both review states')
        config={'synthetic_only':True,'reviewed':identifier,'unreviewed':unknown.id,'task':task.id,
                'records':{row['id']:asdict(window.store.get(row['id'])) for row in window.store.list()}}
        (root/'reopen-config.json').write_text(json.dumps(config,ensure_ascii=False),encoding='utf-8')
        close(app,window);window=None
        command=([sys.executable,'--verify-daily-reopen',str(root)] if getattr(sys,'frozen',False) else
            [sys.executable,str(Path(__file__).with_name('app.py')),'--verify-daily-reopen',str(root)])
        result=subprocess.run(command,capture_output=True,timeout=120,creationflags=subprocess.CREATE_NO_WINDOW)
        reopened=json.loads((root/'reopen-result.json').read_text(encoding='utf-8'))
        check(result.returncode==0 and reopened['passed'],'new process restores real records and review states')
        report.update(passed=True,reopen=reopened,screen_ratio=app.primaryScreen().devicePixelRatio())
    except Exception as exc:report['error']=type(exc).__name__+': '+str(exc)
    finally:
        if window is not None:close(app,window)
        (root/'daily-verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    return 0 if report['passed'] else 1


def reopen(destination):
    root=Path(destination).resolve();config=json.loads((root/'reopen-config.json').read_text(encoding='utf-8'))
    if config.get('synthetic_only') is not True:return 1
    app=QApplication.instance() or QApplication([]);window=None;report={'passed':False,'checks':[]}
    def check(value,label):
        if not value:raise AssertionError(label)
        report['checks'].append(label)
    try:
        window=window_for(root);window.show()
        check(window.pages.currentIndex()==0 and window.workspace.day.date()==QDate.currentDate(),'restart shows daily today')
        check({row['id']:asdict(window.store.get(row['id'])) for row in window.store.list()}==config['records'],'restart preserves all values and task times')
        check(window.store.intake(config['reviewed'])['state']=='reviewed','reviewed marker persists')
        check(window.store.intake(config['unreviewed'])['state']=='unreviewed','unreviewed marker persists')
        check(window.store.get(config['unreviewed']).customer=='','unknown customer preserved without placeholder data')
        check({config['reviewed'],config['unreviewed']}.issubset({r['id'] for r in window.workspace.rows}),'receipt-day cases restored in daily list without duplicates')
        check(window.worker.ocr is None,'reopening daily work does not run OCR again')
        report['passed']=True
    except Exception as exc:report['error']=type(exc).__name__+': '+str(exc)
    finally:
        if window is not None:close(app,window)
        (root/'reopen-result.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    return 0 if report['passed'] else 1
