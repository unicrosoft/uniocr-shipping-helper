"""Visit pickup contracts using synthetic documents and isolated databases only."""
from qa_company import synthetic_company,selected_review
from copy import deepcopy
from dataclasses import asdict
import json,sqlite3
from contextlib import closing
import pytest
from PySide6.QtCore import Qt,QDate,QTimer
from PySide6.QtWidgets import QApplication,QMessageBox
from shipping_store import ShippingStore,Shipment,ShippingError,Item,DEFAULT_TASKS
from shipping_summary import missing_information,priority_work,card_arrival
from request_classification import classify
from request_split import registration_evidence
from request_review import RequestReview
from shipping_ui import ShipmentEditor
from test_request_document import packet
from test_daily_intake import window
from test_app import qapp,pump

TEXT='두레로에서 11/10(화) 오후 1시~2시 사이 방문출고 입니다. 거래명세서 첨부'

def visit_packet(text=TEXT,year='요청일: 2026-11-06'):
    return packet(['출고요청',year,'거래처: 가상 방문상사','품목: 합성 컵 수량: 144 단위: 박스','특이사항: '+text])

def dispatch(record):return next(t for t in record.tasks if t.title=='배차 접수')

def test_visit_classification_preserves_full_text_positions_items_and_general_schedules():
    source=visit_packet();before=deepcopy(source);d=classify(source);r=d.record
    assert (r.shipment_type,r.visit_date,r.visit_start,r.visit_end,r.visit_place)==('visit','2026-11-10','13:00','14:00','두레로')
    assert r.special==TEXT and source==before
    assert r.loading_date==r.unloading_date==r.loading_place=='' and r.transport=='unknown'
    assert [(i.name,i.quantity,i.unit) for i in r.items]==[('합성 컵','144','박스')]
    assert all(c.words and c.raw_line for key in ('shipment_type','visit_date','visit_start','visit_end','visit_place') for c in d.candidates[key])
    assert not missing_information(r) and not any(w.startswith(('loading_date:','transport:')) for w in d.warnings)

@pytest.mark.parametrize('text',[
    '방문출고 아님. 11/10 오후 1시', '11/10 오후 1시 방문출고 가능 여부 확인',
    '방문출고 또는 용차 검토', '방문출고 관련 문의', '예시: 11/10 오후 1시 방문 수령',
    '11/10 오후 1시 방문 수령하지 않습니다',
])
def test_uncertain_negated_or_example_is_candidate_only(text):
    d=classify(visit_packet(text));assert d.record.shipment_type=='general'
    assert d.candidates['shipment_type'] and d.record.visit_date==''

@pytest.mark.parametrize('phrase',['방문출고','방문 출고','방문 수령','직접 방문하여 수령'])
def test_explicit_supported_phrases(phrase):
    assert classify(visit_packet(TEXT.replace('방문출고',phrase))).record.shipment_type=='visit'

@pytest.mark.parametrize('year,text,day,start,end',[
    ('',TEXT,'2026-11-10','13:00','14:00'),
    ('요청일: 2026-11-06',TEXT.replace('(화)','(수)'),'','13:00','14:00'),
    ('요청일: 2026-11-06',TEXT.replace('오후 1시~2시','1시~2시'),'2026-11-10','',''),
    ('요청일: 2026-11-06',TEXT.replace('1시~2시','2시~1시'),'2026-11-10','',''),
    ('요청일: 2026-11-06',TEXT.replace('1시~2시','1시~25시'),'2026-11-10','',''),
    ('요청일: 2026-11-06',TEXT.replace('11/10(화)','11/31'),'','13:00','14:00'),
    ('요청일: 2026-11-06',TEXT.replace('11/10(화)','11/1이(화)'),'','13:00','14:00'),
])
def test_ambiguous_year_weekday_time_and_invalid_range_never_guessed(year,text,day,start,end):
    r=classify(visit_packet(text,year)).record
    assert (r.visit_date,r.visit_start,r.visit_end)==(day,start,end)
    assert r.special==text

