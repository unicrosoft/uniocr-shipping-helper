from qa_company import synthetic_company
from dataclasses import asdict
from PySide6.QtCore import QDate
from shipping_store import Shipment
from shipping_sort_settings import SortSettings
from hotkey_settings import SettingsError
from test_daily_intake import window
from test_app import qapp


DAY='2026-11-10'


def fixture_records(window):
    store=window.store
    records=[store.save(synthetic_company(Shipment(customer='합성 다른 일정',request_date=DAY,loading_date='2026-11-13',loading_time='09:00',urgent=True))),
        store.save(synthetic_company(Shipment(customer='합성 오전미정',unloading_date='2026-11-11',arrival_request='오전 중'))),
        store.save(synthetic_company(Shipment(customer='합성 익일9시',unloading_date='2026-11-11',arrival_request='09:00까지'))),
        store.save(synthetic_company(Shipment(customer='합성 오늘11시',unloading_date=DAY,arrival_request='11시 도착',urgent=True))),
        store.save(synthetic_company(Shipment(customer='합성 오늘9시',unloading_date=DAY,arrival_request='09:00'))),
        store.save(synthetic_company(Shipment(customer='합성 방문',shipment_type='visit',visit_date=DAY,visit_start='08:00')))]
    return records


def test_daily_order_filter_selection_and_readonly_sort_switch(window,qapp):
    records=fixture_records(window);w=window.workspace;w.day.setDate(QDate.fromString(DAY,'yyyy-MM-dd'));w.refresh()
    expected=[records[i].id for i in (5,3,4)]
    assert [r['id'] for r in w.rows]==expected
    assert not {records[i].id for i in (0,1,2)}&{r['id'] for r in w.rows}
    for index,r in enumerate(w.rows):assert r['priority_reason'] and r['priority_reason'] in w.daily_list.item(index).toolTip()
    w.daily_list.setCurrentRow(2);selected=w.current.id
    before={r.id:asdict(window.store.get(r.id)) for r in records};dump='\n'.join(window.store.connection.iterdump())
    w.set_list_sort('registered')
    assert [r['id'] for r in w.rows]==[records[i].id for i in (3,4,5)] and w.current.id==selected
    assert SortSettings(window.settings_store.path).load()==('registered','')
    w.set_list_sort('arrival')
    assert w.current.id==selected and w.rows[0]['id']==records[-1].id
    w.set_list_sort('priority');w.preparation_only.setChecked(True)
    assert {r['id'] for r in w.rows}=={records[1].id,records[2].id}
    assert int(w.total_card.value.text())==2
    assert {r.id:asdict(window.store.get(r.id)) for r in records}==before
    assert '\n'.join(window.store.connection.iterdump())==dump
    window.show_search();w.search.setText('합성');w.refresh_search()
    assert len(w.rows)==len(records) and not any('priority_label' in row for row in w.rows)


def test_dispatch_checkbox_refreshes_membership_and_keeps_history(window,qapp):
    r=window.store.save(synthetic_company(Shipment(customer='합성 익일 오전',unloading_date='2026-11-11',arrival_request='오전 중')))
    w=window.workspace;w.day.setDate(QDate.fromString(DAY,'yyyy-MM-dd'));w.set_dashboard_filter('dispatch')
    assert len(w.rows)==1 and w.rows[0]['priority_label']=='오늘 배차 필요'
    task=next(t for t in w.current.tasks if t.title=='배차 접수')
    w.change_task(task.id,'done');qapp.processEvents()
    assert not w.rows and '삭제하지 않았으며' in w.notice.text()
    changed=window.store.get(r.id)
    assert changed.unloading_date=='2026-11-11' and changed.arrival_request=='오전 중'
    assert next(t for t in changed.tasks if t.id==task.id).completed_at and len(window.store.history(r.id))==2
    w.set_dashboard_filter('all');w.day.setDate(QDate(2026,11,11));assert w.current.id==r.id and w.rows[0]['priority_label']=='배차 접수 완료'


def test_failed_sort_save_keeps_display_selection_and_saved_setting(window,qapp,monkeypatch):
    fixture_records(window);w=window.workspace;w.day.setDate(QDate.fromString(DAY,'yyyy-MM-dd'));w.refresh()
    before=[r['id'] for r in w.rows];selected=w.current.id
    def fail(mode):raise SettingsError('합성 설정 저장 실패')
    monkeypatch.setattr(w.sort_settings,'save',fail);w.set_list_sort('arrival')
    assert w.sort_mode=='priority' and [r['id'] for r in w.rows]==before and w.current.id==selected
    assert '합성 설정 저장 실패' in w.notice.text() and w.sort_actions['priority'].isChecked()
