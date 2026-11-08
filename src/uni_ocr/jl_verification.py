"""Opt-in native dispatch workflow. Synthetic data, isolated preferences, fresh-process reopen."""
from pathlib import Path
import json,subprocess,sys
from PySide6.QtCore import Qt,QTimer,QDate
from PySide6.QtWidgets import QApplication,QAbstractButton
from PySide6.QtTest import QTest
from request_verification import window_for,wait,close
from editor_verification import settle
from shipping_store import Shipment,Item
from jl_ui import CompanySelection
from dispatch_rules import defaults
from dispatch_request import recommended_origin
import jl_storage as storage


def run(destination):
    root=Path(destination).resolve();root.mkdir(parents=True,exist_ok=False)
    app=QApplication.instance() or QApplication([]);window=None
    report={'passed':False,'synthetic_only':True,'production_db_opened':False,'checks':[],
        'clipboard_failure_injected':True,'physical_mixed_dpi_tested':False}
    def check(value,label):
        if not value:raise AssertionError(label)
        report['checks'].append(label)
    def drive(action,fill):
        errors=[];handled=[];timer=QTimer();timer.setInterval(15);watchdog=QTimer();watchdog.setSingleShot(True)
        def tick():
            dialog=window.workspace.jl_dialog
            if dialog is None or not dialog.isVisible():return
            timer.stop();handled.append(True)
            try:fill(dialog)
            except Exception as exc:errors.append(exc)
            finally:dialog.done(0)
        def expired():
            errors.append(AssertionError('dispatch dialog timed out'))
            if window.workspace.jl_dialog is not None:window.workspace.jl_dialog.done(0)
        timer.timeout.connect(tick);watchdog.timeout.connect(expired);timer.start();watchdog.start(15000)
        try:
            control=getattr(action,'__self__',None)
            if isinstance(control,QAbstractButton):
                window.workspace.detail.ensureWidgetVisible(control);settle(app);QTest.mouseClick(control,Qt.MouseButton.LeftButton)
            else:action()
        finally:timer.stop();watchdog.stop()
        if errors:raise errors[0]
        check(bool(handled),'native detail action opens the expected form')
    try:
        window=window_for(root);window.show();settle(app);store=window.store;w=window.workspace
        rules=defaults();day=QDate.currentDate().toString('yyyy-MM-dd')
        rows=[Shipment(customer='합성 지우 출고',loading_date=day,loading_time='11:00',loading_place=rules.daeso,
            unloading_place='경기 가상시 합성로 2',vehicle='5톤 윙',items=[Item('종이컵','40','박스')],special='수작업\n파레트 원문'),
            Shipment(customer='합성 현대 출고',request_date=day,loading_date=day,loading_time='10:00',loading_place=rules.sinnaero,
            unloading_place='경기 가상시 합성로 3',vehicle='1톤',items=[Item('상조용품','2','박스')],special='직접 전달 원문')]
        selection=CompanySelection(rows,window);selection.show();selection.save()
        check(selection.selected is None and all(not c.currentData() for c in selection.choices),'each row starts with no inferred company and missing selections block registration')
        for choice,company in zip(selection.choices,('jiwoo','hyundai')):choice.setCurrentIndex(choice.findData(company))
        selection.save();check(selection.selected==('jiwoo','hyundai'),'different companies can be explicitly chosen for separate rows')
        for r,company in zip(rows,selection.selected):r.shipping_company=company;r.dispatch_method='jl'
        selection.deleteLater();first,second=tuple(store.save(r) for r in rows)
        check(recommended_origin(second.items,rules,rules.daeso)=='','explicit OCR/source loading address always wins over item recommendation')
        check(recommended_origin(second.items,rules,'')==rules.sinnaero,'funeral items recommend Sinnaero only when origin is missing')
        check(not recommended_origin(first.items,rules,''),'ordinary items never auto-select an unknown origin')
        w.day.setDate(QDate.fromString(day,'yyyy-MM-dd'));w.focus_registered(first);settle(app)
        def compose(dialog):
            check(dialog.company.currentData()=='jiwoo' and dialog.inputs['customer'].text()==first.customer,'saved company and OCR-derived fields are reused')
            check(dialog.inputs['loading_place'].text()==rules.daeso and dialog.inputs['boxes'].text()=='40','exact saved address and known box quantity are reused')
            check(not dialog.inputs['reference_fare'].text() and not dialog.inputs['pallet_quantity'].text(),'example fares and pallet quantities are never defaults')
            values={'pallet_kind':'AJ','pallet_specification':'11A','pallet_quantity':'8','destination_phone':'010-1234-5678','reference_fare':'150000','payment':'착불'}
            for key,value in values.items():dialog.inputs[key].setText(value)
            dialog.generate();dialog.body.appendPlainText('합성 전달 문구')
            expected=dialog.body.toPlainText();check('파레트 : AJ 8p 11a' in expected and '박스 수 : 40box' in expected,'pallet and box fields coexist in the editable multiline body')
            check('(주)지우' not in expected,'company is visible in form and omitted from body by default')
            for size in ((1100,740),(760,600),(640,480)):
                available=dialog.screen().availableGeometry();dialog.resize(min(size[0],available.width()-24),min(size[1],available.height()-48));settle(app)
                check(dialog.width()<=available.width() and dialog.height()<=available.height(),'request form fits available screen at '+str(size))
                check(dialog.copy_button.isVisible() and dialog.rect().contains(dialog.copy_button.mapTo(dialog,dialog.copy_button.rect().center())),'copy action remains inside resized dialog')
                check(dialog.input_pane.horizontalScrollBar().maximum()==0,'input pane has no horizontal clipping at '+str(size))
                dialog.grab().save(str(root/f'request-{size[0]}.png'))
                dialog.screen().grabWindow(int(dialog.winId())).save(str(root/f'request-window-{size[0]}.png'))
            QTest.mouseClick(dialog.copy_button,Qt.MouseButton.LeftButton);wait(app,lambda:not dialog.pending)
            check(app.clipboard().text()==expected and '복사되었습니다' in dialog.error.text(),'native protected clipboard writer acknowledges the exact edited body')
            mime=app.clipboard().mimeData()
            check(all(bytes(mime.data(f'application/x-qt-windows-mime;value="{name}"'))==b'\0\0\0\0' for name in ('CanUploadToCloudClipboard','CanIncludeInClipboardHistory')),'existing clipboard cloud/history exclusions remain enabled')
            current=store.get(first.id);task=storage.dispatch_task(current)
            check(task.state=='done' and bool(task.completed_at),'copy receipt completes dispatch acceptance and records completion time')
            history=store.history(first.id);events=storage.history(store,first.id)
            QTest.mouseClick(dialog.copy_button,Qt.MouseButton.LeftButton);wait(app,lambda:not dialog.pending)
            check(store.history(first.id)==history and storage.history(store,first.id)==events,'repeat copy creates no duplicate completion or identical copy history')
            check('배차 접수: 접수 완료' in w.detail.jl_state.text() and '기사 배정: 미확정' in w.detail.jl_state.text(),'acceptance is visibly distinct from driver assignment')
        drive(w.detail.jl_button.click,compose)
        check(store.get(first.id).special==first.special and store.get(first.id).items==first.items,'request draft and copy preserve original shipment notes and items')
        first=store.get(first.id)
        def assign(dialog):
            check(not dialog.inputs['confirmed_fare'].text(),'reference fare is not copied into confirmed fare')
            dialog.save();check(dialog.saved is None and '기사' in dialog.error.text(),'incomplete assignment cannot be marked dispatched')
            for key,value in {'driver':'합성 확정기사','vehicle':'합성 배정차량','phone':'010-2222-3333','confirmed_fare':'170000','note':'가상 기사 메모'}.items():dialog.inputs[key].setText(value)
            dialog.grab().save(str(root/'confirmation.png'));QTest.mouseClick(dialog.save_button,Qt.MouseButton.LeftButton)
            check(dialog.saved is not None,'valid driver vehicle phone and confirmed fare save a dispatch confirmation')
        drive(w.detail.confirmation_button.click,assign)
        assigned,_=storage.read(store,first.id,confirmation=True)
        check(assigned.confirmed_fare=='170000' and storage.read(store,first.id)[0].reference_fare=='150000','confirmed and reference fare are stored separately')
        check(store.get(first.id).status=='active' and store.get(first.id).driver==first.driver,'driver confirmation never closes delivery or overwrites source-designated driver')
        def edit_assignment(dialog):
            dialog.inputs['phone'].setText('010-3333-4444');dialog.inputs['confirmed_fare'].setText('180000');dialog.save()
        drive(w.detail.confirmation_button.click,edit_assignment)
        check(len([e for e in storage.history(store,first.id) if '배차 완료' in e['action']])==2,'assignment edit retains previous phone and fare history')
        check(store.list(query='합성 확정기사')[0]['id']==first.id,'existing integrated search finds newly confirmed driver')
        w.focus_registered(second);settle(app)
        def failure(dialog):
            for key,value in {'destination_phone':'010-1234-5678','reference_fare':'70000','payment':'착불'}.items():dialog.inputs[key].setText(value)
            dialog.generate();saved_writer=window.copy_text
            def failed_writer(body):window.copy_generation+=1;window.copy_status.emit('클립보드 복사에 실패했습니다.')
            window.copy_text=failed_writer
            try:QTest.mouseClick(dialog.copy_button,Qt.MouseButton.LeftButton);wait(app,lambda:not dialog.pending)
            finally:window.copy_text=saved_writer
            check(storage.dispatch_task(store.get(second.id)).state=='pending' and '실패' in dialog.error.text(),'injected clipboard failure cannot complete acceptance')
            dialog.save();check(dialog.saved is not None and storage.dispatch_task(store.get(second.id)).state=='pending','incomplete workflow can retain a draft without marking acceptance done')
        drive(w.detail.jl_button.click,failure)
        gosok=store.save(Shipment(customer='합성 고쏙',shipping_company='hyundai',dispatch_method='gosok',request_date=day))
        w.focus_registered(gosok);check(not w.detail.jl_button.isEnabled(),'Gosok has no JL generation action')
        task=storage.dispatch_task(gosok);w.change_task(task.id,'done');gosok=store.get(gosok.id)
        check(storage.dispatch_task(gosok).state=='done' and storage.read(store,gosok.id)==(None,0),'Gosok acceptance uses the existing manual checklist only')
        visit=store.save(Shipment(customer='합성 방문',shipping_company='jiwoo',shipment_type='visit',visit_date=day))
        w.focus_registered(visit);check(not w.detail.jl_button.isEnabled() and not w.detail.confirmation_button.isEnabled(),'visits remain outside both dispatch actions')
        check(storage.dispatch_task(visit).state=='na','visit dispatch task remains not applicable')
        config={'synthetic_only':True,'first':first.id,'second':second.id,'gosok':gosok.id,'visit':visit.id}
        (root/'jl-reopen-config.json').write_text(json.dumps(config),encoding='utf-8')
        close(app,window);window=None
        command=([sys.executable,'--verify-jl-reopen',str(root)] if getattr(sys,'frozen',False) else [sys.executable,str(Path(__file__).with_name('app.py')),'--verify-jl-reopen',str(root)])
        result=subprocess.run(command,capture_output=True,timeout=90,creationflags=subprocess.CREATE_NO_WINDOW)
        reopened=json.loads((root/'jl-reopen.json').read_text(encoding='utf-8'))
        check(result.returncode==0 and reopened['passed'],'fresh process reopens company method drafts confirmed fare and histories')
        report.update(passed=True,reopen=reopened,screen_ratio=app.primaryScreen().devicePixelRatio())
    except Exception as exc:report['error']=type(exc).__name__+': '+str(exc)
    finally:
        if window is not None:close(app,window)
        app.clipboard().clear();(root/'jl-verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    return 0 if report['passed'] else 1


def reopen(destination):
    root=Path(destination).resolve();config=json.loads((root/'jl-reopen-config.json').read_text(encoding='utf-8'))
    if config.get('synthetic_only') is not True:return 1
    app=QApplication.instance() or QApplication([]);window=None;report={'passed':False,'checks':[]}
    def check(value,label):
        if not value:raise AssertionError(label)
        report['checks'].append(label)
    try:
        window=window_for(root);window.show();store=window.store
        first=store.get(config['first']);second=store.get(config['second'])
        check(first.shipping_company=='jiwoo' and second.shipping_company=='hyundai','separate company selections survive restart')
        check(first.dispatch_method==second.dispatch_method=='jl','dispatch method survives restart independently of company')
        check(storage.dispatch_task(first).state=='done' and storage.dispatch_task(second).state=='pending','copy outcome and draft-only acceptance states survive restart')
        value,_=storage.read(store,first.id,confirmation=True)
        check(value.phone=='010-3333-4444' and value.confirmed_fare=='180000','updated confirmation survives restart')
        check(storage.read(store,first.id)[0].reference_fare=='150000' and storage.read(store,second.id)[0].reference_fare=='70000','reference fares remain independent and persist')
        window.workspace.focus_registered(first)
        check('배차 완료' in window.workspace.detail.jl_state.text(),'detail displays saved assignment after reopen')
        check(store.get(config['gosok']).dispatch_method=='gosok' and storage.dispatch_task(store.get(config['visit'])).state=='na','Gosok and visit modes remain independent')
        check(window.worker.ocr is None,'viewing dispatch data does not initialize OCR or require model downloads')
        report['passed']=True
    except Exception as exc:report['error']=type(exc).__name__+': '+str(exc)
    finally:
        if window is not None:close(app,window)
        (root/'jl-reopen.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    return 0 if report['passed'] else 1
