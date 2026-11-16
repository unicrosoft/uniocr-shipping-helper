"""Daily/search card flows and persistence protections using generated records only."""
from qa_company import save_with_synthetic_proofs
from qa_company import synthetic_proofs
from qa_company import selected_window
from qa_company import synthetic_company
from copy import deepcopy
from dataclasses import asdict
import pytest
from PySide6.QtCore import Qt, QDate
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QWidget
from shipping_app import ShippingWindow
from shipping_store import Shipment, Item, Task
from shipping_summary import missing_information
from test_app import qapp, pump


@pytest.fixture
def window(qapp,tmp_path):
    result=selected_window(ShippingWindow(database_path=tmp_path/'synthetic.sqlite3',enable_tray=False))
    result.show()
    qapp.processEvents()
    yield result
    result.request_exit()
    pump(qapp,lambda:not result.thread.isRunning())
    qapp.processEvents()


def complete_record(day,**kwargs):
    return Shipment(customer='합성 거래처',request_date=day,loading_date=day,loading_time='09:00',
                    unloading_date=day,arrival_request='오전 중',**kwargs)


@pytest.mark.parametrize('field,caption',[('loading_date','상차일'),('loading_time','상차시간'),
                                        ('unloading_date','하차일'),('arrival_request','도착 요청시간')])
def test_required_information_uses_only_confirmed_fields_without_filling(field,caption):
    record=complete_record('2026-10-27')
    setattr(record,field,'')
    before=deepcopy(record)
    assert missing_information(record)==(caption,)
    assert missing_information(asdict(record))==(caption,)
    assert record==before


def test_completeness_does_not_require_exact_arrival_clock_or_driver_and_ignores_closed_records():
    record=complete_record('2026-10-27')
    assert missing_information(record)==()  # '오전 중' is preserved, not coerced to a clock.
    record.request_date=record.driver=record.unloading_time=''
    assert missing_information(record)==()
    record.status='completed'
    record.loading_time=''
    assert missing_information(record)==()
    record.status='cancelled'
    assert missing_information(record)==()


def test_daily_counts_records_once_and_completeness_is_independent_of_tasks(window):
    w=window.workspace
    day=w.day.date().toString('yyyy-MM-dd')
    good=window.store.save(synthetic_company(complete_record(day,items=[Item('품목 A','3','개'),Item('품목 B','5','개')])))
    # Calendar membership needs a confirmed schedule; missing time/delivery still
    # tests completeness independently of the completed checklist.
    missing=Shipment(customer='정보 미정',request_date=day,loading_date=day)
    for task in missing.tasks:task.state='done'
    missing=save_with_synthetic_proofs(window.store,missing)
    completed=window.store.save(synthetic_company(Shipment(customer='완료',request_date=day,loading_date=day,status='completed')))
    cancelled=window.store.save(synthetic_company(Shipment(customer='취소',request_date=day,loading_date=day,status='cancelled',cancel_reason='합성 취소')))
    request_only=window.store.save(synthetic_company(Shipment(customer='접수일만 있는 합성 건',request_date=day)))
    undated=window.store.save(synthetic_company(Shipment(customer='모든 날짜 미정 합성 건')))
    future=window.store.save(synthetic_company(Shipment(customer='미래 일정 합성 건',request_date=day,
        loading_date=w.day.date().addDays(7).toString('yyyy-MM-dd'))))
    scheduled={good.id,missing.id,completed.id,cancelled.id}
    all_records={r.id:asdict(window.store.get(r.id)) for r in (good,missing,completed,cancelled,request_only,undated,future)}
    w.refresh()
    assert len(w.rows)==4 and w.total_card.value.text()=='4'
    assert {r['id'] for r in w.rows}==scheduled
    assert all(r['date_reasons'] for r in w.rows)
    assert w.pending_card.value.text()=='1' and w.active_card.value.text()=='2'
    assert all(task.state=='done' for task in window.store.get(missing.id).tasks)
    assert all(task.state=='pending' for task in window.store.get(good.id).tasks)
    assert window.store.get(good.id).unloading_time==''
    # Showing cards and opening detail never normalizes or writes back the records.
    before=[asdict(window.store.get(row['id'])) for row in w.rows]
    window.search_button.click()
    assert {r['id'] for r in w.rows}==set(all_records)
    w.scope.setCurrentIndex(w.scope.findData('undated'))
    assert [r['id'] for r in w.rows]==[undated.id]
    assert request_only.id not in {r['id'] for r in w.rows}  # Existing undated scope includes request date too.
    w.scope.setCurrentIndex(w.scope.findData('all'))
    window.shipping_button.click()
    assert [asdict(window.store.get(row['id'])) for row in w.rows]==before
    assert {identifier:asdict(window.store.get(identifier)) for identifier in all_records}==all_records


