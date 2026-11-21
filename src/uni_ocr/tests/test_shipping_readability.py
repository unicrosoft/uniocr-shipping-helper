from qa_company import save_with_synthetic_proofs
from qa_company import synthetic_proofs
from qa_company import synthetic_company
from copy import deepcopy
from dataclasses import asdict
import pytest
from PySide6.QtCore import QDate,Qt
from PySide6.QtTest import QTest
from shipping_store import Shipment
from shipping_summary import priority_work,calendar_caption,work_signals
from readability_verification import sample,check_layout
from test_daily_intake import window,intake
from test_request_document import packet
from test_app import qapp


def row(**values):
    result=asdict(Shipment(customer='가상상사',loading_date='2034-06-01',loading_time='09:00',
        unloading_date='2034-06-02',arrival_request='11:00 도착'))
    result['pending_titles']=['출고요청서 공유','물품 및 수량 확인','배차 필요 여부 확인','배차 접수','차량 및 기사 확인','상차시간 조율']
    result.update(values);return result


@pytest.mark.parametrize('updates,expected',[
    ({'loading_date':'','loading_time':''},('상차일 확인 필요','수량 확인 대기')),
    ({'urgent':True,'loading_date':'','loading_time':''},('상차일 확인 필요','배차 필요 여부 확인')),
    ({'dispatch_on_date':True},('배차 필요 여부 확인','수량 확인 대기')),
    ({'dispatch_needs_review':True},('배차 일정 변경 확인','수량 확인 대기')),
    ({'date_reasons':('loading',)},('수량 확인 대기','상차시간 조율')),
    ({'date_reasons':('unloading',),'arrival_request':''},('도착 요청시간 확인 필요','배차 필요 여부 확인')),
    ({'customer':'','loading_date':'','loading_time':''},('거래처 확인 필요','상차일 확인 필요')),
    ({'status':'completed'},()),({'status':'cancelled'},()),
    ({'pending_titles':[]},()),
    ({'pending_titles':['맞춤 확인 업무']},('맞춤 확인 업무',)),
    ({'pending_titles':['배차 접수'],'urgent':True},('배차 접수 확인',)),
    ({'special':'실제 특이사항','pending_titles':['출고요청서 공유','특이사항 전달 및 확인']},('특이사항 전달 및 확인','출고요청서 공유')),
])
def test_priority_is_truthful_bounded_and_does_not_mutate(updates,expected):
    data=row(**updates);before=deepcopy(data)
    assert priority_work(data)==expected and data==before
    assert len(priority_work(data))<=2


def test_equal_information_may_share_hints_without_inventing_differences():
    a=row();b=row(customer='다른 가상상사',arrival_request='오후 중')
    assert priority_work(a)==priority_work(b)
    assert '미접수' not in ' '.join(priority_work(row(urgent=True)))


@pytest.mark.parametrize('reason,origin,expected',[
    ('request','','요청일'),('loading','','상차일'),('unloading','','하차일'),
    ('received','','요청서 접수일'),('dispatch','manual','배차 준비(직접 지정)'),
    ('dispatch','recommended','배차 준비(권장)')])
def test_calendar_explanation_uses_existing_membership(reason,origin,expected):
    data=row(date_reasons=(reason,),dispatch_origin=origin)
    assert calendar_caption(data)==expected
    assert calendar_caption(row())==''


@pytest.mark.parametrize('count',[1,10,20])
@pytest.mark.parametrize('size',[(1120,820),(720,500),(640,480)])
def test_record_density_resize_controls_and_original_values(window,qapp,count,size):
    w=window.workspace;day=QDate(2034,6,1)
    saved=[save_with_synthetic_proofs(window.store,sample(i,day.toString('yyyy-MM-dd'))) for i in range(count)]
    before={r.id:asdict(window.store.get(r.id)) for r in saved}
    w.selected_id=saved[0].id;w.day.setDate(day);window.resize(*size);QTest.qWait(25)
    result=check_layout(window,qapp,count)
    assert result['count']==count
    if count>=10:assert w.daily_list.verticalScrollBar().maximum()>0
    for i in range(count):
        item=w.daily_list.item(i);data=item.data(Qt.ItemDataRole.UserRole+1)
        assert data['customer'] in item.toolTip()
        assert '하차일' in item.toolTip()
        assert w.daily_list.itemWidget(item) is None
    assert {r.id:asdict(window.store.get(r.id)) for r in saved}==before


def test_summary_refresh_after_checkbox_never_creates_tasks(window,qapp):
    w=window.workspace;day=w.day.date().toString('yyyy-MM-dd')
    record=Shipment(customer='가상',request_date=day,loading_date=day,loading_time='09:00',unloading_date='2034-06-02',arrival_request='오전 중')
    saved=window.store.save(synthetic_company(record));w.refresh();qapp.processEvents()
    assert '수량 확인 대기' in w.detail.priority_label.text()
    identity=saved.tasks[1].id
    QTest.mouseClick(w.detail.task_toggles[identity],Qt.MouseButton.LeftButton)
    after=window.store.get(saved.id)
    assert after.tasks[1].state=='done' and after.tasks[1].completed_at
    assert '수량 확인 대기' not in w.detail.priority_label.text()
    assert [task.id for task in after.tasks]==[task.id for task in saved.tasks]
    assert len(window.store.history(saved.id))==2


def test_receipt_day_can_show_far_delivery_without_changing_any_date(window,qapp):
    source=packet(['거래처: 가상','하차일: 2034-07-20','도착요청시간: 11:00'])
    record=intake(window.store,source);before=asdict(record)
    received=window.store.intake(record.id)['received_day'];w=window.workspace
    w.day.setDate(QDate.fromString(received,'yyyy-MM-dd'));w.refresh();qapp.processEvents()
    assert not w.rows and w.daily_list.count()==0 and w.current is None
    assert w.total_card.value.text()=='0'
    window.search_button.click()
    assert len(w.rows)==1 and w.current.id==record.id
    assert w.current.unloading_date=='2034-07-20'
    assert window.store.get(record.id).unloading_date=='2034-07-20' and asdict(window.store.get(record.id))==before


def test_marks_distinguish_real_missing_schedule_dispatch_and_closed_cases():
    assert work_signals(row(urgent=True,loading_date=''))==('★ 긴급','배차 확인 필요','일정 미확인')
    assert work_signals(row(status='completed',urgent=True,loading_date=''))==()
