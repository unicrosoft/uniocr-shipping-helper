"""Opt-in source/frozen dashboard QA. Generated documents and an explicit test DB only."""
from datetime import datetime
from pathlib import Path
import json,sys,time
from uuid import uuid4
from PySide6.QtCore import QDate,QTimer,Qt
from PySide6.QtTest import QTest
from PySide6.QtGui import QPalette,QColor
from PySide6.QtWidgets import QLabel,QToolButton


def run(app,output,mode):
    from module_launcher import run as launch
    from hotkey_settings import HotkeySettings
    from shipping_store import Shipment,Item
    from shipping_dashboard import WorkAction
    from uni_data import delivery_storage
    root=Path(output).resolve();root.mkdir(parents=True,exist_ok=False)
    result={'passed':False,'frozen':bool(getattr(sys,'frozen',False)),'mode':mode,'checks':[],
            'business_database_used':False,'qt_scale':__import__('os').environ.get('QT_SCALE_FACTOR','1')}
    failures=[];kept={}
    def check(value,caption):
        result['checks'].append({'name':caption,'passed':bool(value)})
        if not value:raise AssertionError(caption)
    def audit(event,args):
        if event=='sqlite3.connect' and str(args[0])!=':memory:':
            value=str(args[0])
            if value.startswith('file:'):
                from urllib.parse import urlsplit,unquote
                value=unquote(urlsplit(value).path)
                if sys.platform=='win32' and value.startswith('/'):value=value[1:]
            if not Path(value).resolve().is_relative_to(root):raise PermissionError('QA database outside test folder')
    sys.addaudithook(audit)
    class Guard:
        accepting=True
        def __init__(self,*_):pass
        def enter(self,**_):return True
        def attach(self,host):pass
        def stop_accepting(self):self.accepting=False
        def close(self):pass
    def observe(composition,guard):
        def drive():
            try:
                w=composition.shipping.workspace;store=composition.store
                composition.reveal_shipping();w.clock=lambda:datetime(2034,6,21,10)
                w.day.setDate(QDate(2034,6,21));w.refresh()
                check(all(c.value.text()=='0건' for c in w.dashboard.cards.values()),'empty dashboard is zero in every category')
                records=[]
                for i in range(20):
                    r=store.save(Shipment(customer=('매우 긴 합성 거래처명 '*8 if i==0 else '합성 거래처 ')+str(i),shipping_company='jiwoo',
                        request_date='2034-06-21',loading_date='2034-06-21',loading_time='16:00' if i==1 else '10:00',
                        unloading_date='2034-06-22' if i==1 else '2034-06-21',arrival_request='09:00 도착',
                        loading_place='' if i==0 else '충북 음성군 대소읍',unloading_place='서울 성수동',
                        special='상하차 특이사항 원문\n'*12,urgent=i==0,items=[Item('합성 품목','12','박스','규격','비고')],
                        shipment_type='visit' if i==2 else 'general',visit_date='2034-06-21' if i==2 else '',
                        visit_start='08:30' if i==2 else '',visit_place='합성 방문지' if i==2 else ''))
                    records.append(r)
                w.selected_id=records[0].id;w.refresh();before=store.connection.total_changes
                for key,card in w.dashboard.cards.items():
                    expected=[r['id'] for r in w.dashboard_groups[key]]
                    QTest.mouseClick(card,Qt.MouseButton.LeftButton);app.processEvents()
                    check([r['id'] for r in w.rows]==expected and card.value.text()==str(len(expected))+'건','card/filter agreement: '+key)
                check(store.connection.total_changes==before,'all card navigation is read-only')
                check(w.rows[0]['id']==records[2].id and w.rows[-1]['id']==records[1].id,'visit first and exact afternoon overnight last within loading day')
                w.selected_id=records[0].id;w.refresh()
                check(w.detail.special_text.text()=='상하차 특이사항 원문\n'*12,'special original is displayed intact')
                check(bool(w.detail.findChild(QLabel,'detailCustomer')) and '46px' in w.styleSheet(),'large customer heading preserved')
                panel=w.detail.priority_label
                check(len(panel.buttons)>2 and not panel.more.isVisible(),'priority actions default to two')
                QTest.mouseClick(panel.toggle,Qt.MouseButton.LeftButton);app.processEvents()
                check(panel.more.isVisible(),'additional actions expand')
                panel.toggle.click()
                errors=[]
                def inspect_editor():
                    try:
                        check(w.editor.record.id==records[0].id and w.editor.focusWidget() is w.editor.inputs['loading_place'],'priority click opens exact shipment and loading-place focus')
                    except Exception as exc:errors.append(str(exc))
                    finally:w.editor.reject()
                QTimer.singleShot(70,inspect_editor)
                action=next(b for a,b in zip(panel.actions,panel.buttons) if a.target=='edit' and a.field=='loading_place')
                w.detail.ensureWidgetVisible(action);QTest.mouseClick(action,Qt.MouseButton.LeftButton)
                check(not errors,'field focus callback completed without error')
                current=store.get(records[0].id)
                w.set_dashboard_filter('delivery');old=len(w.rows)
                delivery_storage.set_completed(store,current,True,0);w.refresh()
                check(len(w.rows)==old-1 and all(r['id']!=current.id for r in w.rows),'delivery confirmation immediately removes item from delivery card')
                w.set_dashboard_filter('proof')
                check(any(r['id']==current.id and r['proof_status']['warning'] for r in w.rows),'delivered missing-proof item remains in proof queue')
                w.set_dashboard_filter('all');w.selected_id=current.id;w.refresh()
                check(w.detail.proof_attention.objectName()=='proofAttention' and w.current.urgent,'proof warning and urgent marker coexist')
                d=w.detail
                check(d.layout.indexOf(d.proof_attention)<d.layout.indexOf(d.basic_info) and
                    d.layout.indexOf(d.proof_actions)<d.layout.indexOf(d.basic_info),'proof reasons and both attachment categories precede details')
                check(d.layout.indexOf(d.priority_label)<d.layout.indexOf(d.basic_info) and
                    d.layout.indexOf(d.dispatch_notice)<d.layout.indexOf(d.basic_info),'priority work and dispatch reason remain above long original notes')
                check(len(d.proof_actions.findChildren(QToolButton))==2,
                    'receipt and pallet proof remain separate entry points')
                check(all(a.target!='proof' for a in d.priority_label.actions),'explicit proof warning does not repeat the generic proof action')
                for size in ((1000,820),(720,700)):
                    available=composition.host.screen().availableGeometry()
                    composition.host.resize(min(size[0],available.width()-16),min(size[1],available.height()-16));app.processEvents()
                    check(w.splitter.height()>140 and all(w.dashboard.rect().contains(c.geometry()) for c in w.dashboard.cards.values()),'responsive dashboard and independently scrolling detail at '+str(size))
                    check(w.daily_list.horizontalScrollBar().maximum()==0 and w.detail.horizontalScrollBar().maximum()==0,
                          'no clipped horizontal content at '+str(size)+' '+str((w.daily_list.horizontalScrollBar().maximum(),w.detail.horizontalScrollBar().maximum())))
                    check(w.heading_bar.height()<45,'title and inquiry navigation occupy one compact row at '+str(size))
                    check(w.dashboard.columns==(6 if w.dashboard.width()>=900 else 3 if w.dashboard.width()>=420 else 2),
                          'six existing cards reflow without changing memberships at '+str(size))
                    composition.host.grab().save(str(root/('dashboard-'+str(size[0])+'.png')))
                original_palette=app.palette();dark_palette=QPalette(original_palette)
                try:
                    for role,color in ((QPalette.ColorRole.Window,'#202226'),(QPalette.ColorRole.WindowText,'#edf0f4'),
                            (QPalette.ColorRole.Base,'#282b30'),(QPalette.ColorRole.Text,'#edf0f4'),
                            (QPalette.ColorRole.Button,'#282b30'),(QPalette.ColorRole.ButtonText,'#edf0f4')):
                        dark_palette.setColor(role,QColor(color))
                    app.setPalette(dark_palette)
                    from shipping_style import shipping_style
                    w.setStyleSheet(shipping_style());app.processEvents()
                    check('background:#5c4b22' in w.styleSheet() and 'color:#fff4ce' in w.styleSheet(),
                          'dark Qt palette preserves readable proof warning and card foregrounds')
                    check(w.daily_list.horizontalScrollBar().maximum()==0 and w.detail.horizontalScrollBar().maximum()==0,
                          'dark palette keeps both panels free of horizontal clipping')
                    composition.host.grab().save(str(root/'dashboard-dark.png'))
                finally:
                    app.setPalette(original_palette);w.setStyleSheet(shipping_style());app.processEvents()
                w.day.setDate(QDate(2034,6,22));check(w.dashboard.cards['all'].value.text()=='1건','date movement recalculates related unique shipments')
                kept['id']=current.id
            except Exception as exc:failures.append(type(exc).__name__+': '+str(exc))
            finally:composition.request_exit()
        QTimer.singleShot(0,drive)
    code=launch(app,mode=mode,settings_store=HotkeySettings(root/'settings.ini'),database=root/'test.sqlite3',
        namespace='DashboardQA-'+uuid4().hex[:12],enable_tray=False,guard_factory=Guard,observer=observe,show_errors=False)
    if not failures and kept:
        from shipping_store import ShippingStore
        store=ShippingStore(root/'test.sqlite3')
        try:check(bool(delivery_storage.read(store,kept['id'])['completed_at']),'explicit delivery state survives repository reopen')
        finally:store.close()
    result.update(passed=code==0 and not failures and len(result['checks'])>=20,errors=failures)
    (root/'result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    return 0 if result['passed'] else 1