def test_search_filters_expand_edit_task_and_restore_daily_context(window,qapp):
    w=window.workspace
    day=w.day.date().toString('yyyy-MM-dd')
    today=window.store.save(synthetic_company(complete_record(day,items=[Item('당일 품목','2','개')])))
    old=window.store.save(synthetic_company(complete_record('2026-09-14',driver='합성 기사',items=[Item('과거 품목','4','개')])))
    w.refresh()
    w.splitter.setSizes([300,600])
    sizes=w.splitter.sizes()
    window.search_button.click()
    # Integrated inquiry now presents the existing detail immediately on the right.
    assert w.mode=='search' and len(w.rows)==2 and w.detail_panel.isVisible()
    assert w.search_splitter.orientation()==Qt.Orientation.Horizontal
    w.search.setText('과거 품목')
    w.refresh_search()
    assert len(w.rows)==1 and w.current.id==old.id
    assert w.rows[0]['item_names']=='과거 품목'
    item=w.search_list.item(0)
    point=w.search_list.visualItemRect(item).center()
    QTest.mouseClick(w.search_list.viewport(),Qt.MouseButton.LeftButton,pos=point)
    assert w.detail_panel.isVisible() and w.expanded_id==old.id
    task=old.tasks[0]
    toggle=w.detail.task_toggles[task.id]
    w.detail.ensureWidgetVisible(toggle)
    qapp.processEvents()
    QTest.mouseClick(toggle,Qt.MouseButton.LeftButton)
    assert window.store.get(old.id).tasks[0].state=='done'
    assert window.store.get(today.id).tasks[0].state=='pending'
    assert w.mode=='search' and w.expanded_id==old.id
    assert w.detail_panel.isVisible()
    w.close_detail.click()
    assert not w.detail_panel.isVisible()
    window.shipping_button.click()
    assert w.mode=='day' and w.day.date().toString('yyyy-MM-dd')==day
    assert [r['id'] for r in w.rows]==[today.id]
    assert abs(w.splitter.sizes()[0]-sizes[0])<=2
    window.search_button.click()
    assert w.search.text()=='과거 품목' and w.current.id==old.id
    w.filter_buttons['completed'].click()
    assert not w.rows and not w.edit_button.isEnabled() and not w.detail_panel.isVisible()
    w.filter_buttons[''].click()
    assert len(w.rows)==1
    # Date navigation is independent of saved search criteria.
    window.shipping_button.click()
    w.next.click()
    assert not w.rows
    window.search_button.click()
    assert w.search.text()=='과거 품목' and len(w.rows)==1


def test_visible_checklist_refresh_has_no_ghost_widgets_and_folded_notes_remain_readable(window,qapp):
    w=window.workspace
    day=w.day.date().toString('yyyy-MM-dd')
    record=window.store.save(synthetic_company(complete_record(day,memo='보존할 메모',special='보존할 특이사항')))
    w.refresh()
    for index in range(5):
        task=record.tasks[0]
        if index%2:
            from menu_verification import choose_task_confirmation
            choose_task_confirmation(qapp,w,lambda:w.task_actions[task.id]['pending'].trigger())
        else:w.task_actions[task.id]['done'].trigger()
        managed={w.detail.layout.itemAt(i).widget() for i in range(w.detail.layout.count())}
        orphans=[child for child in w.detail.card.findChildren(QWidget,options=Qt.FindChildOption.FindDirectChildrenOnly)
                 if child not in managed and not child.isHidden()]
        assert not orphans
    qapp.processEvents()
    w.detail.sections['memo'].toggle.click()
    assert w.memo.isVisible() and '보존할 메모' in w.memo.toPlainText() and w.detail.special_text.isVisible() and w.detail.special_text.text()=='보존할 특이사항'
    w.detail.sections['history'].toggle.click()
    assert w.history.isVisible() and '체크리스트 상태 변경' in w.history.toPlainText()
    assert len(window.store.history(record.id))==6


def test_search_scope_and_empty_state_never_change_current_records(window):
    w=window.workspace
    record=window.store.save(synthetic_company(Shipment(customer='날짜 미정',items=[Item('품목 1'),Item('품목 2')])))
    before=asdict(record)
    window.search_button.click()
    w.scope.setCurrentIndex(w.scope.findData('undated'))
    assert w.current.id==record.id and w.rows[0]['item_names']=='품목 1 · 품목 2'
    w.search.setText('없는 내용')
    w.refresh_search()
    assert not w.rows and w.empty_hint.isVisible()
    assert asdict(window.store.get(record.id))==before


def test_long_customer_and_task_titles_scroll_without_forcing_a_wider_window(window,qapp):
    w=window.workspace
    record=complete_record(w.day.date().toString('yyyy-MM-dd'))
    record.customer='긴 거래처명 '*60
    record.tasks=[Task('자세히 확인해야 하는 업무 '+('가상 내용 '*35))]+[Task(f'추가 합성 업무 {i}') for i in range(30)]
    saved=window.store.save(synthetic_company(record))
    window.resize(640,480)
    w.refresh()
    qapp.processEvents()
    assert window.width()==640
    assert w.detail.horizontalScrollBar().maximum()==0
    assert w.detail.verticalScrollBar().maximum()>0
    assert w.list_widget.count()==1 and w.list_widget.itemWidget(w.list_widget.item(0)) is None
    assert window.store.get(saved.id).customer==record.customer
