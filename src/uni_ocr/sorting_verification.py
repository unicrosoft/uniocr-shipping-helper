"""Synthetic calendar priority/menu/restart QA. Never opens the default business DB."""
from qa_company import synthetic_company
from dataclasses import asdict
from datetime import datetime
import json
from pathlib import Path
import subprocess
import sys
from PySide6.QtCore import Qt,QDate
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from shipping_store import Shipment,ShippingStore
from request_verification import window_for,close
from editor_verification import settle
from filter_verification import choose_action
from menu_verification import drive_editor

DAY='2026-11-10'


def choose(workspace,identifier):
    for i,row in enumerate(workspace.rows):
        if row['id']==identifier:workspace.daily_list.setCurrentRow(i);return
    raise AssertionError('synthetic shipment not displayed')


def populate(store):
    records={}
    def add(key,**values):
        records[key]=store.save(synthetic_company(Shipment(customer='합성 '+key,**values)));return records[key]
    add('완료 방문',status='completed',shipment_type='visit',visit_date=DAY,visit_start='07:00')
    add('긴급 다른일정',request_date=DAY,urgent=True)
    add('도착 미정',unloading_date=DAY,arrival_request='오전 중',urgent=True)
    add('도착 11',unloading_date=DAY,arrival_request='11시 도착',urgent=True)
    add('도착 09',unloading_date=DAY,arrival_request='09:00까지')
    add('방문 미정',shipment_type='visit',visit_date=DAY,urgent=True)
    add('방문 10',shipment_type='visit',visit_date=DAY,visit_start='10:00',visit_end='11:00',urgent=True)
    add('방문 08',shipment_type='visit',visit_date=DAY,visit_start='08:00',visit_end='09:00')
    add('익일 오전중',unloading_date='2026-11-11',arrival_request='오전 중',urgent=True)
    add('익일 11',unloading_date='2026-11-11',arrival_request='11시 도착',urgent=True)
    add('익일 09',unloading_date='2026-11-11',arrival_request='09:00까지')
    add('익일 08',unloading_date='2026-11-11',arrival_request='오전 8시~10시')
    add('중복 표시사유',request_date=DAY,loading_date=DAY,unloading_date='2026-11-11',arrival_request='10:00')
    r=add('직접 준비',request_date=DAY,loading_date='2026-11-13',loading_time='09:00')
    store.save_dispatch_plan(r.id,DAY,'12:00',shipment_version=r.version)
    add('권장 준비',loading_date='2026-11-11',loading_time='09:00')
    add('일반 이후',request_date=DAY,loading_date='2026-11-15',loading_time='13:00',unloading_date='2026-11-15',arrival_request='14:00')
    for key,state in (('배차 완료','done'),('배차 불필요','na')):
        r=add(key,request_date=DAY,unloading_date='2026-11-11',arrival_request='오전 중')
        next(t for t in r.tasks if t.title=='배차 접수').state=state;records[key]=store.save(synthetic_company(r))
    add('취소',status='cancelled',cancel_reason='합성 취소',unloading_date=DAY,arrival_request='08:00')
    add('익일 오후 숨김',unloading_date='2026-11-11',arrival_request='오후 중')
    add('익일 방문 숨김',shipment_type='visit',visit_date='2026-11-11',unloading_date='2026-11-11',arrival_request='09:00')
    for key,values in (
        ('이전일 방문',dict(shipment_type='visit',visit_date='2026-11-09',visit_start='12:00')),
        ('이전일 상차',dict(loading_date='2026-11-09',loading_time='17:00',unloading_date=DAY)),
        ('당일 일반09',dict(loading_date=DAY,loading_time='09:00',unloading_date=DAY)),
        ('당일 일반17',dict(loading_date=DAY,loading_time='17:00',unloading_date=DAY)),
        ('당일 익일13',dict(loading_date=DAY,loading_time='13:00',unloading_date='2026-11-11')),
        ('당일 익일15',dict(loading_date=DAY,loading_time='15:00',unloading_date='2026-11-11')),
        ('당일 시각미정',dict(loading_date=DAY,unloading_date=DAY)),
        ('동일조건 A',dict(loading_date=DAY,loading_time='10:00',unloading_date=DAY)),
        ('동일조건 B',dict(loading_date=DAY,loading_time='10:00',unloading_date=DAY,urgent=True)),
        ('날짜 미정',dict()),
        ('경과 경고',dict(loading_date=DAY,loading_time='16:00',unloading_date=DAY,arrival_request='17:00',
            loading_place='충북 음성군 대소읍 합성로 1',unloading_place='경기 수원시 합성로 1'))):
        add(key,request_date=DAY,**values)
    return records


