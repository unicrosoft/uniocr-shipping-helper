"""Opt-in native local dispatch UI QA, synthetic records and preferences only."""
from qa_company import synthetic_company
from dataclasses import asdict,replace
from datetime import datetime
from pathlib import Path
import json,subprocess,sys
from PySide6.QtCore import QDate,QTime,Qt,QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication,QMessageBox
from request_verification import window_for,close
from editor_verification import settle
from shipping_store import Shipment,Item,ShippingError
from dispatch_rules import defaults
from dispatch_rule_settings import RuleSettings
from dispatch_request import request_text
from menu_verification import drive_editor

D='2026-11-10'


def run(destination):
    root=Path(destination).resolve();root.mkdir(parents=True,exist_ok=False)
    app=QApplication.instance() or QApplication([]);window=None
    report={'passed':False,'synthetic_only':True,'production_db_opened':False,'checks':[]}
    def check(value,label):
        if not value:raise AssertionError(label)
        report['checks'].append(label)
    try:
        window=window_for(root);window.show();w=window.workspace
        now=[datetime(2026,11,10,8,30)];w.clock=lambda:now[0]
        def add(**v):
            values=dict(customer='합성 출고',loading_place=defaults().daeso,unloading_place='경기도 수원시 합성로 1')
            values.update(v);return window.store.save(synthetic_company(Shipment(**values)))
        r=add(loading_date=D,loading_time='16:00',items=[Item('상조용품','2','박스')],special='수작업 하차\n원문 그대로')
        visit=add(customer='합성 방문',shipment_type='visit',visit_date=D,visit_start='10:00')
        arrival=add(customer='합성 도착',unloading_date=D,arrival_request='11:00')
        missing=add(customer='합성 미선택',request_date=D,loading_place='',items=[Item('상조용품','1','박스')])
        w.day.setDate(QDate.fromString(D,'yyyy-MM-dd'));w.refresh();settle(app)
        check([row['id'] for row in w.rows[:3]]==[visit.id,r.id,arrival.id],'date-group visit precedes loading-time order and unknown loading dates follow confirmed dates')
        def select(identifier):w.daily_list.setCurrentRow(next(i for i,row in enumerate(w.rows) if row['id']==identifier));settle(app)
        select(r.id)
        before='\n'.join(window.store.connection.iterdump())
        check('11:00' in w.detail.dispatch_summary.text(),'16:00 loading shows 11:00 advisory in native detail')
        check(any('배차 판단 근거'==label.text() for label in w.detail.card.findChildren(type(w.weekday)) ) or '안전 권장 규칙' in w.detail.dispatch_summary.toolTip(),'full calculation basis is available in detail')
        for width,height in ((1120,800),(760,560),(640,480)):
            window.resize(width,height);settle(app)
            check(window.shipping_settings_button.isVisible() and window.shipping_settings_button.geometry().right()<window.centralWidget().width(),'native settings stays accessible at width '+str(width))
        window.resize(1100,800);settle(app)
        window.shipping_settings_button.click();settle(app)
        pending=window.shortcut_editor;pending.setKeySequence('Ctrl+Alt+F9')
        dialog=window.settings_dialog;errors=[]
        def edit_rules():
            editor=w.rules_editor
            if editor is None:return
            timer.stop()
            try:
                editor.lead.setValue(90);editor.safety_request.setTime(QTime(10,30))
                check(editor.save_button.isVisible() and editor.save_button.geometry().bottom()<editor.height(),'rule save button remains in dialog at native scale')
                editor.tabs.setCurrentIndex(1);settle(app)
                check(editor.routes.rowCount()==18,'all province rules can be edited in native settings')
                editor.grab().save(str(root/'rules.png'))
                editor.save()
            except Exception as exc:errors.append(exc);editor.done(0)
        timer=QTimer(window);timer.setInterval(20);timer.timeout.connect(edit_rules);timer.start()
        dialog.dispatch_rules_button.click();timer.stop();timer.deleteLater()
        if errors:raise errors[0]
        check(window.settings_dialog is dialog and window.shortcut_editor is pending and pending.keySequence().toString()=='Ctrl+Alt+F9','editing business rules preserves pending hotkey input and same settings dialog')
        check(window.settings_store.load()==('Ctrl+Alt+Shift+F10',''),'rule save does not save unsaved capture shortcut')
        dialog.reject();settle(app);select(r.id)
        check('10:30' in w.detail.dispatch_summary.text(),'saved regional preferences immediately recalculate displayed recommendation')
        check('\n'.join(window.store.connection.iterdump())==before,'rule saves and native sorting never rewrite shipment database')
        now[0]=datetime(2026,11,10,10,31);w.refresh_dispatch_clock();settle(app)
        check('경과' in next(row for row in w.rows if row['id']==r.id)['priority_label'],'passing a recommendation updates advisory without auto completion')
        check(window.store.get(r.id)==r,'clock transition preserves tasks and schedule exactly')
        select(missing.id)
        try:request_text(window.store.get(missing.id));raise AssertionError('copy unexpectedly allowed')
        except ShippingError:check(True,'missing selected loading address blocks request text creation')
        window.copy_text('합성 이전 클립보드');settle(app)
        guard=QTimer(window);guard.setInterval(20)
        def dismiss_missing():
            message=QApplication.activeModalWidget()
            if isinstance(message,QMessageBox):message.accept()
        guard.timeout.connect(dismiss_missing);guard.start()
        def choose_origin(editor):
            check(not editor.inputs['loading_place'].text() and '신내로 추천' in editor.editor_layout.origin_hint.text(),'funeral supplies show suggestion without filling missing loading address')
            menu=editor.editor_layout.origin_button.menu()
            menu.actions()[1].trigger()
            check(editor.inputs['loading_place'].text()==defaults().sinnaero,'explicit native selection supplies exact Sinnaero address')
        try:
            drive_editor(app,w,lambda:w.copy_dispatch_request(missing.id),choose_origin)
        finally:guard.stop();guard.deleteLater()
        check(QApplication.clipboard().text()=='합성 이전 클립보드','blocked native copy preserves previous clipboard and opens address selection')
        settle(app)
        w.copy_dispatch_request(missing.id);settle(app)
        check('상차지: '+defaults().sinnaero in QApplication.clipboard().text(),'request copy uses selected exact address instead of province label')
        check(QApplication.clipboard().mimeData().hasFormat('application/x-qt-windows-mime;value="CanUploadToCloudClipboard"'),'request copy preserves existing Windows cloud clipboard opt-out')
        select(r.id);w.detail.show_section('dispatch');settle(app)
        w.detail.dispatch_copy.click();settle(app)
        check(r.special in QApplication.clipboard().text() and defaults().daeso in QApplication.clipboard().text(),'copied request retains raw special instructions and Daeso address')
        task=next(t for t in w.current.tasks if t.title=='배차 접수')
        w.detail.ensureWidgetVisible(w.detail.task_toggles[task.id]);settle(app)
        QTest.mouseClick(w.detail.task_toggles[task.id],Qt.MouseButton.LeftButton);settle(app)
        check(next(t for t in window.store.get(r.id).tasks if t.id==task.id).state=='done','native dispatch checkbox saves existing task state')
        check(next(row for row in w.rows if row['id']==r.id)['regional_result']['status']=='received','dispatch completion removes new request recommendation')
        report['screen_ratio']=window.devicePixelRatioF()
        window.grab().save(str(root/'daily.png'))
        saved={row['id']:asdict(window.store.get(row['id'])) for row in window.store.list()}
        (root/'reopen-config.json').write_text(json.dumps({'records':saved,'synthetic_only':True}),encoding='utf-8')
        close(app,window);window=None
        command=[sys.executable]+([] if getattr(sys,'frozen',False) else [str(Path(__file__).with_name('app.py'))])+['--verify-regional-reopen',str(root)]
        child=subprocess.run(command,capture_output=True,timeout=90,creationflags=subprocess.CREATE_NO_WINDOW)
        report['reopen']=json.loads((root/'reopen-result.json').read_text(encoding='utf-8'))
        check(child.returncode==0 and report['reopen']['passed'],'new process restores rules and exact saved shipment values')
        report['passed']=True
    except Exception as exc:report['error']=type(exc).__name__+': '+str(exc)
    finally:
        if window is not None:close(app,window)
        (root/'regional-verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    return 0 if report['passed'] else 1


def reopen(destination):
    root=Path(destination);report={'passed':False,'checks':[]};window=None
    try:
        config=json.loads((root/'reopen-config.json').read_text(encoding='utf-8'))
        assert config['synthetic_only']
        app=QApplication.instance() or QApplication([]);window=window_for(root);window.show();settle(app)
        assert window.workspace.rules.lead==90 and window.workspace.rules.safety_request==630
        report['checks'].append('saved lead and safety values restored')
        assert {r['id']:asdict(window.store.get(r['id'])) for r in window.store.list()}==config['records']
        report['checks'].append('all synthetic schedules addresses tasks and histories restored')
        assert window.settings_store.load()==('Ctrl+Alt+Shift+F10','')
        report['checks'].append('unsaved hotkey input did not replace saved shortcut')
        report['passed']=True
    except Exception as exc:report['error']=type(exc).__name__+': '+str(exc)
    finally:
        if window is not None:close(app,window)
        (root/'reopen-result.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    return 0 if report['passed'] else 1
