"""Working copies never become business records without explicit normal save."""
from contextlib import closing
from dataclasses import asdict
import pytest
from PySide6.QtCore import QDate,QPoint,QRect
from PySide6.QtWidgets import QApplication,QWidget
from shipping_store import ShippingStore,Shipment,Item
from shipping_ui import ShipmentEditor
from kpp_movement_ui import MovementEditor
from work_journal.store import JournalStore,JournalError
from work_journal.page import TodoPane,EntriesPane
from work_calendar.store import CalendarStore
from work_calendar.page import CalendarPage
from work_calendar.editor import EventEditor
from uni_data.drafts import DraftStore,DraftError,draft_path


@pytest.fixture(scope='module')
def app():
    a=QApplication.instance() or QApplication([]);a.setQuitOnLastWindowClosed(False);return a


def dispose(app,*widgets):
    for w in widgets:w.hide();w.deleteLater()
    app.processEvents()


def test_partial_shipment_raw_values_reopen_and_explicit_save(app,tmp_path):
    path=tmp_path/'shipping.db'
    with closing(ShippingStore(path)) as s:
        d=ShipmentEditor(s,Shipment());assert not draft_path(path,'shipping').exists()
        d.memo.setPlainText('  합성 메모\n원문 <그대로>  ');d.add_item(Item('합성 컵','12?','박스','미확인'))
        d.loading.day.setDate(QDate(2027,2,3));d.loading.time_known.setChecked(True)
        expected=d.draft_session.capture();d.draft_session.save();assert d.draft_session.current
        assert not s.list() and not d.value().loading_date and not d.value().loading_time
        row=d.draft_session.current;dispose(app,d)
    with closing(ShippingStore(path)) as s:
        d=ShipmentEditor(s,Shipment());assert d.draft_session.choices()==[row]
        assert d.draft_session.apply(row)
        actual=d.draft_session.capture();expected['record']['id']=actual['record']['id']
        assert actual==expected and d.value().memo=='  합성 메모\n원문 <그대로>  '
        d.inputs['customer'].setText('합성 거래처');d.shipping_company.setCurrentIndex(d.shipping_company.findData('jiwoo'))
        d.save();assert d.saved and len(s.list())==1
        with closing(DraftStore(path,'shipping')) as drafts:assert drafts.get(row['id'])['state']=='applied'
        assert not d.draft_session.choices();key=d.saved.id;dispose(app,d)
    with closing(ShippingStore(path)) as s:
        r=s.get(key);assert r.items[0].quantity=='12?' and not r.loading_date


def test_kpp_partial_no_movement_and_owner_reopen(app,tmp_path):
    path=tmp_path/'shipping.db'
    with closing(ShippingStore(path)) as s:
        d=MovementEditor(s);d.quantity.setText('12?');d.memo.setPlainText('합성 파레트 · 미확정')
        value=d.draft_session.capture();d.draft_session.save();r=d.draft_session.current
        assert r and not s.movements.list();dispose(app,d)
    with closing(ShippingStore(path)) as s:
        d=MovementEditor(s);assert d.draft_session.apply(d.draft_session.choices()[0])
        assert d.draft_session.capture()==value
        assert not d.draft_session.begin() # Required normal validation still blocks.
        assert not s.movements.list();dispose(app,d)


def test_calendar_incomplete_color_repeat_reopen_then_normal_save(app,tmp_path):
    path=tmp_path/'calendar.db'
    with closing(CalendarStore(path)) as s:
        p=CalendarPage(s);d=EventEditor(s,'2026-11-30',p)
        d.details.setPlainText('합성 본문\n날짜는 사용자 선택');d.kind.setCurrentIndex(d.kind.findData('monthly'));d.colors.buttons['pink'].click()
        value=d.draft_session.capture();d.draft_session.save();r=d.draft_session.current
        assert r and not s.occurrences('2026-01-01','2027-12-31');dispose(app,d,p)
    with closing(CalendarStore(path)) as s:
        p=CalendarPage(s);d=EventEditor(s,'2026-11-24',p);assert d.draft_session.apply(r)
        # Step3: an incomplete form now offers explicit draft save, never a
        # normal event write. All stored values still have to round-trip.
        assert d.draft_session.capture()==value and d.save_button.isEnabled()
        assert d.save_button.property('uniSaveRoute')=='draft' and d.save_button.text()=='임시 저장'
        d.save();assert not d.saved and not s.occurrences('2026-01-01','2027-12-31')
        d.title.setText('합성 반복');d.save();assert d.saved
        rows=s.occurrences('2026-11-01','2027-02-28');assert len(rows)==4 and not any(x.done for x in rows)
        assert all(x.event.color_key=='pink' for x in rows);dispose(app,d,p)
    with closing(CalendarStore(path)) as s:assert len(s.occurrences('2026-11-01','2027-02-28'))==4