def run(destination):
    root=Path(destination).resolve();root.mkdir(parents=True,exist_ok=False)
    app=QApplication.instance() or QApplication([]);window=None
    report={'passed':False,'synthetic_only':True,'production_db_opened':False,'checks':[]}
    def check(value,label):
        if not value:raise AssertionError(label)
        report['checks'].append(label)
    try:
        window=window_for(root);window.show();w=window.workspace;w.clock=lambda:datetime(2026,11,10,12,0);records=populate(window.store)
        w.day.setDate(QDate.fromString(DAY,'yyyy-MM-dd'));w.refresh();settle(app)
        prefix=['이전일 방문','이전일 상차','방문 08','방문 10','방문 미정','당일 일반09','동일조건 A','동일조건 B','경과 경고','당일 일반17',
            '중복 표시사유','당일 시각미정','당일 익일13','당일 익일15','권장 준비','직접 준비','일반 이후']
        check([r['id'] for r in w.rows[:len(prefix)]]==[records[k].id for k in prefix],'loading dates ascend with visits first per date and afternoon-next-day shipments last per date; urgency and dispatch clocks never reorder these groups')
        check(next(r for r in w.rows if r['id']==records['경과 경고'].id)['priority_label']=='배차 시각 경과','overdue pending dispatch stays visibly warned independently of loading-time order')
        check(all(r['sort_gaps'] for r in w.rows if r['id'] in (records['날짜 미정'].id,records['당일 시각미정'].id)),'unknown loading dates and clocks explicitly request review')
        check({r['id'] for r in w.rows[-2:]}=={records['완료 방문'].id,records['취소'].id},'completed and cancelled shipments stay at the bottom even for selected-day schedules')
        check(not {records['익일 오후 숨김'].id,records['익일 방문 숨김'].id}&{r['id'] for r in w.rows},'next-afternoon and next-day visits never become previous-day dispatch cases')
        check(len(w.rows)==len({r['id'] for r in w.rows}) and len(w.rows)==30,'calendar counts shipments once across all overlapping reasons')
        check(next(r for r in w.rows if r['id']==records['익일 오전중'].id)['priority_label']=='오늘 배차 필요','vague morning has a dispatch notice without an invented arrival clock')
        for index,row in enumerate(w.rows):check(row['priority_reason'] in w.daily_list.item(index).toolTip(),'display priority reasons remain available in each card tooltip')
        for width,height in ((1120,820),(720,500),(640,480)):
            window.resize(width,height);settle(app)
            check(w.sort_button.parentWidget().rect().contains(w.sort_button.geometry()),f'{width}: sort menu stays inside the list heading')
            check(w.detail.horizontalScrollBar().maximum()==0,f'{width}: existing detail has no new horizontal clipping')
            window.grab().save(str(root/f'priority-{width}.png'))
        window.resize(1120,820);settle(app);choose(w,records['도착 09'].id);selected=w.current.id
        before={r.id:asdict(window.store.get(r.id)) for r in records.values()};dump='\n'.join(window.store.connection.iterdump())
        registration=[row[0] for row in window.store.connection.execute('SELECT id FROM shipments ORDER BY created_at,rowid') if row[0] in {r['id'] for r in w.rows} and window.store.get(row[0]).status=='active']
        for mode in ('registered','arrival','priority'):
            choose_action(app,w.sort_button,w.sort_actions[mode]);settle(app)
            check(w.sort_mode==mode and w.sort_actions[mode].isChecked(),mode+': native sort menu applies selected option')
            check(w.current.id==selected,mode+': reordering preserves the selected shipment')
            if mode=='registered':check([r['id'] for r in w.rows if r['status']=='active']==registration,'registration sort uses original registration order')
        check({r.id:asdict(window.store.get(r.id)) for r in records.values()}==before and '\n'.join(window.store.connection.iterdump())==dump,'all sort switches preserve shipment values checklist times and entire database contents')
        check(window.settings_store.load()==('Ctrl+Alt+Shift+F10',''),'sort saves never overwrite the existing capture shortcut')
        w.preparation_only.setChecked(True);settle(app)
        check({records[k].id for k in ('익일 08','익일 09','익일 11','익일 오전중','직접 준비','권장 준비')} <= {r['id'] for r in w.rows},'preparation filter includes next-morning and existing effective preparation cases')
        check(not any(r['shipment_type']=='visit' for r in w.rows),'preparation filter keeps visits out of dispatch')
        w.preparation_only.setChecked(False);settle(app)
        choose(w,records['익일 09'].id);task=next(t for t in w.current.tasks if t.title=='배차 접수')
        w.detail.ensureWidgetVisible(w.detail.task_toggles[task.id]);settle(app)
        QTest.mouseClick(w.detail.task_toggles[task.id],Qt.MouseButton.LeftButton);settle(app)
        done=window.store.get(records['익일 09'].id)
        check(next(t for t in done.tasks if t.id==task.id).state=='done' and done.id not in {r['id'] for r in w.rows},'actual checkbox completion removes a morning-only previous-day case')
        check('삭제하지 않았으며' in w.notice.text() and done.arrival_request=='09:00까지','disappearance is explained and original arrival text remains stored')
        choose(w,records['일반 이후'].id)
        drive_editor(app,w,w.edit_button,lambda dialog:dialog.urgent.setChecked(True));settle(app)
        check(w.current.urgent and next(r for r in w.rows if r['id']==w.current.id)['priority_label']=='배차 판단 정보 부족','editing urgency retains the star without inventing a recommendation from missing places')
        choose(w,records['익일 11'].id)
        def move(dialog):dialog.unloading.day.setDate(QDate(2026,11,12))
        drive_editor(app,w,w.edit_button,move);settle(app)
        check(records['익일 11'].id not in {r['id'] for r in w.rows} and window.store.get(records['익일 11'].id).unloading_date=='2026-11-12','date edit refreshes morning membership while retaining schedule history')
        check(len(window.store.history(records['익일 11'].id))==2,'date edit preserves old and new dates in existing history')
        w.day.setDate(QDate(2026,11,11));settle(app)
        check(records['익일 09'].id in {r['id'] for r in w.rows},'dispatch-completed shipment remains visible on its actual arrival day')
        window.show_search();w.search.setText('합성');w.refresh_search();settle(app)
        check(len(w.rows)==len(records),'integrated search still finds all synthetic shipments independently of daily sorting')
        window.shipping_button.click();w.day.setDate(QDate.fromString(DAY,'yyyy-MM-dd'));settle(app)
        choose_action(app,w.sort_button,w.sort_actions['arrival']);settle(app)
        expected={r.id:asdict(window.store.get(r.id)) for r in records.values()}
        (root/'reopen-config.json').write_text(json.dumps({'synthetic_only':True,'records':expected,'day':DAY,'order':[r['id'] for r in w.rows]},ensure_ascii=False),encoding='utf-8')
        report['screen_ratio']=window.devicePixelRatioF();close(app,window);window=None
        command=[sys.executable]+([] if getattr(sys,'frozen',False) else [str(Path(__file__).with_name('app.py'))])+['--verify-sorting-reopen',str(root)]
        child=subprocess.run(command,capture_output=True,timeout=90,creationflags=subprocess.CREATE_NO_WINDOW)
        report['reopen']=json.loads((root/'reopen-result.json').read_text(encoding='utf-8'))
        check(child.returncode==0 and report['reopen']['passed'],'fresh process restores chosen sort without changing stored shipments')
        report['passed']=True
    except Exception as exc:report['error']=type(exc).__name__+': '+str(exc)
    finally:
        if window is not None:close(app,window)
        (root/'sorting-verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    return 0 if report['passed'] else 1


def reopen(destination):
    root=Path(destination);config=json.loads((root/'reopen-config.json').read_text(encoding='utf-8'))
    if not config.get('synthetic_only'):return 1
    app=QApplication.instance() or QApplication([]);window=None;report={'passed':False,'checks':[]}
    try:
        window=window_for(root);window.show();w=window.workspace
        assert w.sort_mode=='arrival' and w.sort_actions['arrival'].isChecked();report['checks'].append('selected sort persists across a real process restart')
        w.day.setDate(QDate.fromString(config['day'],'yyyy-MM-dd'));w.refresh();settle(app)
        assert [r['id'] for r in w.rows]==config['order'];report['checks'].append('same date reopens with the same display order')
        assert {r['id']:asdict(window.store.get(r['id'])) for r in window.store.list()}==config['records'];report['checks'].append('all saved values checklist timestamps and statuses survive restart')
        assert window.settings_store.load()==('Ctrl+Alt+Shift+F10','');report['checks'].append('capture shortcut remains unchanged after sorting preference restart')
        report['passed']=True
    except Exception as exc:report['error']=type(exc).__name__+': '+str(exc)
    finally:
        if window is not None:close(app,window)
        (root/'reopen-result.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    return 0 if report['passed'] else 1