def test_conflicting_schedules_do_not_choose_first_value():
    p=packet(['요청일: 2026-11-06','특이사항: '+TEXT, '두레로에서 11/11 오후 1시~2시 방문출고 입니다.'])
    r=classify(p).record;assert r.shipment_type=='visit' and r.visit_date==''

@pytest.mark.parametrize('state',['pending','done','na'])
def test_type_transition_restores_exact_task_state_time_and_history(tmp_path,state):
    path=tmp_path/'synthetic.sqlite3';store=ShippingStore(path)
    r=store.save(synthetic_company(Shipment(customer='가상',transport='hired',loading_date='2026-11-11',loading_time='09:00')))
    dispatch(r).state=state;r=store.save(synthetic_company(r));old=asdict(r);history=store.history(r.id)
    r.shipment_type='visit';r.visit_date='2026-11-10';r.visit_start='13:00';r.visit_end='14:00';r.visit_place='가상 창고'
    r=store.save(synthetic_company(r));assert dispatch(r).state=='na' and dispatch(r).completed_at==''
    assert r.transport=='hired' and r.loading_date==old['loading_date'] and r.loading_time==old['loading_time']
    r.memo='방문 메모';r=store.save(synthetic_company(r));store.close();store=ShippingStore(path);r=store.get(r.id)
    assert dispatch(r).state=='na';r.shipment_type='general';r=store.save(synthetic_company(r))
    previous=next(t for t in old['tasks'] if t['title']=='배차 접수')
    assert (dispatch(r).state,dispatch(r).completed_at)==(previous['state'],previous['completed_at'])
    assert store.history(r.id)[-len(history):]==history
    store.close()

def test_born_visit_na_counts_calendar_dedup_search_trash_restore_and_no_dispatch(tmp_path):
    store=ShippingStore(tmp_path/'synthetic.sqlite3');r=store.save(synthetic_company(Shipment(customer='가상',shipment_type='visit',visit_date='2026-11-10',visit_start='13:00',visit_end='14:00',request_date='2026-11-10')))
    assert [t.title for t in r.tasks]==list(DEFAULT_TASKS) and dispatch(r).state=='na'
    rows=store.list(on_date='2026-11-10');assert len(rows)==1 and rows[0]['pending_count']==4
    assert set(rows[0]['date_reasons'])=={'request','visit'} and not rows[0]['dispatch_on_date']
    assert len(store.list(query='방문출고'))==1 and '방문' in card_arrival(rows[0])
    assert not missing_information(rows[0]) and not any('상차' in x or '배차' in x for x in priority_work(rows[0]))
    with pytest.raises(ShippingError):store.save_dispatch_plan(r.id,'2026-11-09','16:00',shipment_version=r.version)
    store.set_trashed(r.id,r.version,True);assert not store.list(on_date='2026-11-10')
    store.set_trashed(r.id,store.get(r.id).version,False);assert len(store.list(on_date='2026-11-10'))==1
    r=store.get(r.id);r.shipment_type='general';r=store.save(synthetic_company(r));assert dispatch(r).state=='pending'
    assert r.visit_date=='2026-11-10';store.close()

@pytest.mark.parametrize('values',[{'visit_date':'2026-02-30'},{'visit_start':'25:00'},{'visit_start':'14:00','visit_end':'13:00'},{'shipment_type':'other'}])
def test_invalid_values_do_not_write_or_mutate_editor(tmp_path,values):
    store=ShippingStore(tmp_path/'synthetic.sqlite3');r=store.save(synthetic_company(Shipment(customer='가상')));original=asdict(r);history=store.history(r.id)
    for k,v in values.items():setattr(r,k,v)
    before=asdict(r)
    with pytest.raises(ShippingError):store.save(synthetic_company(r))
    assert asdict(r)==before and asdict(store.get(r.id))==original and store.history(r.id)==history;store.close()

