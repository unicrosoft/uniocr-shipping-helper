"""3.14 contracts. Synthetic DBs only; no production paths or document files."""
from shipping_store import SCHEMA_VERSION
from qa_company import synthetic_company,selected_review
from copy import deepcopy
from dataclasses import asdict
import json
import sqlite3
import pytest
from PySide6.QtCore import Qt,QRect,QPoint
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QDialog
import shipping_store as storage
from shipping_store import ShippingStore,Shipment,Item,Task,ShippingError,LEGACY_DEFAULT_TASKS,DEFAULT_TASKS
from shipping_ui import ShipmentEditor,history_text
from test_app import qapp
from test_daily_intake import window


def legacy_file(path):
    store=ShippingStore(path)
    record=store.save(synthetic_company(Shipment(customer='가상 이전 출고',request_date='2026-11-07',
        special='상차 원문\n하차 원문',memo='이전 메모',items=[Item('원문 규격 포함 품명','2+3','박스')],
        tasks=[Task(t) for t in LEGACY_DEFAULT_TASKS]+[Task('사용자 추가 업무')])))
    record.tasks[2].state='done';record.tasks[4].state='na';record.tasks[6].excluded=True
    record=store.save(synthetic_company(record))
    before=asdict(record)
    store.connection.execute('ALTER TABLE items DROP COLUMN specification')
    store.connection.execute('ALTER TABLE items DROP COLUMN note')
    # Historical JSON has the original three item fields, exactly as 3.13 wrote it.
    for row in store.connection.execute('SELECT id,before_json,after_json FROM history').fetchall():
        values=[]
        for name in ('before_json','after_json'):
            raw=row[name]
            if raw:
                data=json.loads(raw)
                for item in data['items']:
                    item.pop('specification');item.pop('note')
                raw=json.dumps(data,ensure_ascii=False)
            values.append(raw)
        store.connection.execute('UPDATE history SET before_json=?,after_json=? WHERE id=?',(*values,row['id']))
    from visit_shipping import VISIT_COLUMNS
    store.connection.execute('DROP INDEX visit_day')
    for name in VISIT_COLUMNS:store.connection.execute('ALTER TABLE shipments DROP COLUMN '+name)
    from qa_company import remove_dispatch_profile_for_legacy
    remove_dispatch_profile_for_legacy(store.connection,before)
    store.connection.execute('PRAGMA user_version=1');store.connection.commit()
    history=store.history(record.id)
    store.close()
    return before,history


def test_v1_upgrade_backups_preserves_old_tasks_times_items_history_and_reopen(tmp_path):
    path=tmp_path/'previous.sqlite3';before,history=legacy_file(path)
    with sqlite3.connect(path) as original:original_dump=list(original.iterdump())
    from uni_data.api import MigrationRequired
    raw=path.read_bytes()
    with pytest.raises(MigrationRequired):ShippingStore(path)
    assert path.read_bytes()==raw
    with_db=ShippingStore(path,upgrade=True)
    backup=with_db.migration_backup
    try:
        assert backup and backup.is_file()
        with sqlite3.connect(backup) as old:
            assert old.execute('PRAGMA user_version').fetchone()[0]==1
            assert [c[1] for c in old.execute('PRAGMA table_info(items)')]==['shipment_id','position','name','quantity','unit']
            assert list(old.iterdump())==original_dump
        assert asdict(with_db.get(before['id']))==before
        assert with_db.history(before['id'])==history
        assert with_db.list()[0]['pending_count']==7
        assert with_db.connection.execute('PRAGMA user_version').fetchone()[0]==SCHEMA_VERSION
        new=with_db.save(synthetic_company(Shipment(customer='새 출고')))
        assert [t.title for t in new.tasks]==list(DEFAULT_TASKS) and len(new.tasks)==5
        assert len(with_db.get(before['id']).tasks)==10
    finally:with_db.close()
    reopened=ShippingStore(path)
    try:
        assert reopened.migration_backup is None
        assert asdict(reopened.get(before['id']))==before
        assert len(list(tmp_path.glob('before-proofs-v5-*.sqlite3')))==1
    finally:reopened.close()


