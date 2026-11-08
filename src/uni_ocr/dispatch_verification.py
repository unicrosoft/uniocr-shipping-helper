"""Opt-in advisory dispatch GUI/restart QA using synthetic records and archived source words."""
from qa_company import synthetic_company
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from PySide6.QtCore import QDate,QTime
from PySide6.QtWidgets import QApplication
from dispatch_plan import suggest,needs_review
from dispatch_ui import DispatchEditor
from shipping_store import Shipment
from request_classification import classify
from request_storage import RegistrationEvidence
from request_review import ArchiveViewer
from request_verification import window_for,wait,close
from dictionary_verification import fixture,drive


def run(destination):
    root=Path(destination).resolve();root.mkdir(parents=True,exist_ok=False)
    app=QApplication.instance() or QApplication([])
    report={'passed':False,'synthetic_only':True,'checks':[]};window=None
    def check(value,label):
        if not value:raise AssertionError(label)
        report['checks'].append(label)
    try:
        window=window_for(root);window.show();app.processEvents()
        area=window.screen().availableGeometry()
        window.resize(min(1120,area.width()-24),min(820,area.height()-48));app.processEvents()
        today=QDate.currentDate();day=today.toString('yyyy-MM-dd')
        old=window.store.save(synthetic_company(Shipment(customer='이전 수동 합성 출고',memo='기존 체크리스트와 메모 보존',request_date=day)))
        old_before=asdict(old)
        window.store.approve_dictionary('label','고객사','customer')
        window.store.approve_dictionary('customer','가상A(주)','주식회사 가상A')
        dictionary=window.store.dictionary_entries()
        packet=fixture();draft=classify(packet,dictionary)
        draft.record.request_date=day;draft.record.loading_date=today.addDays(1).toString('yyyy-MM-dd');draft.record.loading_time='09:00'
        draft.record.transport='own'
        record=window.store.register_request(synthetic_company(draft.record),RegistrationEvidence(packet,draft.evidence()))
        archive=window.store.request_evidence(record.id);before=asdict(record)
        workspace=window.workspace;workspace.selected_id=record.id;workspace.refresh();app.processEvents()
        check(suggest(record).day==day and suggest(record).clock=='16:00','tomorrow morning loading suggests today at 1600')
        check(day+' 16:00' in workspace.detail.dispatch_summary.text(),'daily detail visibly displays advisory preparation time')
        check(window.store.dispatch_plan(record.id) is None and not window.store.dispatch_history(record.id),
              'viewing recommendation creates no plan history or extension')
        for transport in ('own','hired'):
            check(suggest(Shipment(customer='합성',loading_date=record.loading_date,loading_time='09:00',transport=transport)).day==day,
                  'morning rule supports '+transport+' transport')
        check(not suggest(Shipment(customer='합성',loading_date=record.loading_date,loading_time='12:00')).day,'noon and afternoon are not guessed')
        check(not suggest(Shipment(customer='합성',loading_date=record.loading_date)).day,'unknown clock is not guessed')
        past=today.addDays(-1).toString('yyyy-MM-dd')
        def set_manual(dialog,clock='15:20'):
            dialog.mode.setCurrentIndex(dialog.mode.findData('custom'))
            dialog.schedule.known.setChecked(True);dialog.schedule.day.setDate(QDate.fromString(past,'yyyy-MM-dd'))
            dialog.schedule.time_known.setChecked(True);dialog.schedule.time.setTime(QTime.fromString(clock,'HH:mm'))
        def first_edit(dialog):
            check(dialog.width()<=area.width() and dialog.height()<=area.height(),'dispatch editor fits available screen at current DPI')
            set_manual(dialog);dialog.grab().save(str(root/'editor.png'));dialog.save_button.click()
            check(dialog.saved,'explicit GUI save persists user-selected preparation time')
        drive(app,workspace.detail.dispatch_edit.click,lambda:workspace.dispatch_editor,first_edit)
        plan=window.store.dispatch_plan(record.id)
        check((plan.day,plan.clock)==(past,'15:20'),'manual override can differ from recommendation including a past time')
        check(asdict(window.store.get(record.id))==before,'past preparation time never closes shipment or completes checklist')
        check(past+' 15:20' in workspace.detail.dispatch_summary.text() and day+' 16:00' in workspace.detail.dispatch_summary.text(),
              'manual and recommended times remain separately visible')
        def change_loading(dialog):
            dialog.loading.day.setDate(today.addDays(3));dialog.save_button.click()
            check(dialog.saved is not None,'normal shipping edit can change loading schedule')
        drive(app,workspace.edit_button.click,lambda:workspace.editor,change_loading)
        changed=window.store.get(record.id)
        check(window.store.dispatch_plan(record.id)==plan and needs_review(changed,plan),'loading change preserves override and requests review')
        check(today.addDays(2).toString('yyyy-MM-dd')+' 16:00' in workspace.detail.dispatch_summary.text(),
              'advisory recalculates for changed loading date without overwriting manual time')
        check('다시 확인' in workspace.detail.dispatch_summary.text(),'changed schedule review warning is shown')
        def confirm(dialog):
            check(dialog.changed.text() and dialog.value()==('custom',past,'15:20'),'review dialog retains previous manual value')
            dialog.save_button.click();check(dialog.saved,'explicit reconfirmation records new loading context')
        drive(app,workspace.detail.dispatch_edit.click,lambda:workspace.dispatch_editor,confirm)
        check(not needs_review(changed,window.store.dispatch_plan(record.id)),'reconfirmation clears warning without changing chosen time')
        def reset(dialog):
            dialog.mode.setCurrentIndex(dialog.mode.findData('suggested'));dialog.save_button.click()
            check(dialog.saved,'GUI can reset manual override to advisory display')
        drive(app,workspace.detail.dispatch_edit.click,lambda:workspace.dispatch_editor,reset)
        check(not window.store.dispatch_plan(record.id).day and '15:20' in workspace.history.toPlainText(),
              'reset keeps previous manual time in history')
        def final_edit(dialog):
            set_manual(dialog,'14:40');dialog.save_button.click();check(dialog.saved,'cleared override can be set again')
        drive(app,workspace.detail.dispatch_edit.click,lambda:workspace.dispatch_editor,final_edit)
        final=window.store.dispatch_plan(record.id)
        check(len(window.store.dispatch_history(record.id))==4,'create confirm reset and reassign each retain their history')
        workspace.detail.ensureWidgetVisible(workspace.detail.dispatch_edit);app.processEvents()
        window.grab().save(str(root/'daily.png'))
        window.resize(640,480);app.processEvents();workspace.detail.ensureWidgetVisible(workspace.detail.dispatch_edit);app.processEvents()
        check(workspace.detail.horizontalScrollBar().maximum()==0,'narrow detail has no horizontal clipping')
        window.grab().save(str(root/'daily-640x480.png'))
        backup=window.store.backup(root/'complete.sqlite3')
        window.store.save_dispatch_plan(record.id,day,'11:00',revision=final.revision,shipment_version=changed.version)
        window.store.restore(backup)
        check(window.store.dispatch_plan(record.id)==final and len(window.store.dispatch_history(record.id))==4,'normal backup restore includes dispatch time and history')
        check(window.store.request_evidence(record.id)==archive and window.store.dictionary_entries()==dictionary,
              'dispatch changes and restore preserve original request OCR and dictionary snapshots')
        check(asdict(window.store.get(old.id))==old_before,'existing manual shipment checklist and memo remain unchanged')
        viewer=ArchiveViewer(window.store.request_evidence(record.id),window)
        try:
            viewer.show();app.processEvents();viewer.evidence.view.select([1]);viewer.evidence.copy_selection()
            wait(app,lambda:app.clipboard().text()=='가상A(주)')
            check(True,'archived OCR still copies original expression after dispatch changes')
        finally:viewer.accept();viewer.deleteLater()
        config={'synthetic_only':True,'record':asdict(changed),'old':old_before,'plan':asdict(final),
            'dictionary':[asdict(e) for e in dictionary],'classification':archive['classification'],
            'source_sha256':archive['packet'].sources[0].sha256,'history':window.store.dispatch_history(record.id)}
        (root/'reopen-config.json').write_text(json.dumps(config,ensure_ascii=False),encoding='utf-8')
        close(app,window);window=None
        command=([sys.executable,'--verify-dispatch-reopen',str(root)] if getattr(sys,'frozen',False) else
                 [sys.executable,str(Path(__file__).with_name('app.py')),'--verify-dispatch-reopen',str(root)])
        child=subprocess.run(command,capture_output=True,timeout=120,creationflags=subprocess.CREATE_NO_WINDOW)
        reopened=json.loads((root/'reopen-result.json').read_text(encoding='utf-8'))
        check(child.returncode==0 and reopened['passed'],'fresh process reopens dispatch time history original OCR and dictionary')
        report['reopen']=reopened;report['screen_ratio']=app.primaryScreen().devicePixelRatio();report['passed']=True
    except Exception as exc:report['error']=type(exc).__name__+': '+str(exc)
    finally:
        if window is not None:close(app,window)
        app.clipboard().clear()
        (root/'dispatch-verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    return 0 if report['passed'] else 1


def reopen(destination):
    root=Path(destination).resolve();config=json.loads((root/'reopen-config.json').read_text(encoding='utf-8'))
    if config.get('synthetic_only') is not True:return 1
    app=QApplication.instance() or QApplication([])
    report={'passed':False,'checks':[]};window=None
    def check(value,label):
        if not value:raise AssertionError(label)
        report['checks'].append(label)
    try:
        window=window_for(root);window.show();app.processEvents()
        record=window.store.get(config['record']['id']);plan=window.store.dispatch_plan(record.id)
        check(asdict(record)==config['record'],'new process preserves shipping status schedule and checklist')
        check(asdict(plan)==config['plan'],'new process preserves manual dispatch plan and loading context')
        check(window.store.dispatch_history(record.id)==config['history'],'new process preserves all dispatch changes')
        check(asdict(window.store.get(config['old']['id']))==config['old'],'new process preserves prior manual record')
        archive=window.store.request_evidence(record.id)
        check(archive['classification']==config['classification'] and archive['packet'].sources[0].sha256==config['source_sha256'],
              'new process preserves archived original OCR and classification')
        check([asdict(e) for e in window.store.dictionary_entries()]==config['dictionary'],'new process preserves approved local dictionary')
        window.workspace.selected_id=record.id;window.workspace.refresh()
        check(plan.day+' '+plan.clock in window.workspace.detail.dispatch_summary.text(),'reopened daily detail displays saved manual time')
        dialog=DispatchEditor(window.store,record,window)
        try:check(dialog.value()==('custom',plan.day,plan.clock),'reopened editor can continue editing saved time')
        finally:dialog.accept();dialog.deleteLater()
        check(window.worker.ocr is None,'dispatch and archive viewing do not rerun OCR')
        report['passed']=True
    except Exception as exc:report['error']=type(exc).__name__+': '+str(exc)
    finally:
        if window is not None:close(app,window)
        (root/'reopen-result.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    return 0 if report['passed'] else 1