def test_review_manual_fields_auto_intake_source_preservation_and_type_switch(qapp,window):
    win=window;p=visit_packet();d=classify(p)
    r=win.store.register_request(synthetic_company(d.record),registration_evidence(p,d),automatic=True)
    w=win.workspace;w.day.setDate(QDate(2026,11,10));w.refresh();assert w.daily_list.count()==1
    assert w.detail.basic_values['방문 장소'].text()=='두레로' and '0/4' in w.detail.task_progress.text()
    assert not w.detail.task_toggles[dispatch(r).id].isEnabled()
    review=selected_review(RequestReview(win.store,p,win,record=r,archive=win.store.request_evidence(r.id)));review.show();qapp.processEvents()
    assert review.shipment_type.currentData()=='visit' and review.visit_start.value()=='13:00'
    review.apply_value('visit_place','가상 수정 장소');review.apply_value('visit_end','오후 3시');review.save()
    saved=win.store.get(r.id);assert saved.visit_place=='가상 수정 장소' and saved.visit_end=='15:00'
    assert saved.special==TEXT and win.store.request_evidence(r.id)['packet']==p
    assert win.store.intake(r.id)['state']=='reviewed'
    review.deleteLater();qapp.processEvents()

def test_processed_dispatch_confirmation_cancel_then_accept_preserves_time(qapp,tmp_path):
    store=ShippingStore(tmp_path/'synthetic.sqlite3');r=store.save(synthetic_company(Shipment(customer='가상')));dispatch(r).state='done';r=store.save(synthetic_company(r));before=asdict(r)
    dialog=selected_review(ShipmentEditor(store,r));dialog.show();dialog.shipment_type.setCurrentIndex(dialog.shipment_type.findData('visit'))
    def choose(yes):
        box=QApplication.activeModalWidget();assert isinstance(box,QMessageBox)
        button=next(b for b in box.buttons() if ('방문출고로 변경' in b.text())==yes);button.click()
    QTimer.singleShot(30,lambda:choose(False));dialog.save()
    assert asdict(store.get(r.id))==before and dialog.saved is None
    QTimer.singleShot(30,lambda:choose(True));dialog.save();saved=store.get(r.id)
    assert saved.shipment_type=='visit' and dispatch(saved).state=='na'
    saved.shipment_type='general';saved=store.save(synthetic_company(saved));assert dispatch(saved).completed_at==dispatch(r).completed_at
    dialog.deleteLater();store.close();qapp.processEvents()

def test_refill_never_overwrites_manual_general_type_in_a_new_review(qapp,window):
    review=selected_review(RequestReview(window.store,visit_packet(),window));review.show();qapp.processEvents()
    assert review.shipment_type.currentData()=='visit'
    review.shipment_type.setCurrentIndex(review.shipment_type.findData('general'))
    review.inputs['visit_place'].setText('직접 수정 장소')
    review.fill_empty_fields()
    assert review.value().shipment_type=='general' and review.value().visit_place=='직접 수정 장소'
    assert not window.store.list()
    review.done(0);review.deleteLater();qapp.processEvents()

def legacy_v2(path):
    from visit_shipping import VISIT_COLUMNS
    store=ShippingStore(path);r=store.save(synthetic_company(Shipment(customer='이전 합성 출고',items=[Item('컵','144','박스','규격','비고')])))
    dispatch(r).state='done';r=store.save(synthetic_company(r));before=asdict(r);history=store.history(r.id)
    store.connection.execute('DROP INDEX visit_day')
    for name in VISIT_COLUMNS:store.connection.execute('ALTER TABLE shipments DROP COLUMN '+name)
    from qa_company import remove_dispatch_profile_for_legacy
    remove_dispatch_profile_for_legacy(store.connection,before);history=store.history(r.id)
    store.connection.execute('PRAGMA user_version=2');store.connection.commit();store.close()
    return before,history