@pytest.mark.parametrize('kind',['todo','entry'])
def test_journal_separate_working_copy_and_posted_record(app,tmp_path,kind):
    path=tmp_path/'journal.db'
    def make(s):return TodoPane(s) if kind=='todo' else EntriesPane(s)
    with closing(JournalStore(path)) as s:
        p=make(s)
        if kind=='todo':p.new_text.setText('  합성 할 일  ')
        else:p.day.setDate(QDate(2026,10,20));p.body.setPlainText('  합성 기록\n본문 그대로  ')
        value=p.draft_session.capture();p.draft_session.save();r=p.draft_session.current
        assert r and not s.todos() and not s.entries('2026-10-20');dispose(app,p)
    with closing(JournalStore(path)) as s:
        p=make(s);assert p.draft_session.apply(p.draft_session.choices()[0]);assert p.draft_session.capture()==value
        if kind=='todo':p.add();assert s.todos()[0]['text']==value['text'] and not s.todos()[0]['done']
        else:assert p.save_button.isEnabled();p.save();assert s.entries('2026-10-20')[0]['text']==value['text']
        with closing(DraftStore(path,'journal')) as drafts:assert drafts.get(r['id'])['state']=='applied'
        dispose(app,p)


def test_changed_original_and_stale_draft_are_not_overwritten(app,tmp_path):
    with closing(JournalStore(tmp_path/'j.db')) as s:
        key=s.add_entry('2026-11-24','합성 원기록');p=EntriesPane(s);p.current_day='2026-11-24';p.rows={r['id']:r for r in s.entries(p.current_day)};p.load(key)
        p.body.setPlainText('합성 미완성 수정');p.draft_session.save();r=p.draft_session.current
        with closing(DraftStore(s.path,'journal')) as ds:ds.save('entry',{'text':'다른 창','day':p.current_day},basis=r['basis'],source_ref=key,identifier=r['id'],revision=r['revision'])
        with pytest.raises(DraftError):p.draft_session.apply(r)
        assert p.body.toPlainText()=='합성 미완성 수정'
        s.edit_entry(key,'다른 정상 수정')
        assert not p.draft_session.begin() and s.entries(p.current_day)[0]['text']=='다른 정상 수정'
        dispose(app,p)


def test_failed_normal_save_keeps_pending_and_blocks_blind_retry(app,tmp_path,monkeypatch):
    with closing(JournalStore(tmp_path/'j.db')) as s:
        p=TodoPane(s);p.new_text.setText('합성 할 일');p.draft_session.save();r=p.draft_session.current
        def fail(*a):raise JournalError('합성 저장 실패')
        monkeypatch.setattr(s,'add_todo',fail);p.add()
        assert p.new_text.text()=='합성 할 일' and not s.todos()
        with closing(DraftStore(s.path,'journal')) as ds:assert ds.get(r['id'])['state']=='pending'
        assert not p.draft_session.begin();dispose(app,p)


def test_todo_add_does_not_apply_unrelated_edit_draft(app,tmp_path):
    with closing(JournalStore(tmp_path/'j.db')) as s:
        key=s.add_todo('합성 기존');p=TodoPane(s);p.row_action(0,'edit');p.edit_text.setText('합성 수정');p.draft_session.save();r=p.draft_session.current
        p.new_text.setText('합성 별도 추가');p.add()
        with closing(DraftStore(s.path,'journal')) as ds:assert ds.get(r['id'])['state']=='draft'
        assert next(x for x in s.todos() if x['id']==key)['text']=='합성 기존';dispose(app,p)


