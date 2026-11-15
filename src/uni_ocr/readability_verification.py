"""Synthetic 1/10/20-record layout checks; invoked only by opt-in verification."""
from qa_company import save_with_synthetic_proofs
from qa_company import synthetic_proofs
from qa_company import synthetic_company
from dataclasses import asdict
from pathlib import Path
from PySide6.QtCore import QDate,QPoint,QRect,Qt
from PySide6.QtTest import QTest
from shipping_store import Shipment,Task,Item


def sample(index,day):
    record=Shipment(customer=f'가상 거래처 {index+1:02}',request_date=day,
        loading_date='2034-07-19',loading_time='14:00',unloading_date='2034-07-20',
        arrival_request='11:00 도착 요청',items=[Item('합성 품목','3','박스')])
    kind=index%7
    if kind==0:record.urgent=True;record.loading_date=record.loading_time=''
    elif kind==1:
        record.loading_date=day;record.loading_time='09:00'
        for i in (0,1,2,3):record.tasks[i].state='done'
    elif kind==2:
        for i in (0,2,3,4):record.tasks[i].state='done'
    elif kind==3:
        record.status='completed'
        for task in record.tasks:task.state='done'
    elif kind==4:record.status='cancelled';record.cancel_reason='가상 취소'
    elif kind==5:
        record.loading_date=day;record.loading_time='10:00';record.special='합성 주의사항'
        record.tasks[1].state='na'
    else:
        record.customer+=' · 긴 거래처명 '*18
        record.tasks=[Task('자연스럽게 줄바꿈할 긴 가상 업무 '+('가상 설명 '*14))]
    return record


def check_layout(window,application,count):
    w=window.workspace
    assert len(w.rows)==w.daily_list.count()==count and w.total_card.value.text()==str(count)
    assert w.daily_list.horizontalScrollBar().maximum()==w.detail.horizontalScrollBar().maximum()==0
    assert w.new_action in w.request_button.menu().actions() and w.new_action.isEnabled()
    for widget in (w.day,w.request_button,w.tools_button,w.filter_button,w.detail):
        assert window.rect().contains(QRect(widget.mapTo(window,QPoint()),widget.size()))
    w.detail.show_section('tasks');application.processEvents();QTest.qWait(20)
    rows=[w.detail.task_layout.itemAt(i).widget() for i in range(w.detail.task_layout.count())]
    rows=[row for row in rows if row and row.findChildren(type(next(iter(w.detail.task_toggles.values()))))]
    assert rows and all(row.height()==(34 if w.workbench.compact else 40) for row in rows), ([row.height() for row in rows],w.workbench.compact)
    for identity,toggle in w.detail.task_toggles.items():
        menu=w.detail.task_menu_buttons[identity]
        assert toggle.parentWidget().rect().contains(toggle.geometry())
        assert menu.parentWidget().rect().contains(menu.geometry())
        assert menu.geometry().left()>toggle.geometry().right()
    for first,second in zip(rows,rows[1:]):assert first.geometry().bottom()<second.geometry().top()
    # The approved work panel scrolls independently from shipment details.
    last=list(w.detail.task_toggles.values())[-1]
    previous_scroll=w.workbench.work_scroll.verticalScrollBar().value()
    w.detail.ensureWidgetVisible(last,0,8);application.processEvents()
    viewport=w.workbench.work_scroll.viewport()
    assert viewport.rect().contains(QRect(last.mapTo(viewport,QPoint()),last.size()))
    assert w.splitter.height()>120
    assert all(w.dashboard.rect().contains(card.geometry()) for card in w.dashboard.cards.values())
    w.workbench.work_scroll.verticalScrollBar().setValue(previous_scroll)
    item_rects=[w.daily_list.visualItemRect(w.daily_list.item(i)) for i in range(count)]
    heights=[88 if w.daily_list.item(i).data(Qt.ItemDataRole.UserRole+1).get('proof_status',{}).get('warning') else 68 for i in range(count)]
    assert [rect.height() for rect in item_rects]==heights
    visible=sum(w.daily_list.viewport().rect().contains(rect) for rect in item_rects)
    w.daily_list.verticalScrollBar().setValue(w.daily_list.verticalScrollBar().maximum());application.processEvents()
    assert w.daily_list.visualItemRect(w.daily_list.item(count-1)).bottom()<w.daily_list.viewport().height()
    w.daily_list.verticalScrollBar().setValue(0)
    return {'count':count,'size':[window.width(),window.height()],'fully_visible_cards':visible,
            'card_heights':heights,'default_task_row_heights':[row.height() for row in rows]}


def exercise(window,application,destination):
    root=Path(destination);root.mkdir()
    w=window.workspace;original_day=w.day.date();original_id=w.selected_id;original_size=window.size()
    previous={row['id']:asdict(window.store.get(row['id'])) for row in window.store.list()}
    cases=[]
    for group,count in enumerate((1,10,20)):
        day=QDate(2034,6,1).addDays(group*10)
        saved=[save_with_synthetic_proofs(window.store,sample(i,day.toString('yyyy-MM-dd'))) for i in range(count)]
        before={r.id:asdict(window.store.get(r.id)) for r in saved}
        w.selected_id=saved[0].id;w.day.setDate(day)
        for width,height in ((1120,820),(720,500),(640,480)):
            window.resize(width,height);QTest.qWait(25)
            case=check_layout(window,application,count);case['requested_size']=[width,height];cases.append(case)
            window.grab().save(str(root/f'count-{count}-{window.width()}x{window.height()}.png'))
            if count==20 and width==1120:
                w.daily_list.verticalScrollBar().setValue(w.daily_list.verticalScrollBar().maximum());application.processEvents()
                window.grab().save(str(root/f'count-20-bottom-{window.width()}x{window.height()}.png'))
                w.daily_list.verticalScrollBar().setValue(0)
        assert {r.id:asdict(window.store.get(r.id)) for r in saved}==before
    assert {identity:asdict(window.store.get(identity)) for identity in previous}==previous
    w.selected_id=original_id;w.day.setDate(original_day);window.resize(original_size);application.processEvents()
    return {'passed':True,'synthetic_only':True,'cases':cases,'viewing_preserves_records':True}