def test_abandon_editor_during_type_confirmation_closes_child_without_saving(qapp,tmp_path):
    store=ShippingStore(tmp_path/'synthetic.sqlite3');r=store.save(synthetic_company(Shipment(customer='가상')));dispatch(r).state='done';r=store.save(synthetic_company(r))
    history=store.history(r.id);editor=selected_review(ShipmentEditor(store,r));editor.show()
    editor.shipment_type.setCurrentIndex(editor.shipment_type.findData('visit'));closed=[]
    def cancel_first():
        box=QApplication.activeModalWidget();next(b for b in box.buttons() if b.text()=='취소').click()
    QTimer.singleShot(20,cancel_first);editor.save()
    def abandon():
        def discard():
            box=QApplication.activeModalWidget();box.button(QMessageBox.StandardButton.Discard).click()
        QTimer.singleShot(20,discard);editor.reject()
        boxes=[b for b in editor.findChildren(QMessageBox) if b.objectName()=='visitTypeConfirmation' and b.isVisible()]
        closed.append(not boxes)
        for box in boxes:box.reject()  # Bound a regression instead of hanging the suite.
    QTimer.singleShot(20,abandon);editor.save()
    assert closed==[True] and editor.saved is None and not editor.isVisible()
    assert store.get(r.id)==r and store.history(r.id)==history
    editor.deleteLater();store.close();qapp.processEvents()

def test_v2_upgrade_verified_backup_history_reopen_and_legacy_restore(tmp_path):
    path=tmp_path/'old.sqlite3';before,history=legacy_v2(path)
    with closing(sqlite3.connect(path)) as db:original=list(db.iterdump())
    store=ShippingStore(path,upgrade=True);backup=store.migration_backup
    with closing(sqlite3.connect(backup)) as db:assert list(db.iterdump())==original and db.execute('PRAGMA user_version').fetchone()[0]==2
    assert asdict(store.get(before['id']))==before and store.history(before['id'])==history
    r=store.save(synthetic_company(Shipment(customer='이전 형식에서 새 출고',shipment_type='visit',visit_date='2026-11-10')))
    assert store.get(r.id).customer==r.customer  # ALTER column order differs from a fresh DB.
    store.close();store=ShippingStore(path);assert store.migration_backup is None
    raw=backup.read_bytes();recovery=store.restore(backup)
    assert recovery.exists() and backup.read_bytes()==raw and asdict(store.get(before['id']))==before
    assert store.history(before['id'])==history;store.close()

@pytest.mark.parametrize('failure',['backup','column'])
def test_failed_v2_migration_leaves_old_database_intact(tmp_path,monkeypatch,failure):
    import shipping_store
    path=tmp_path/'old.sqlite3';legacy_v2(path)
    with sqlite3.connect(path) as db:before=list(db.iterdump())
    def fail(*args):
        if failure=='column':args[0].execute("ALTER TABLE shipments ADD COLUMN shipment_type TEXT NOT NULL DEFAULT 'general'")
        raise ShippingError('합성 실패')
    monkeypatch.setattr(ShippingStore,'backup',fail) if failure=='backup' else monkeypatch.setattr(shipping_store,'_upgrade_visit_columns',fail)
    with pytest.raises(ShippingError):ShippingStore(path,upgrade=True)
    with sqlite3.connect(path) as db:assert list(db.iterdump())==before

def test_visit_removes_only_calendar_dispatch_membership_preserving_manual_plan(tmp_path):
    from dispatch_plan import suggest
    store=ShippingStore(tmp_path/'synthetic.sqlite3');r=store.save(synthetic_company(Shipment(customer='가상',loading_date='2026-11-11',loading_time='09:00')))
    plan=store.save_dispatch_plan(r.id,'2026-11-09','16:00',shipment_version=r.version)
    history=store.dispatch_history(r.id);r.shipment_type='visit';r.visit_date='2026-11-10';r=store.save(synthetic_company(r))
    assert not store.list(on_date='2026-11-09') and suggest(r).day==''
    assert store.dispatch_plan(r.id)==plan and store.dispatch_history(r.id)==history
    r.shipment_type='general';store.save(synthetic_company(r));assert len(store.list(on_date='2026-11-09'))==1;store.close()
