"""Opt-in preparation-day calendar QA with synthetic records and fresh-process restart."""
from qa_company import synthetic_company
from dataclasses import asdict,replace
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from uuid import uuid4
from PySide6.QtCore import QDate,QTime,Qt
from PySide6.QtWidgets import QApplication
from shipping_store import Shipment,Item
from request_classification import classify
from request_storage import RegistrationEvidence
from request_review import ArchiveViewer
from request_document import RequestPacket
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
        window=window_for(root);window.show();app.processEvents();workspace=window.workspace
        area=window.screen().availableGeometry();window.resize(min(1120,area.width()-24),min(820,area.height()-48))
        today=QDate.currentDate();day=today.toString('yyyy-MM-dd')
        old=window.store.save(synthetic_company(Shipment(customer='기존 수동 합성',request_date=today.addDays(-10).toString('yyyy-MM-dd'),memo='보존할 메모')))
        old_before=asdict(old)
        window.store.approve_dictionary('label','고객사','customer');window.store.approve_dictionary('customer','가상A(주)','주식회사 가상A')
        rules=window.store.dictionary_entries()
        first=fixture().sources[0]
        packet=RequestPacket((first,replace(first,id=uuid4().hex,name='합성 추가 요청서.png')),{'engine':'synthetic known-word fixture','offline':True})
        draft=classify(packet,rules);draft.record.loading_date=today.addDays(1).toString('yyyy-MM-dd');draft.record.loading_time='09:00'
        draft.record.items=[Item('합성A','2','개'),Item('합성B','3','상자')]
        auto=window.store.register_request(synthetic_company(draft.record),RegistrationEvidence(packet,draft.evidence()))
        archive=window.store.request_evidence(auto.id);auto_before=asdict(auto)
        overlap=window.store.save(synthetic_company(Shipment(customer='네 날짜 겹침 합성',request_date=day,loading_date=day,loading_time='09:00',
            unloading_date=day,arrival_request='오전 중',items=[Item('합성C','4','개'),Item('합성D','5','개')],urgent=True)))
        window.store.save_dispatch_plan(overlap.id,day,'14:00',shipment_version=overlap.version)
        original_hash=hashlib.sha256(window.store.path.read_bytes()).hexdigest()
        workspace.selected_id=auto.id;workspace.refresh();app.processEvents()
        def shown():return [row['id'] for row in workspace.rows]
        check(set(shown())=={auto.id,overlap.id} and len(shown())==2,'today includes recommended-only and manual preparation cases once each')
        check(workspace.total_card.value.text()=='2' and workspace.active_card.value.text()=='2','summary counts shipments not items pages or date matches')
        row=next(r for r in workspace.rows if r['id']==auto.id)
        check(row['date_reasons']==('dispatch',) and row['dispatch_origin']=='recommended','future loading can appear today solely for recommended preparation')
        row=next(r for r in workspace.rows if r['id']==overlap.id)
        check(row['date_reasons']==('request','loading','unloading','dispatch'),'all four date reasons remain one calendar row')
        item=next(workspace.daily_list.item(i) for i in range(workspace.daily_list.count()) if workspace.daily_list.item(i).data(Qt.ItemDataRole.UserRole)==auto.id)
        check('배차 준비 · 권장 16:00경' in item.text() and '이 날짜에 표시된 이유: 배차 준비' in item.toolTip(),'card explains preparation reason and recommendation source')
        check(window.store.dispatch_plan(auto.id) is None and hashlib.sha256(window.store.path.read_bytes()).hexdigest()==original_hash,
              'calendar viewing neither persists automatic recommendations nor changes database')
        workspace.detail.ensureWidgetVisible(workspace.detail.dispatch_edit);app.processEvents();window.grab().save(str(root/'daily.png'))
        past=today.addDays(-2).toString('yyyy-MM-dd')
        def manual(dialog,target_day,clock='15:10'):
            dialog.mode.setCurrentIndex(dialog.mode.findData('custom'));dialog.schedule.known.setChecked(True)
            dialog.schedule.day.setDate(QDate.fromString(target_day,'yyyy-MM-dd'));dialog.schedule.time_known.setChecked(bool(clock))
            if clock:dialog.schedule.time.setTime(QTime.fromString(clock,'HH:mm'))
            dialog.save_button.click();check(dialog.saved,'explicit preparation edit saves')
        drive(app,workspace.detail.dispatch_edit.click,lambda:workspace.dispatch_editor,lambda d:manual(d,past))
        check(shown()==[overlap.id] and workspace.total_card.value.text()=='1','manual day replaces recommendation day rather than adding a second preparation date')
        check('밖으로 이동' in workspace.notice.text() and day in workspace.notice.text(),'moving a preparation-only case explains saved editing date')
        workspace.day.setDate(QDate.fromString(past,'yyyy-MM-dd'));app.processEvents()
        check(shown()==[auto.id] and workspace.rows[0]['dispatch_origin']=='manual','manual preparation day retrieves moved case')
        check(asdict(window.store.get(auto.id))==auto_before,'past manual day does not complete work or modify original shipping record')
        def reset(dialog):
            dialog.mode.setCurrentIndex(dialog.mode.findData('suggested'));dialog.save_button.click();check(dialog.saved,'manual override can reset to recommendation')
        drive(app,workspace.detail.dispatch_edit.click,lambda:workspace.dispatch_editor,reset)
        check(not workspace.rows,'reset removes case from previous manual-only day')
        workspace.day.setDate(today);workspace.selected_id=auto.id;workspace.refresh();app.processEvents()
        check(set(shown())=={auto.id,overlap.id} and workspace.rows[0]['id']==overlap.id,'reset restores recommendation day and keeps existing urgent ordering')
        window.search_button.click();workspace.scope.setCurrentIndex(workspace.scope.findData('day'));workspace.refresh()
        check(set(shown())=={auto.id,overlap.id} and len(shown())==2,'selected-day search shares deduplicated preparation membership')
        workspace.scope.setCurrentIndex(workspace.scope.findData('all'));workspace.refresh()
        check(len(shown())==3,'global all-period search remains one row per stored shipment')
        window.shipping_button.click();workspace.selected_id=auto.id;workspace.refresh()
        def change_loading(dialog):
            dialog.loading.day.setDate(today.addDays(3));dialog.save_button.click();check(dialog.saved is not None,'loading schedule edit saves normally')
        drive(app,workspace.edit_button.click,lambda:workspace.editor,change_loading)
        check(shown()==[overlap.id],'loading change moves automatic preparation off previous day')
        next_recommended=today.addDays(2).toString('yyyy-MM-dd');workspace.day.setDate(today.addDays(2));app.processEvents()
        check(shown()==[auto.id] and workspace.rows[0]['dispatch_origin']=='recommended','changed loading schedule appears on new recommended preparation day')
        final_day=today.addDays(4).toString('yyyy-MM-dd')
        drive(app,workspace.detail.dispatch_edit.click,lambda:workspace.dispatch_editor,lambda d:manual(d,final_day,''))
        check(not shown(),'new manual date suppresses changed recommendation day')
        workspace.day.setDate(today.addDays(4));app.processEvents()
        check(shown()==[auto.id] and '시간 미정' in workspace.daily_list.item(0).text(),'date-only manual preparation is visible without invented clock')
        window.resize(640,480);app.processEvents()
        check(workspace.daily_list.visualItemRect(workspace.daily_list.item(0)).height()>=155,'preparation line has its own card height')
        check(workspace.daily_list.horizontalScrollBar().maximum()==0 and workspace.detail.horizontalScrollBar().maximum()==0,
              'narrow calendar and detail have no horizontal clipping')
        workspace.daily_list.verticalScrollBar().setValue(workspace.daily_list.verticalScrollBar().maximum());app.processEvents()
        check(workspace.daily_list.visualItemRect(workspace.daily_list.item(0)).bottom()<=workspace.daily_list.viewport().height(),
              'narrow card can scroll to its preparation line')
        window.grab().save(str(root/'daily-640x480.png'))
        backup=window.store.backup(root/'complete.sqlite3');plan=window.store.dispatch_plan(auto.id)
        changed=window.store.get(auto.id)
        window.store.save_dispatch_plan(auto.id,'','',revision=plan.revision,shipment_version=changed.version)
        check(not window.store.list(on_date=final_day),'clearing override changes date query immediately')
        window.store.restore(backup);workspace.refresh()
        check(shown()==[auto.id] and window.store.dispatch_plan(auto.id)==plan,'backup restore recovers manual calendar placement')
        check(window.store.request_evidence(auto.id)==archive and window.store.dictionary_entries()==rules,'date queries and edits preserve source files OCR review and dictionary snapshots')
        check(asdict(window.store.get(old.id))==old_before,'previous manual record memo and checklist remain unchanged')
        viewer=ArchiveViewer(archive,window)
        try:
            viewer.show();app.processEvents();viewer.evidence.view.select([1]);viewer.evidence.copy_selection()
            wait(app,lambda:app.clipboard().text()=='가상A(주)');check(True,'original OCR copy still uses raw expression after calendar moves')
        finally:viewer.accept();viewer.deleteLater()
        days=(day,past,next_recommended,final_day,today.addDays(3).toString('yyyy-MM-dd'))
        config={'synthetic_only':True,'calendar':{d:[r['id'] for r in window.store.list(on_date=d)] for d in days},
            'records':{r['id']:asdict(window.store.get(r['id'])) for r in window.store.list()},'selected_day':final_day,
            'dictionary':[asdict(e) for e in rules],'archive_id':auto.id,'classification':archive['classification'],
            'source_sha256':[s.sha256 for s in archive['packet'].sources]}
        (root/'reopen-config.json').write_text(json.dumps(config,ensure_ascii=False),encoding='utf-8')
        close(app,window);window=None
        command=([sys.executable,'--verify-calendar-reopen',str(root)] if getattr(sys,'frozen',False) else
                 [sys.executable,str(Path(__file__).with_name('app.py')),'--verify-calendar-reopen',str(root)])
        child=subprocess.run(command,capture_output=True,timeout=120,creationflags=subprocess.CREATE_NO_WINDOW)
        reopened=json.loads((root/'reopen-result.json').read_text(encoding='utf-8'))
        check(child.returncode==0 and reopened['passed'],'fresh process restores calendar placement original records OCR and dictionary')
        report['reopen']=reopened;report['screen_ratio']=app.primaryScreen().devicePixelRatio();report['passed']=True
    except Exception as exc:report['error']=type(exc).__name__+': '+str(exc)
    finally:
        if window is not None:close(app,window)
        app.clipboard().clear();(root/'calendar-verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    return 0 if report['passed'] else 1


def reopen(destination):
    root=Path(destination).resolve();config=json.loads((root/'reopen-config.json').read_text(encoding='utf-8'))
    if config.get('synthetic_only') is not True:return 1
    app=QApplication.instance() or QApplication([]);report={'passed':False,'checks':[]};window=None
    def check(value,label):
        if not value:raise AssertionError(label)
        report['checks'].append(label)
    try:
        window=window_for(root);window.show();app.processEvents()
        check({r['id']:asdict(window.store.get(r['id'])) for r in window.store.list()}==config['records'],'new process preserves all shipping records statuses and checklists')
        for day,expected in config['calendar'].items():check([r['id'] for r in window.store.list(on_date=day)]==expected,'new process restores date membership for '+day)
        window.workspace.day.setDate(QDate.fromString(config['selected_day'],'yyyy-MM-dd'))
        check(window.workspace.current.id==config['archive_id'] and window.workspace.total_card.value.text()=='1','reopened daily UI shows manual preparation case once')
        archive=window.store.request_evidence(config['archive_id'])
        check(archive['classification']==config['classification'] and [s.sha256 for s in archive['packet'].sources]==config['source_sha256'],
              'new process preserves original request files OCR and review evidence')
        check([asdict(e) for e in window.store.dictionary_entries()]==config['dictionary'],'new process preserves approved dictionary')
        check(window.worker.ocr is None,'calendar reopen does not rerun OCR')
        report['passed']=True
    except Exception as exc:report['error']=type(exc).__name__+': '+str(exc)
    finally:
        if window is not None:close(app,window)
        (root/'reopen-result.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    return 0 if report['passed'] else 1