@pytest.mark.parametrize('failure',['backup','second_column'])
def test_failed_upgrade_preserves_v1_and_never_exposes_partial_schema(tmp_path,monkeypatch,failure):
    path=tmp_path/'previous.sqlite3';before,history=legacy_file(path)
    if failure=='backup':
        def fail(*a):raise ShippingError('가상 백업 실패')
        monkeypatch.setattr(ShippingStore,'backup',fail)
    else:
        def fail(connection):
            connection.execute("ALTER TABLE items ADD COLUMN specification TEXT NOT NULL DEFAULT ''")
            raise sqlite3.OperationalError('synthetic failure')
        monkeypatch.setattr(storage,'_upgrade_item_columns',fail)
    with pytest.raises(ShippingError):ShippingStore(path,upgrade=True)
    with sqlite3.connect(path) as old:
        assert old.execute('PRAGMA user_version').fetchone()[0]==1
        assert len(old.execute('PRAGMA table_info(items)').fetchall())==5
        assert old.execute('SELECT count(*) FROM tasks').fetchone()[0]==10
        assert old.execute('SELECT count(*) FROM history').fetchone()[0]==len(history)
    assert not list(tmp_path.glob('*.partial'))


def test_legacy_restore_upgrades_temporary_copy_without_changing_source(tmp_path):
    path=tmp_path/'legacy.sqlite3';before,history=legacy_file(path);raw=path.read_bytes()
    store=ShippingStore(tmp_path/'current.sqlite3')
    current=store.save(synthetic_company(Shipment(customer='복구 전 데이터',items=[Item('새 품목','1','개','규격','비고')])))
    recovery=store.restore(path)
    try:
        assert path.read_bytes()==raw and asdict(store.get(before['id']))==before
        assert store.history(before['id'])==history
        assert store.connection.execute('PRAGMA user_version').fetchone()[0]==SCHEMA_VERSION
        recover=ShippingStore(recovery)
        try:assert asdict(recover.get(current.id))==asdict(current)
        finally:recover.close()
    finally:store.close()


def test_item_details_roundtrip_search_edit_reorder_delete_backup_conflict_and_failure(tmp_path):
    store=ShippingStore(tmp_path/'current.sqlite3')
    try:
        record=store.save(synthetic_company(Shipment(customer='가상 품목',items=[Item('원문명','2+3','박스','A/1000','수작업\n확인'),Item('두 번째','1','개')])))
        assert store.list(query='A/1000')[0]['id']==record.id
        assert store.list(query='수작업')[0]['id']==record.id
        stale=deepcopy(record)
        record.items.reverse();record.items[1].note='수정 비고';record=store.save(synthetic_company(record))
        with pytest.raises(ShippingError):store.save(synthetic_company(stale))
        backup=store.backup(tmp_path/'backup.sqlite3')
        record.items.pop();store.save(synthetic_company(record));store.restore(backup)
        restored=store.get(record.id)
        assert restored.items==record.items+[Item('원문명','2+3','박스','A/1000','수정 비고')]
        assert '수정 비고' in history_text(store.history(record.id))
        before=asdict(restored)
        store.connection.execute("CREATE TRIGGER fail_item BEFORE INSERT ON items BEGIN SELECT RAISE(ABORT,'synthetic'); END")
        restored.items[0].specification='저장 실패'
        with pytest.raises(ShippingError):store.save(synthetic_company(restored))
        assert asdict(store.get(record.id))==before
    finally:store.close()
    reopened=ShippingStore(store.path)
    try:assert asdict(reopened.get(record.id))==before
    finally:reopened.close()