def test_draft_save_never_launders_changed_original_basis(app,tmp_path):
    with closing(ShippingStore(tmp_path/'s.db')) as s:
        r=s.save(Shipment(customer='합성 원기록',shipping_company='jiwoo'));d=ShipmentEditor(s,r)
        d.memo.setPlainText('합성 편집');s.get(r.id)
        updated=s.get(r.id);updated.customer='다른 창 정상 수정';s.save(updated)
        d.draft_session.save();row=d.draft_session.current
        assert row and row['basis']['record']==asdict(r)
        assert not d.draft_session.begin() and s.get(r.id).customer=='다른 창 정상 수정'
        dispose(app,d)


def test_failed_draft_write_keeps_previous_copy_and_visible_input(app,tmp_path,monkeypatch):
    with closing(JournalStore(tmp_path/'j.db')) as s:
        p=TodoPane(s);p.new_text.setText('합성 이전');p.draft_session.save();row=p.draft_session.current
        p.new_text.setText('합성 현재 입력')
        def fail(*a,**kw):raise DraftError('합성 저장 실패')
        monkeypatch.setattr(DraftStore,'save',fail);p.draft_session.save()
        with closing(DraftStore(s.path,'journal')) as ds:assert ds.get(row['id'])==row
        assert p.new_text.text()=='합성 현재 입력' and '실패' in p.status.text();dispose(app,p)


def test_edited_record_draft_resumes_without_duplicating_original(app,tmp_path):
    with closing(JournalStore(tmp_path/'j.db')) as s:
        key=s.add_todo('합성 원래 할 일');p=TodoPane(s);p.row_action(0,'edit');p.edit_text.setText('합성 수정 중');p.draft_session.save();dispose(app,p)
        p=TodoPane(s);p.row_action(0,'edit');assert p.draft_session.apply(p.draft_session.choices()[0]);p.save()
        assert len(s.todos())==1 and s.todos()[0]['id']==key and s.todos()[0]['text']=='합성 수정 중';dispose(app,p)


def test_shipment_pending_calculation_and_visit_unknowns_roundtrip(app,tmp_path):
    with closing(ShippingStore(tmp_path/'s.db')) as s:
        d=ShipmentEditor(s,Shipment());d.shipment_type.setCurrentIndex(d.shipment_type.findData('visit'))
        d.add_item(Item('합성 컵','5','박스'));d.items.setCurrentCell(0,0)
        d.calculation_panel.unit_price.setText('123?');d.calculation_panel.note.setText('합성 미확정 단가')
        before=d.draft_session.capture();d.draft_session.save();row=d.draft_session.current;dispose(app,d)
        d=ShipmentEditor(s,Shipment());assert d.draft_session.apply(row)
        actual=d.draft_session.capture();before['record']['id']=actual['record']['id']
        assert actual==before and d.value().shipment_type=='visit' and not d.value().visit_date
        d.items.setCurrentCell(0,0);assert d.calculation_panel.unit_price.text()=='123?'
        assert not s.list();dispose(app,d)


def test_five_working_copies_load_in_separate_process(app,tmp_path):
    import os,sys,subprocess
    from pathlib import Path
    with closing(ShippingStore(tmp_path/'s.db')) as s:
        d=ShipmentEditor(s,Shipment());d.memo.setPlainText('synthetic shipment');d.draft_session.save();assert d.draft_session.current;dispose(app,d)
        d=MovementEditor(s);d.quantity.setText('12?');d.draft_session.save();assert d.draft_session.current;dispose(app,d)
    with closing(JournalStore(tmp_path/'j.db')) as s:
        p=TodoPane(s);p.new_text.setText('synthetic todo');p.draft_session.save();assert p.draft_session.current;dispose(app,p)
        p=EntriesPane(s);p.body.setPlainText('synthetic entry');p.draft_session.save();assert p.draft_session.current;dispose(app,p)
    with closing(CalendarStore(tmp_path/'c.db')) as s:
        host=CalendarPage(s);d=EventEditor(s,'2026-11-24',host);d.details.setPlainText('synthetic event');d.draft_session.save();assert d.draft_session.current;dispose(app,d,host)
    helper='''
import sys
from pathlib import Path
from PySide6.QtWidgets import QApplication
from shipping_store import ShippingStore,Shipment
from shipping_ui import ShipmentEditor
from kpp_movement_ui import MovementEditor
from work_journal.store import JournalStore
from work_journal.page import TodoPane,EntriesPane
from work_calendar.store import CalendarStore
from work_calendar.page import CalendarPage
from work_calendar.editor import EventEditor
root=Path(sys.argv[1]);a=QApplication([]);s=ShippingStore(root/'s.db');j=JournalStore(root/'j.db');c=CalendarStore(root/'c.db');host=CalendarPage(c)
forms=[ShipmentEditor(s,Shipment()),MovementEditor(s),TodoPane(j),EntriesPane(j),EventEditor(c,'2026-11-24',host)]
for f in forms:
    rows=f.draft_session.choices();assert len(rows)==1;assert f.draft_session.apply(rows[0])
assert forms[0].memo.toPlainText()=='synthetic shipment' and forms[1].quantity.text()=='12?'
assert forms[2].new_text.text()=='synthetic todo' and forms[3].body.toPlainText()=='synthetic entry' and forms[4].details.toPlainText()=='synthetic event'
assert not s.list() and not s.movements.list() and not j.todos() and not j.entries(forms[3].current_day) and not c.occurrences('2026-01-01','2027-12-31')
for f in forms:f.hide();f.deleteLater()
a.processEvents();s.close();j.close();c.close()
'''
    env={**os.environ,'PYTHONPATH':str(Path(__file__).resolve().parents[1]),'QT_QPA_PLATFORM':'offscreen','LOCALAPPDATA':str(tmp_path/'local'),'APPDATA':str(tmp_path/'roaming')}
    child=subprocess.run([sys.executable,'-c',helper,str(tmp_path)],env=env,timeout=40,capture_output=True)
    assert child.returncode==0,child.stderr.decode(errors='replace')


