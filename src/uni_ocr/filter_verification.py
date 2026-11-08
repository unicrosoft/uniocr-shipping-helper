"""Opt-in daily preparation-only filter GUI/restart QA using synthetic records only."""
from qa_company import synthetic_company
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from PySide6.QtCore import QDate,QTime,Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from shipping_store import Shipment,ShippingError
from menu_verification import choose_action,click_dispatch
from request_classification import classify
from request_storage import RegistrationEvidence
from request_review import ArchiveViewer
from request_verification import window_for,wait,close
from dictionary_verification import fixture,drive


def run(destination):
    root=Path(destination).resolve();root.mkdir(parents=True,exist_ok=False)
    app=QApplication.instance() or QApplication([]);report={'passed':False,'synthetic_only':True,'checks':[]};window=None
    def check(value,label):
        if not value:raise AssertionError(label)
        report['checks'].append(label)
    try:
        window=window_for(root);window.show();app.processEvents();w=window.workspace
        area=window.screen().availableGeometry();window.resize(min(1120,area.width()-24),min(820,area.height()-48))
        today=QDate.currentDate();day=today.toString('yyyy-MM-dd')
        ordinary=window.store.save(synthetic_company(Shipment(customer='기존 요청일 합성 출고',request_date=day,memo='보존할 기존 메모')))
        ordinary_before=asdict(ordinary)
        window.store.approve_dictionary('label','고객사','customer');window.store.approve_dictionary('customer','가상A(주)','주식회사 가상A')
        rules=window.store.dictionary_entries();packet=fixture();draft=classify(packet,rules)
        draft.record.loading_date=today.addDays(1).toString('yyyy-MM-dd');draft.record.loading_time='09:00'
        auto=window.store.register_request(synthetic_company(draft.record),RegistrationEvidence(packet,draft.evidence()))
        archive=window.store.request_evidence(auto.id);auto_before=asdict(auto)
        overlap=window.store.save(synthetic_company(Shipment(customer='네 날짜 겹침 합성',request_date=day,loading_date=day,loading_time='09:00',
            unloading_date=day,arrival_request='오전 중',urgent=True)))
        overlap_plan=window.store.save_dispatch_plan(overlap.id,day,'14:00',shipment_version=overlap.version)
        elsewhere=window.store.save(synthetic_company(Shipment(customer='다른 날 직접 지정 합성',request_date=day,
            loading_date=today.addDays(1).toString('yyyy-MM-dd'),loading_time='09:00')))
        window.store.save_dispatch_plan(elsewhere.id,today.addDays(3).toString('yyyy-MM-dd'),'15:00',shipment_version=elsewhere.version)
        w.selected_id=auto.id;w.refresh();app.processEvents()
        def shown():return {row['id'] for row in w.rows}
        check(not w.preparation_only.isChecked() and len(w.rows)==4,'launch defaults to original unfiltered daily view')
        original_hash=hashlib.sha256(window.store.path.read_bytes()).hexdigest()
        choose_action(app,w.filter_button,w.preparation_only)
        check(w.preparation_only.isChecked() and shown()=={auto.id,overlap.id},'native checkbox keeps only effective preparation dates')
        check(w.total_card.value.text()=='2' and w.active_card.value.text()=='2' and w.pending_card.value.text()=='1',
              'visible summary counts filtered shipments once including four-date overlap')
        check(elsewhere.id not in shown(),'different explicit day suppresses recommendation even when request date matches')
        check(w.current.id==auto.id,'filter preserves a still-visible selected case')
        wait(app,lambda:w.detail.task_page.isVisible() and w.detail.task_page.width()>0)
        w.detail.show_section('dispatch');w.detail.ensureWidgetVisible(w.detail.dispatch_edit);app.processEvents()
        check(w.detail.record.id==auto.id and w.detail.dispatch_edit.isVisible(),'selected detail renders after filter layout settles')
        check(hashlib.sha256(window.store.path.read_bytes()).hexdigest()==original_hash,'toggling filter never writes database or automatic recommendations')
        window.grab().save(str(root/'filtered.png'))
        window.search_button.click();check(len(w.rows)==4 and not w.filter_button.isVisible(),'global search is independent from daily filter')
        w.scope.setCurrentIndex(w.scope.findData('day'));check(len(w.rows)==4,'selected-day search retains its complete result')
        window.shipping_button.click();check(w.preparation_only.isChecked() and shown()=={auto.id,overlap.id},'returning to daily restores filter and result')
        w.day.setDate(today.addDays(1));app.processEvents()
        check(w.preparation_only.isChecked() and not w.rows and w.total_card.value.text()=='0','date navigation retains filter and handles zero matching preparations')
        check('배차 준비할 출고가 없습니다' in w.empty_hint.text() and not w.edit_button.isEnabled(),'empty filter explains how to return and clears stale detail actions')
        window.grab().save(str(root/'empty.png'))
        w.preparation_only.trigger();check(shown()=={auto.id,elsewhere.id},'turning filter off reveals ordinary loading-date cases')
        w.preparation_only.trigger();w.day.setDate(today);w.selected_id=auto.id;w.refresh()
        future=today.addDays(2).toString('yyyy-MM-dd')
        def move(dialog):
            dialog.mode.setCurrentIndex(dialog.mode.findData('custom'));dialog.schedule.known.setChecked(True)
            dialog.schedule.day.setDate(QDate.fromString(future,'yyyy-MM-dd'));dialog.schedule.time_known.setChecked(True)
            dialog.schedule.time.setTime(QTime(15,20));dialog.save_button.click();check(dialog.saved,'explicit preparation edit saves')
        drive(app,lambda:click_dispatch(app,w),lambda:w.dispatch_editor,move)
        check(shown()=={overlap.id} and '필터' in w.notice.text(),'moved preparation leaves filtered list with clear notice')
        w.day.setDate(today.addDays(2));check(shown()=={auto.id} and w.preparation_only.isChecked(),'same filter finds manually moved case on new date')
        def reset(dialog):
            dialog.mode.setCurrentIndex(dialog.mode.findData('suggested'));dialog.save_button.click();check(dialog.saved,'manual override reset saves')
        drive(app,lambda:click_dispatch(app,w),lambda:w.dispatch_editor,reset)
        check(not w.rows,'reset removes manual-only preparation day')
        w.day.setDate(today);check(shown()=={auto.id,overlap.id},'reset restores recommended preparation in filtered view')
        overlap.status='completed';closed=window.store.save(synthetic_company(overlap));w.refresh()
        check(shown()=={auto.id} and window.store.dispatch_plan(overlap.id)==overlap_plan,'explicit completion removes preparation without deleting plan history')
        check(all(t.state=='pending' for t in closed.tasks),'filter and preparation do not automatically complete checklist')
        closed.status='active';window.store.save(synthetic_company(closed));w.refresh()
        w.preparation_only.trigger();previous_rows=shown();original_list=window.store.list
        try:
            def unavailable(**kwargs):raise ShippingError('합성 조회 실패')
            window.store.list=unavailable;w.preparation_only.trigger()
            check(not w.preparation_only.isChecked() and shown()==previous_rows and '합성 조회 실패' in w.notice.text(),
                  'failed filter query reverts checkbox and preserves previous display')
        finally:window.store.list=original_list
        w.preparation_only.trigger();check(shown()=={auto.id,overlap.id} and '합성 조회 실패' not in w.notice.text(),'filter can retry successfully after read failure')
        window.resize(640,480);app.processEvents()
        check(window.width()==640 and window.height()==480,'narrow window retains requested logical size')
        check(w.filter_button.isVisible() and w.filter_button.geometry().right()<=w.filter_button.parentWidget().width(),
              'filter checkbox remains reachable at narrow size')
        check(w.daily_list.horizontalScrollBar().maximum()==0 and w.detail.horizontalScrollBar().maximum()==0,'narrow daily panels have no horizontal clipping')
        window.grab().save(str(root/'narrow.png'))
        backup=window.store.backup(root/'complete.sqlite3')
        edited=window.store.get(ordinary.id);edited.memo='백업 이후 합성 변경';window.store.save(synthetic_company(edited))
        window.store.restore(backup);w.refresh()
        check(w.preparation_only.isChecked() and shown()=={auto.id,overlap.id},'backup restore preserves session filter and restores result')
        check(asdict(window.store.get(ordinary.id))==ordinary_before and asdict(window.store.get(auto.id))==auto_before,
              'filter views and preparation edits preserve existing shipping records and memo')
        check(window.store.request_evidence(auto.id)==archive and window.store.dictionary_entries()==rules,
              'filter preserves original request OCR review and approved dictionary')
        viewer=ArchiveViewer(archive,window)
        try:
            viewer.show();app.processEvents();viewer.evidence.view.select([1]);viewer.evidence.copy_selection()
            wait(app,lambda:app.clipboard().text()=='가상A(주)');check(True,'original OCR copy remains raw while daily filter is active')
        finally:viewer.accept();viewer.deleteLater()
        config={'synthetic_only':True,'day':day,'filtered_ids':sorted(shown()),
            'records':{row['id']:asdict(window.store.get(row['id'])) for row in window.store.list()},
            'archive_id':auto.id,'classification':archive['classification'],'source_sha256':archive['packet'].sources[0].sha256,
            'dictionary':[asdict(e) for e in rules]}
        (root/'reopen-config.json').write_text(json.dumps(config,ensure_ascii=False),encoding='utf-8')
        close(app,window);window=None
        command=([sys.executable,'--verify-filter-reopen',str(root)] if getattr(sys,'frozen',False) else
                 [sys.executable,str(Path(__file__).with_name('app.py')),'--verify-filter-reopen',str(root)])
        child=subprocess.run(command,capture_output=True,timeout=120,creationflags=subprocess.CREATE_NO_WINDOW)
        reopened=json.loads((root/'reopen-result.json').read_text(encoding='utf-8'))
        check(child.returncode==0 and reopened['passed'],'fresh process starts unfiltered and can recover same preparation-only result')
        report['reopen']=reopened;report['screen_ratio']=app.primaryScreen().devicePixelRatio();report['passed']=True
    except Exception as exc:report['error']=type(exc).__name__+': '+str(exc)
    finally:
        if window is not None:close(app,window)
        app.clipboard().clear();(root/'filter-verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    return 0 if report['passed'] else 1


def reopen(destination):
    root=Path(destination).resolve();config=json.loads((root/'reopen-config.json').read_text(encoding='utf-8'))
    if config.get('synthetic_only') is not True:return 1
    app=QApplication.instance() or QApplication([]);report={'passed':False,'checks':[]};window=None
    def check(value,label):
        if not value:raise AssertionError(label)
        report['checks'].append(label)
    try:
        window=window_for(root);window.show();window.workspace.day.setDate(QDate.fromString(config['day'],'yyyy-MM-dd'));app.processEvents();w=window.workspace
        check(not w.preparation_only.isChecked() and len(w.rows)==4,'new process starts with all daily cases')
        check({r['id']:asdict(window.store.get(r['id'])) for r in window.store.list()}==config['records'],'new process preserves all record data statuses and checklists')
        w.preparation_only.trigger();check(sorted(row['id'] for row in w.rows)==config['filtered_ids'],'new process can recover same deduplicated preparation result')
        check(w.total_card.value.text()=='2','new process counts filtered cases once')
        archive=window.store.request_evidence(config['archive_id'])
        check(archive['classification']==config['classification'] and archive['packet'].sources[0].sha256==config['source_sha256'],'new process preserves archived originals and OCR review')
        check([asdict(e) for e in window.store.dictionary_entries()]==config['dictionary'],'new process preserves approved local dictionary')
        check(window.worker.ocr is None,'filter reopening does not rerun OCR')
        report['passed']=True
    except Exception as exc:report['error']=type(exc).__name__+': '+str(exc)
    finally:
        if window is not None:close(app,window)
        (root/'reopen-result.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    return 0 if report['passed'] else 1