@pytest.mark.parametrize('count',[1,10,20])
@pytest.mark.parametrize('size',[(1120,820),(720,500),(640,480)])
def test_information_first_layout_literal_details_and_independent_scroll(window,qapp,count,size):
    w=window.workspace;day=w.day.date().toString('yyyy-MM-dd')
    special='상차·하차 요청\n파렛트 조건 / 수작업 하차\n到着 <원문> & 샘플 준비\n2차 하차'
    for n in range(count):
        window.store.save(synthetic_company(Shipment(customer=f'가상 긴 거래처 {n} '+('이름 '*10),request_date=day,
            loading_date=day,loading_time='10:00',unloading_date=day,unloading_time='11:00',
            arrival_request='11:30까지',loading_place='가상 상차지',unloading_place='가상 하차지',transport='hired',driver='가상 기사',
            special=special,items=[Item('합성 품명','2+3','박스','1000개입','원문 비고')])))
    w.refresh();window.resize(*size);QTest.qWait(30)
    detail=w.detail;before=asdict(w.current)
    assert w.daily_list.count()==count and w.total_card.value.text()==str(count)
    assert detail.basic_info.isVisible() and detail.special_text.isVisible()
    assert not detail.items_section.toggle.isChecked()
    detail.items_section.open();qapp.processEvents()
    assert detail.item_table.isVisible()
    assert not detail.extra_section.toggle.isChecked()
    assert detail.basic_values['상차 예정'].text()==day+' · 10:00'
    assert detail.basic_values['하차 예정'].text()==day+' · 11:00'
    assert detail.basic_values['상차지'].text()=='가상 상차지' and detail.basic_values['하차지'].text()=='가상 하차지'
    assert detail.basic_values['기사'].text()=='가상 기사' and detail.basic_values['운송'].text()=='용차'
    assert detail.special_text.text()==special
    assert [detail.item_table.item(0,c).text() for c in range(5)]==['합성 품명','1000개입','2+3','박스','원문 비고']
    assert detail.layout.indexOf(detail.special_text)<detail.layout.indexOf(detail.basic_info)<detail.layout.indexOf(detail.items_section)<detail.layout.indexOf(detail.extra_section)
    assert w.workbench.work_card.isAncestorOf(detail.task_page)
    assert detail.horizontalScrollBar().maximum()==0 and detail.item_table.horizontalScrollBar().maximum()==0
    assert detail.item_table.verticalScrollBar().maximum()==0
    detail.ensureWidgetVisible(detail.special_text);qapp.processEvents()
    assert asdict(window.store.get(w.current.id))==before
    list_position=w.daily_list.verticalScrollBar().value()
    detail.verticalScrollBar().setValue(detail.verticalScrollBar().maximum())
    assert w.daily_list.verticalScrollBar().value()==list_position


def test_editor_item_details_save_reopen_and_checklist_preservation(window,qapp):
    w=window.workspace;day=w.day.date().toString('yyyy-MM-dd')
    old=window.store.save(synthetic_company(Shipment(customer='가상 기존',request_date=day,loading_date=day,tasks=[Task(t) for t in LEGACY_DEFAULT_TASKS])))
    old.tasks[6].state='done';old=window.store.save(synthetic_company(old));old_tasks=asdict(old)['tasks']
    editor=selected_review(ShipmentEditor(window.store,old,w))
    editor.add_item(Item('이름 그대로','720','박스','6.5온스','적재 확인'))
    editor.save()
    assert editor.result()==QDialog.DialogCode.Accepted
    saved=window.store.get(old.id)
    assert asdict(saved)['tasks']==old_tasks and saved.items[0].specification=='6.5온스'
    again=selected_review(ShipmentEditor(window.store,saved,w))
    assert again.items.columnCount()==5 and again.items.item(0,4).text()=='적재 확인'
    again.items.item(0,3).setText('수정 규격');again.save()
    w.refresh();assert w.detail.item_table.item(0,1).text()=='수정 규격'
    w.detail.show_section('tasks');QTest.qWait(20)
    task=old.tasks[0];QTest.mouseClick(w.detail.task_toggles[task.id],Qt.MouseButton.LeftButton)
    assert window.store.get(old.id).tasks[0].state=='done'
    assert window.store.get(old.id).tasks[6].completed_at==old.tasks[6].completed_at
    editor.deleteLater();again.deleteLater()


def test_empty_and_long_information_has_no_guesses_and_keeps_original_text(window,qapp):
    w=window.workspace;day=w.day.date().toString('yyyy-MM-dd')
    r=window.store.save(synthetic_company(Shipment(customer='가상',request_date=day,unloading_date=day)));w.refresh()
    assert w.detail.item_table is None and w.detail.special_text.text()=='특이사항 없음'
    assert w.detail.basic_values['상차 예정'].text()=='일정 미정'
    assert '기사' not in w.detail.basic_values
    r.special=('긴 원문 <b>그대로</b>\n'*100);r.items=[Item('긴 품목 '*12,'2','박스','긴 규격 '*12,'긴 비고 '*20) for _ in range(20)]
    window.store.save(synthetic_company(r));w.refresh();window.resize(640,480);QTest.qWait(40)
    assert w.detail.special_text.text()==r.special
    assert w.detail.item_table.rowCount()==20
    assert w.detail.item_table.verticalScrollBar().maximum()==0 and w.detail.horizontalScrollBar().maximum()==0
    assert w.workbench.work_card.isAncestorOf(w.detail.task_page)
    assert w.detail.layout.indexOf(w.detail.special_text)<w.detail.layout.indexOf(w.detail.items_section)