def test_bad_form_version_or_date_never_changes_current_input(app,tmp_path):
    from copy import deepcopy
    with closing(CalendarStore(tmp_path/'c.db')) as s:
        host=CalendarPage(s);d=EventEditor(s,'2026-11-24',host);d.details.setPlainText('합성 현재 입력');before=d.draft_session.capture()
        for fault in ('version','date'):
            payload={'form_version':99 if fault=='version' else 1,'values':deepcopy(before)}
            if fault=='date':payload['values']['event']['anchor']='not a date'
            with closing(DraftStore(s.path,'calendar')) as ds:row=ds.save('event',payload,basis={'record':None})
            with pytest.raises(DraftError):d.draft_session.apply(row)
            assert d.draft_session.capture()==before
        assert not s.occurrences('2026-01-01','2027-12-31');dispose(app,d,host)


def test_restore_recheck_cancel_preserves_both_input_and_copy(app,tmp_path,monkeypatch):
    from uni_data.drafts import mark_recheck
    with closing(JournalStore(tmp_path/'j.db')) as s:
        p=TodoPane(s);p.new_text.setText('합성 보관본');p.draft_session.save();key=p.draft_session.current['id']
        mark_recheck(draft_path(s.path,'journal'));row=p.draft_session.choices()[0];p.new_text.setText('합성 현재 입력')
        monkeypatch.setattr('reference_ui.confirm',lambda *a:False)
        assert not p.draft_session.apply(row) and p.new_text.text()=='합성 현재 입력'
        with closing(DraftStore(s.path,'journal')) as ds:assert ds.get(key)==row
        dispose(app,p)


def test_posted_record_survives_draft_result_failure_with_visible_ack(app,tmp_path,monkeypatch):
    from PySide6.QtCore import QTimer
    from uni_ui.design import Prompt
    transition=DraftStore.transition;seen=[]
    def fail_result(self,identifier,revision,state,**kw):
        if state=='applied':raise DraftError('synthetic result failure')
        return transition(self,identifier,revision,state,**kw)
    with closing(JournalStore(tmp_path/'j.db')) as s:
        p=TodoPane(s);p.new_text.setText('합성 정상 저장');p.draft_session.save();key=p.draft_session.current['id']
        monkeypatch.setattr(DraftStore,'transition',fail_result)
        timer=QTimer();timer.setInterval(10)
        def acknowledge():
            dialog=QApplication.activeModalWidget()
            if isinstance(dialog,Prompt):seen.append(dialog.windowTitle());dialog.buttons['close'].click();timer.stop()
        timer.timeout.connect(acknowledge);timer.start()
        watchdog=QTimer();watchdog.setSingleShot(True);watchdog.timeout.connect(lambda:QApplication.activeModalWidget().reject() if QApplication.activeModalWidget() else None);watchdog.start(3000)
        try:p.add()
        finally:timer.stop();watchdog.stop()
        assert seen and len(s.todos())==1
        with closing(DraftStore(s.path,'journal')) as ds:row=ds.get(key);assert row['state']=='pending'
        with pytest.raises(DraftError):p.draft_session.apply(row)
        dispose(app,p)


