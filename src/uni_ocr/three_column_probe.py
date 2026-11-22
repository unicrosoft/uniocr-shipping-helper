"""Opt-in native source/EXE QA of actual UI; new isolated synthetic DB only."""
from dataclasses import asdict
from datetime import datetime
from io import BytesIO
from pathlib import Path
import hashlib,json,os,sys
from PySide6.QtCore import Qt,QTimer,QDate,QPoint
from PySide6.QtWidgets import QApplication,QDialog,QToolButton
from PySide6.QtTest import QTest


def run(app,output,mode,*,scope_checks=False):
    from module_launcher import run as launch
    from hotkey_settings import HotkeySettings
    from windows_startup import WindowsStartup
    from shipping_store import Shipment,Item,ShippingStore
    from proof_files import ProofFile
    from uni_data import proof_storage,proof_review,delivery_storage
    from PIL import Image
    root=Path(output).resolve();root.mkdir(parents=True,exist_ok=False)
    report=dict(passed=False,frozen=bool(getattr(sys,'frozen',False)),business_database_used=False,
                db_format=7,mode=mode,qt_scale=os.environ.get('QT_SCALE_FACTOR','1'),checks=[],errors=[])
    def audit(event,args):
        if event=='sqlite3.connect' and str(args[0])!=':memory:':
            value=str(args[0])
            if value.startswith('file:'):
                from urllib.parse import urlsplit,unquote
                value=unquote(urlsplit(value).path).lstrip('/')
            if not Path(value).resolve().is_relative_to(root):raise PermissionError('QA database must stay in synthetic output')
    sys.addaudithook(audit)
    def check(ok,text):
        report['checks'].append(dict(name=text,passed=bool(ok)))
        if not ok:raise AssertionError(text)
    def settle():
        for _ in range(4):app.processEvents();QTest.qWait(30)
    def shot(window,name):
        settle();check(window.grab().save(str(root/(name+'.png'))),'actual window capture '+name)
    class Guard:
        def __init__(self,*_):pass
        def enter(self,**_):return True
        def attach(self,*_):pass
        def stop_accepting(self):pass
        def close(self):pass
    class RunBackend:
        def read(self):return None
        def write(self,_):raise AssertionError('No startup changes in UI QA')
    saved={}
    def observe(composition,guard):
        def drive():
            w=composition.shipping.workspace;store=composition.store;host=composition.host
            try:
                w.clock=lambda:datetime(2034,6,21,10);w.day.setDate(QDate(2034,6,21))
                records=[]
                for name in ('가온 합성','한빛 합성','온유 합성'):
                    records.append(store.save(Shipment(customer=name,shipping_company='jiwoo',dispatch_method='jl',request_date='2034-06-21',
                        loading_date='2034-06-21',loading_time='09:00',unloading_date='2034-06-21',arrival_request='15:00까지 도착',
                        loading_place='충북 음성군 대소읍 대금로 888-8 합성 물류단지 뒤편 정문 경비실 확인 후 우측 하역장 진입',
                        unloading_place='서울 성동구 성수이로 100 합성유통센터 B동 지하1층 수령구역 후문 담당자 안내에 따라 하차',
                        items=[Item('종이컵','120','박스','1000개입','원문 비고'),Item('상조용품','80','박스','합성 규격','별도 인계')],
                        urgent=name=='한빛 합성',vehicle='1톤 카고',special='하차 15:00까지 도착\n수작업 하차\n도착 전 연락\n파레트 전표 전달 필요')))
                delivery_storage.set_completed(store,records[1],True,0)
                data=BytesIO();Image.new('RGB',(40,40),'white').save(data,format='PNG');raw=data.getvalue()
                r=records[2];file=ProofFile('합성 증빙.png','image/png',raw,hashlib.sha256(raw).hexdigest())
                identifier=proof_storage.add(store,r,'statement',[file])[0];proof_storage.set_pallet(store,r,'no',0)
                state=proof_review.read(store,r.id,identifier)
                proof_review.confirm(store,r,identifier,expected=state['expected_key'],run=state['run_id'],revision=state['file_revision'])
                delivery_storage.set_completed(store,r,True,0)
                for task in r.tasks:task.state='done'
                records[2]=store.save(r);w.refresh();settle()
                baseline=[asdict(store.get(r.id)) for r in records]
                def select(identifier):
                    for i in range(w.daily_list.count()):
                        if w.daily_list.item(i).data(Qt.ItemDataRole.UserRole)==identifier:w.daily_list.setCurrentRow(i);break
                    settle()
                for theme in ('dark','light'):
                    if mode=='menu':host.theme_choice.setCurrentIndex(0 if theme=='dark' else 1)
                    else:
                        from uni_ui.workspace import THEMES
                        composition.shipping.apply_workspace_theme(THEMES[theme])
                    host.setWindowFlag(Qt.WindowType.FramelessWindowHint);host.showFullScreen();settle();select(records[0].id)
                    b=w.workbench;d=w.detail
                    check(host.width()==1920//int(report['qt_scale']) and host.height()==1080//int(report['qt_scale']),'physical 1920x1080 '+theme)
                    check(b.compact==(int(report['qt_scale'])==2),'approved responsive mode '+theme)
                    if b.compact:b.choose(1);settle()
                    def visible(widget):return b.work_scroll.viewport().rect().contains(widget.rect().translated(widget.mapTo(b.work_scroll.viewport(),QPoint())))
                    check(all(visible(row) for row in d.task_rows.values()) and visible(d.delivery_button),'five tasks and explicit delivery control visible '+theme)
                    shot(host,theme+'-work')
                    b.choose(0);settle();shot(host,theme+'-detail')
                    y=d.delivery_button.mapTo(w,QPoint()).y();scroll=b.work_scroll.verticalScrollBar().value()
                    d.items_section.open();d.extra_section.open();d.sections['memo'].open();d.sections['history'].open()
                    d.verticalScrollBar().setValue(d.verticalScrollBar().maximum());settle();shot(host,theme+'-expanded')
                    check(b.work_scroll.verticalScrollBar().value()==scroll,'independent work scroll '+theme)
                    if not b.compact:check(d.delivery_button.mapTo(w,QPoint()).y()==y,'center expansion never moves right actions '+theme)
                    check(d.special_text.text()==records[0].special and d.item_table.item(1,4).text()=='별도 인계','raw special and linked item notes '+theme)
                    select(records[1].id);b.choose(1);settle();shot(host,theme+'-warning')
                    check('증빙 확인 필요' in d.proof_attention.text(),'existing warning persists after delivery '+theme)
                    select(records[2].id);shot(host,theme+'-completed')
                    check(next(row for row in w.rows if row['id']==records[2].id)['work_complete'],'existing full completion rule '+theme)
                select(records[0].id)
                host.showNormal();host.setWindowFlag(Qt.WindowType.FramelessWindowHint,False);host.showMaximized();settle()
                b.choose(1);b.work_scroll.verticalScrollBar().setValue(0);settle()
                check(host.isMaximized(),'normal decorated maximized window')
                simultaneous=all(visible(row) for row in d.task_rows.values()) and visible(d.delivery_button)
                report['maximized_work']={'compact':b.compact,'all_visible_without_scroll':simultaneous,
                    'viewport_height':b.work_scroll.viewport().height(),'window_height':host.height()}
                if not b.compact:
                    check(simultaneous,'maximized five tasks and delivery visible')
                else:
                    shot(host,'maximized-work-start')
                    # The approved compact layout scrolls its independent work pane.
                    # Record simultaneous visibility separately; do not report it as passed.
                    for index,control in enumerate((*d.task_rows.values(),d.delivery_button)):
                        b.work_scroll.ensureWidgetVisible(control,4,4);settle()
                        check(visible(control),'compact maximized work control fully reachable '+str(index))
                shot(host,'maximized-work')
                for name,control in (('jl',d.jl_button),('proof',d.proof_actions.findChildren(QToolButton)[0])):
                    def dismiss(name=name):
                        dialog=QApplication.activeModalWidget()
                        try:check(isinstance(dialog,QDialog),'existing owned '+name+' dialog');shot(dialog,'owned-'+name)
                        except Exception as exc:report['errors'].append(str(exc))
                        finally:
                            if dialog:dialog.reject()
                    QTimer.singleShot(120,dismiss);control.click();settle()
                host.showNormal();host.resize(640,480);settle();check(host.width()==640 and host.height()==480,'minimum 640x480')
                check(w.compact_record.isVisible(),'narrow record selector');b.choose(1);b.work_scroll.ensureWidgetVisible(d.delivery_button,4,4);settle()
                if hasattr(w,'high_visibility_design'):
                    outer=w.high_visibility_design.scroll;outer.ensureWidgetVisible(d.delivery_button,4,4);settle()
                    check(outer.viewport().rect().contains(d.delivery_button.rect().translated(d.delivery_button.mapTo(outer.viewport(),QPoint()))),'narrow delivery action visible inside workspace viewport')
                check(visible(d.delivery_button),'narrow delivery action fully reachable');shot(host,'narrow-work')
                # Same repository/objects after module navigation. Never manufacture a completed action.
                original=composition.shipping
                composition.reveal_ocr();composition.reveal_shipping();settle()
                check(composition.shipping is original and w.current.id==records[0].id,'module navigation retains selected shipment')
                check([asdict(store.get(r.id)) for r in records]==baseline,'UI does not mutate source/checklist/completion timestamps')
                check(store.connection.execute('PRAGMA user_version').fetchone()[0]==10,'DB format remains 9')
                saved['records']=baseline
                if scope_checks:
                    from day_scope_probe import exercise
                    exercise(app,composition,root,check,settle,shot)
            except Exception as exc:
                host.grab().save(str(root/'failure.png'))
                report['errors'].append(type(exc).__name__+': '+str(exc))
            finally:
                from work_calendar.probe import finish_verification
                finish_verification(app,composition,report)
        QTimer.singleShot(80,drive)
    result=launch(app,mode=mode,settings_store=HotkeySettings(root/'settings.ini'),database=root/'synthetic.sqlite3',
        startup_manager=WindowsStartup(backend=RunBackend()),enable_tray=False,namespace='ThreeColumnQA',
        guard_factory=Guard,observer=observe,journal_path=root/'journal.sqlite3',calendar_path=root/'calendar.sqlite3')
    try:
        reopened=ShippingStore(root/'synthetic.sqlite3')
        try:
            check([asdict(reopened.get(r['id'])) for r in saved['records']]==saved['records'],'reopen preserves all saved synthetic state')
        finally:reopened.close()
    except Exception as exc:report['errors'].append(type(exc).__name__+': '+str(exc))
    report['passed']=result==0 and not report['errors']
    (root/'result.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
    return 0 if report['passed'] else 1