@pytest.mark.parametrize('width',[640,1120])
@pytest.mark.parametrize('customer',['테스트상사','긴 거래처명 '*12,'<b>원문 거래처</b>'])
def test_larger_detail_customer_keeps_plain_text_and_edit_control_reachable(window,qapp,width,customer):
    from PySide6.QtWidgets import QLabel
    w=window.workspace
    window.store.save(synthetic_company(Shipment(customer=customer,request_date=w.day.date().toString('yyyy-MM-dd'),loading_date=w.day.date().toString('yyyy-MM-dd'))))
    window.resize(width,700);window.show();w.refresh();QTest.qWait(40)
    title=w.detail.findChild(QLabel,'detailCustomer')
    assert title.text()==customer and title.textFormat()==Qt.TextFormat.PlainText
    assert title.font().pixelSize()==56 and not title.wordWrap()
    assert title.toolTip()==customer
    assert title.parentWidget().rect().contains(title.geometry())
    assert title.height()>=title.heightForWidth(title.width())
    assert title.parentWidget().geometry().bottom()<w.detail.basic_info.y()
    assert w.detail.horizontalScrollBar().maximum()==0
    assert w.edit_button.isVisible() and w.edit_button.geometry().right()<w.edit_button.parentWidget().width()


def test_multipage_ocr_items_reach_detail_and_edits_never_replace_original_archive(window,qapp):
    from test_request_document import packet
    from request_classification import classify
    from request_storage import RegistrationEvidence
    from request_review import RequestReview
    source=packet(['거래처: 가상 다중페이지','품목: 가상A 수량: 12 단위: 박스'],extra=(['품목: 가상B 수량: 3 단위: 개'],))
    draft=classify(source);saved=window.store.register_request(synthetic_company(draft.record),RegistrationEvidence(source,draft.evidence()),automatic=True)
    original=window.store.request_evidence(saved.id)
    window.reveal_intake(saved);qapp.processEvents()
    assert window.workspace.detail.item_table.rowCount()==2
    assert [(i.name,i.quantity,i.unit) for i in saved.items]==[('가상A','12','박스'),('가상B','3','개')]
    dialog=selected_review(RequestReview(window.store,source,window,record=saved,archive=original))
    try:
        assert dialog.items.columnCount()==5
        dialog.items.item(1,3).setText('검수 규격');dialog.items.item(1,4).setText('검수 비고')
        dialog.save()
        assert dialog.result()==QDialog.DialogCode.Accepted
        updated=window.store.get(saved.id)
        assert updated.items[1].specification=='검수 규격' and updated.items[1].note=='검수 비고'
        assert window.store.request_evidence(saved.id)==original and original['packet']==source
        window.workspace.refresh()
        assert window.workspace.detail.item_table.item(1,1).text()=='검수 규격'
        assert window.workspace.detail.item_table.item(1,4).text()=='검수 비고'
    finally:dialog.done(0);dialog.deleteLater()


def test_migration_notice_and_narrow_window_preserve_legacy_tasks(qapp,tmp_path):
    from request_verification import window_for,close
    before,history=legacy_file(tmp_path/'shipping.sqlite3')
    window=window_for(tmp_path,store=ShippingStore(tmp_path/'shipping.sqlite3',upgrade=True))
    try:
        window.show();window.resize(640,480);QTest.qWait(30)
        assert window.store.migration_backup and '이전 버전용 백업' in window.workspace.notice.text()
        assert window.width()==640 and window.height()==480
        assert asdict(window.store.get(before['id']))==before and window.store.history(before['id'])==history
        assert window.workspace.detail.horizontalScrollBar().maximum()==0
    finally:close(qapp,window)


@pytest.mark.parametrize('field',['name','quantity','unit','specification','note'])
def test_nontext_item_values_fail_before_changing_record(tmp_path,field):
    store=ShippingStore(tmp_path/'synthetic.sqlite3')
    try:
        record=store.save(synthetic_company(Shipment(customer='가상',items=[Item('보존','1','개','규격','비고')])))
        before=asdict(record);setattr(record.items[0],field,None)
        with pytest.raises(ShippingError,match='글자로 입력'):store.save(synthetic_company(record))
        assert asdict(store.get(record.id))==before and len(store.history(record.id))==1
    finally:store.close()