def test_real_menu_save_load_and_cancel_keep_working_input(app,tmp_path):
    from PySide6.QtCore import QTimer,Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QDialogButtonBox
    from uni_ui.design import Prompt,apply_design
    def menu_action(p,index,*,cancel=False):
        b=p.draft_session.button;seen=[];clicked=[];timer=QTimer();timer.setInterval(10);modal_timer=QTimer();modal_timer.setInterval(10)
        def tick():
            popup=b.menu()
            if popup.isVisible() and not clicked:
                clicked.append(True);timer.stop();QTest.mouseClick(popup,Qt.MouseButton.LeftButton,pos=popup.actionGeometry(popup.actions()[index]).center())
        def modal_tick():
            modal=QApplication.activeModalWidget()
            if modal is not None and modal.windowTitle()=='임시 작성 불러오기':
                seen.append('load');QTest.mouseClick(modal.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Open),Qt.MouseButton.LeftButton)
            elif isinstance(modal,Prompt):
                seen.append('protect');QTest.mouseClick(modal.buttons['cancel'],Qt.MouseButton.LeftButton)
        timer.timeout.connect(tick);timer.start();modal_timer.timeout.connect(modal_tick);modal_timer.start();watch=QTimer();watch.setSingleShot(True)
        def expired():
            b.menu().close();d=QApplication.activeModalWidget()
            if d:d.reject()
        watch.timeout.connect(expired);watch.start(3000)
        try:QTest.mouseClick(b,Qt.MouseButton.LeftButton);QTest.qWait(40)
        finally:timer.stop();modal_timer.stop();watch.stop()
        assert clicked
        if index==1:assert seen==(['protect'] if cancel else ['load'])
    with closing(JournalStore(tmp_path/'j.db')) as s:
        p=TodoPane(s);apply_design(p);p.show();p.new_text.setText('합성 메뉴에서 저장');app.processEvents();menu_action(p,0)
        assert p.draft_session.current and not s.todos();dispose(app,p)
        p=TodoPane(s);apply_design(p);p.show();app.processEvents();menu_action(p,1)
        assert p.new_text.text()=='합성 메뉴에서 저장'
        p.new_text.setText('합성 보호할 수정');menu_action(p,1,cancel=True)
        assert p.new_text.text()=='합성 보호할 수정' and not s.todos()
        QTest.mouseClick(p.add_button,Qt.MouseButton.LeftButton)
        assert s.todos()[0]['text']=='합성 보호할 수정' and not s.todos()[0]['done'];dispose(app,p)


@pytest.mark.parametrize('kind',['shipment','kpp','event','todo','entry'])
def test_working_copy_button_reachable_in_small_native_window(app,tmp_path,kind):
    if kind in ('shipment','kpp'):
        store=ShippingStore(tmp_path/'s.db');p=ShipmentEditor(store,Shipment()) if kind=='shipment' else MovementEditor(store)
    elif kind=='event':
        store=CalendarStore(tmp_path/'c.db');host=CalendarPage(store);host.apply_common_design();p=EventEditor(store,'2026-11-24',host)
    else:
        from work_journal.page import JournalPage
        from work_journal.design import apply_journal_design
        store=JournalStore(tmp_path/'j.db');p=JournalPage(store);apply_journal_design(p);p.tabs.setCurrentIndex(0 if kind=='todo' else 1)
    try:
        from uni_ui.design import apply_design
        if kind in ('shipment','kpp'):apply_design(p)
        area=p.screen().availableGeometry();p.resize(min(760,area.width()-48),min(650,area.height()-80));p.move(area.topLeft()+QPoint(16,16));p.show();app.processEvents()
        b=(p.todo if kind=='todo' else p.entries if kind=='entry' else p).draft_session.button
        assert b.isVisible() and p.rect().contains(QRect(b.mapTo(p,QPoint()),b.size()))
        if app.platformName()=='windows':assert area.contains(p.frameGeometry())
        assert p.grab().save(str(tmp_path/(kind+'-draft.png')))
    finally:
        dispose(app,p)
        if kind=='event':dispose(app,host)
        store.close()
