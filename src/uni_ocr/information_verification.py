"""Opt-in synthetic information-first UI and item persistence QA; no default DB access."""
from qa_company import synthetic_company
from dataclasses import asdict
import json
from pathlib import Path
import subprocess
import sys
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication,QLabel
from request_verification import window_for,close
from shipping_store import Shipment,Item,Task,LEGACY_DEFAULT_TASKS,DEFAULT_TASKS


def select(workspace,identifier):
    for index in range(workspace.daily_list.count()):
        item=workspace.daily_list.item(index)
        if item.data(Qt.ItemDataRole.UserRole)==identifier:
            workspace.daily_list.setCurrentItem(item);return
    raise AssertionError('Synthetic shipment not found')


def run(destination):
    root=Path(destination).resolve();root.mkdir(parents=True,exist_ok=False)
    app=QApplication.instance() or QApplication([]);window=None
    report={'passed':False,'synthetic_only':True,'production_db_opened':False,'checks':[]}
    def check(value,label):
        if not value:raise AssertionError(label)
        report['checks'].append(label)
    try:
        window=window_for(root);window.show();QTest.qWait(30);w=window.workspace
        day=w.day.date().toString('yyyy-MM-dd')
        old=window.store.save(synthetic_company(Shipment(customer='가상 기존 출고',request_date=day,
            items=[Item('이전 원문 품명','2','개')],memo='보존 메모',tasks=[Task(t) for t in LEGACY_DEFAULT_TASKS])))
        old.tasks[4].state='done';old.tasks[6].state='na';old=window.store.save(synthetic_company(old))
        old_before=asdict(old);old_history=window.store.history(old.id)
        check(len(old.tasks)==9,'legacy nine-task record generated without changing its task IDs')
        records=[]
        special='상차·하차 요청 원문\n파렛트 적재 조건 / 수작업 하차\n11:30 도착 지정 / 샘플 준비\n2차 상차·하차 <원문> 그대로'
        for index in range(20):
            record=window.store.save(synthetic_company(Shipment(customer=f'가상 거래처 {index+1:02}',request_date=day,
                loading_date=day,loading_time='10:00',unloading_date=day,unloading_time='11:30',arrival_request='11:30까지',
                loading_place='가상 상차지',unloading_place='가상 하차지',transport='hired',driver='가상 기사',special=special,
                items=[Item('합성 품목 A','720','박스','6.5온스 / 1000개입','파렛트 조건 원문'),Item('합성 품목 B','2+3','개','별도 규격','품목별 비고')])))
            records.append(record)
        check(all([t.title for t in r.tasks]==list(DEFAULT_TASKS) for r in records),'new records receive exactly five tasks; legacy defaults never reset')
        check(asdict(window.store.get(old.id))==old_before and window.store.history(old.id)==old_history,'new registrations leave all legacy tasks completion times and history unchanged')
        close(app,window);window=None
        for count in (1,10,20):
            scenario=root/f'count-{count}';scenario.mkdir()
            window=window_for(scenario);window.show();w=window.workspace
            for source in records[:count]:
                value=Shipment(**{key:val for key,val in asdict(source).items() if key not in ('items','tasks','version','created_at','updated_at')},
                    items=[Item(**asdict(i)) for i in source.items])
                window.store.save(synthetic_company(value))
            w.refresh()
            for size in ((1120,820),(720,500),(640,480)):
                window.resize(*size);w.refresh();w.daily_list.setCurrentRow(0);QTest.qWait(30)
                d=w.detail
                customer=d.findChild(QLabel,'detailCustomer')
                check(customer is not None and customer.font().pixelSize()==46,
                      f'{count} cards at {size}: detail customer uses larger 46px font')
                check(customer.parentWidget().rect().contains(customer.geometry()) and customer.height()>=customer.heightForWidth(customer.width()),
                      f'{count} cards at {size}: doubled customer text wraps within its header')
                check(w.daily_list.count()==count,f'{count} cards at {size}: requested list density')
                check(d.basic_info.isVisible() and d.item_table is not None and d.item_table.isVisible() and d.special_text.isVisible(),f'{count} cards at {size}: information items special are not in a fold')
                check(not d.extra_section.toggle.isChecked(),f'{count} cards at {size}: auxiliary sections start collapsed')
                check(d.basic_info.y()<d.item_table.y()<d.special_text.y()<d.task_page.y()<d.extra_section.y(),f'{count} cards at {size}: information-first vertical order')
                check(d.special_text.text()==special,f'{count} cards at {size}: literal original special text')
                check(d.horizontalScrollBar().maximum()==0 and d.item_table.horizontalScrollBar().maximum()==0 and d.item_table.verticalScrollBar().maximum()==0,f'{count} cards at {size}: no clipped nested item scroll')
                check([d.item_table.item(0,c).text() for c in range(5)]==['합성 품목 A','6.5온스 / 1000개입','720','박스','파렛트 조건 원문'],f'{count} cards at {size}: five item values connected')
                check(all(d.basic_values[k].text()==v for k,v in {'상차지':'가상 상차지','하차지':'가상 하차지','운송':'용차','기사':'가상 기사','도착 요청시간':'11:30까지'}.items()),f'{count} cards at {size}: core fields visible without folding')
                if size==(1120,820) and count in (1,20):window.grab().save(str(root/f'information-{count}-{size[0]}.png'))
                if size==(640,480) and count==20:window.grab().save(str(root/'information-20-640.png'))
            close(app,window);window=None
        window=window_for(root);window.show();w=window.workspace;w.refresh();select(w,records[0].id);QTest.qWait(20)
        from menu_verification import drive_editor
        def edit(dialog):
            dialog.tabs.setCurrentIndex(1)
            check(dialog.items.columnCount()==5,'actual item editor provides specification and per-item note fields')
            dialog.items.item(0,3).setText('사용자 수정 규격');dialog.items.item(0,4).setText('사용자 수정 비고')
        drive_editor(app,w,w.edit_button,edit)
        changed=window.store.get(records[0].id)
        check(changed.items[0].specification=='사용자 수정 규격' and changed.items[0].note=='사용자 수정 비고','mouse-driven editor saves new item fields')
        task=changed.tasks[0];w.detail.show_section('tasks');QTest.qWait(20)
        w.detail.ensureWidgetVisible(w.detail.task_toggles[task.id]);app.processEvents()
        QTest.mouseClick(w.detail.task_toggles[task.id],Qt.MouseButton.LeftButton);app.processEvents()
        check(window.store.get(changed.id).tasks[0].state=='done','checklist click immediately saves below information')
        check(window.store.get(changed.id).items==changed.items,'checklist update preserves item details')
        w.next.click();w.previous.click();select(w,changed.id);QTest.qWait(20)
        check(w.current.id==changed.id and w.detail.item_table.item(0,1).text()=='사용자 수정 규격','daily navigation returns to saved information and selected shipment')
        check(asdict(window.store.get(old.id))==old_before and window.store.history(old.id)==old_history,'UI tests never modify legacy record or history')
        from checklist_verification import exercise as check_checklist
        check_checklist(app,window,root,check)
        expected={r['id']:asdict(window.store.get(r['id'])) for r in window.store.list()}
        (root/'reopen-config.json').write_text(json.dumps({'synthetic_only':True,'records':expected,'selected':changed.id},ensure_ascii=False),encoding='utf-8')
        report['screen_ratio']=window.devicePixelRatioF();close(app,window);window=None
        command=[sys.executable]+([] if getattr(sys,'frozen',False) else [str(Path(__file__).with_name('app.py'))])+['--verify-information-reopen',str(root)]
        child=subprocess.run(command,capture_output=True,timeout=120,creationflags=subprocess.CREATE_NO_WINDOW)
        reopened=json.loads((root/'reopen-result.json').read_text(encoding='utf-8'))
        check(child.returncode==0 and reopened['passed'],'separate process reopens saved item details and both checklist generations')
        report['reopen']=reopened;report['passed']=True
    except Exception as exc:report['error']=type(exc).__name__+': '+str(exc)
    finally:
        if window is not None:close(app,window)
        (root/'information-verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    return 0 if report['passed'] else 1


def reopen(destination):
    root=Path(destination);config=json.loads((root/'reopen-config.json').read_text(encoding='utf-8'))
    if not config.get('synthetic_only'):return 1
    app=QApplication.instance() or QApplication([]);window=None;report={'passed':False,'checks':[]}
    try:
        window=window_for(root);window.show();app.processEvents();w=window.workspace
        assert {r['id']:asdict(window.store.get(r['id'])) for r in window.store.list()}==config['records']
        report['checks'].append('every synthetic record item task completion and timestamp roundtrips in fresh process')
        select(w,config['selected']);QTest.qWait(30)
        assert w.detail.item_table.item(0,1).text()=='사용자 수정 규격'
        assert w.detail.item_table.item(0,4).text()=='사용자 수정 비고'
        report['checks'].append('item specification and note reconnect to the always-visible detail table after restart')
        assert not w.detail.extra_section.toggle.isChecked() and len(w.detail.task_toggles)==5
        report['checks'].append('new five-task checklist and closed extras restored without altering legacy records')
        report['passed']=True
    except Exception as exc:report['error']=type(exc).__name__+': '+str(exc)
    finally:
        if window is not None:close(app,window)
        (root/'reopen-result.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    return 0 if report['passed'] else 1
