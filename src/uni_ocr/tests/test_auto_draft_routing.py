"""Click routing uses presence, retaining the original validation and history."""
from contextlib import closing
from dataclasses import asdict
from copy import deepcopy
import pytest
from PySide6.QtCore import QDate,QTime,Qt,QPoint,QRect
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
from shipping_store import ShippingStore,Shipment,Item
from shipping_ui import ShipmentEditor
from kpp_movement_ui import MovementEditor
from work_calendar.store import CalendarStore
from work_calendar.page import CalendarPage
from work_calendar.editor import EventEditor
from work_journal.store import JournalStore
from work_journal.page import TodoPane,EntriesPane
from uni_data.drafts import DraftStore,DraftError,draft_path


@pytest.fixture(scope='module')
def app():
    app=QApplication.instance() or QApplication([]);app.setQuitOnLastWindowClosed(False);return app


def release(app,*widgets):
    for w in widgets:w.hide();w.deleteLater()
    app.processEvents()


def select_company(d):d.shipping_company.setCurrentIndex(d.shipping_company.findData('jiwoo'))


def test_shipment_incomplete_click_then_complete_is_explicit_and_reopens(app,tmp_path):
    path=tmp_path/'s.db'
    with closing(ShippingStore(path)) as s:
        d=ShipmentEditor(s,Shipment());assert d.save_button.text()=='임시 저장' and not d.save_button.isEnabled()
        d.show();app.processEvents()
        before=s.connection.serialize();d.memo.setPlainText('  합성 미정 원문\n유지  ')
        assert d.save_button.isEnabled() and not draft_path(s.path,'shipping').exists()
        QTest.mouseClick(d.save_button,Qt.MouseButton.LeftButton)
        row=deepcopy(d.draft_session.current);assert row and not d.saved and s.connection.serialize()==before
        d.inputs['customer'].setText('합성 거래처');select_company(d)
        assert d.save_button.text()=='저장' and not d.value().loading_date and not s.list()
        with closing(DraftStore(s.path,'shipping')) as ds:assert ds.get(row['id'])==row # typing never auto-saves
        d.save();key=d.saved.id;assert len(s.list())==1
        with closing(DraftStore(s.path,'shipping')) as ds:assert ds.get(row['id'])['state']=='applied'
        release(app,d)
    with closing(ShippingStore(path)) as s:assert s.get(key).memo=='  합성 미정 원문\n유지  '


@pytest.mark.parametrize('field',['company','customer','cancel','item','task'])
def test_existing_required_presence_only_selects_draft(app,tmp_path,field):
    with closing(ShippingStore(tmp_path/'s.db')) as s:
        d=ShipmentEditor(s,Shipment(customer='합성'));select_company(d)
        if field=='company':d.shipping_company.setCurrentIndex(d.shipping_company.findData(''))
        elif field=='customer':d.inputs['customer'].clear()
        elif field=='cancel':d.status.setCurrentIndex(d.status.findData('cancelled'))
        elif field=='item':d.add_item(Item())
        else:d.tasks.item(0,0).setText(' ')
        assert d.save_button.property('uniSaveRoute')=='draft'
        d.save();assert d.draft_session.current and not s.list()
        release(app,d)


def test_existing_shipment_partial_edit_does_not_replace_posted_values(app,tmp_path):
    with closing(ShippingStore(tmp_path/'s.db')) as s:
        record=s.save(Shipment(customer='합성 기존',shipping_company='jiwoo'));before=s.connection.serialize()
        d=ShipmentEditor(s,record);d.inputs['customer'].clear();d.save()
        row=d.draft_session.current;assert row and s.connection.serialize()==before and not d.saved
        release(app,d);d=ShipmentEditor(s,s.get(record.id));assert d.draft_session.apply(row)
        d.inputs['customer'].setText('합성 보완');d.save()
        assert d.saved.id==record.id and d.saved.version==record.version+1 and len(s.list())==1;release(app,d)


def test_all_present_bad_visit_times_remain_normal_validation_error(app,tmp_path):
    with closing(ShippingStore(tmp_path/'s.db')) as s:
        d=ShipmentEditor(s,Shipment(customer='합성'));select_company(d)
        d.shipment_type.setCurrentIndex(d.shipment_type.findData('visit'))
        d.visit_start.known.setChecked(True);d.visit_end.known.setChecked(True)
        d.visit_start.time.setTime(QTime(17,0))
        assert d.save_button.property('uniSaveRoute')=='ready'
        d.save();assert not d.saved and not s.list() and not draft_path(s.path,'shipping').exists()
        assert d.error.text();release(app,d)


def fill_kpp(d,c,p):
    for control,value in [(d.company,'jiwoo'),(d.customer,c['id']),(d.place,p['id'])]:control.setCurrentIndex(control.findData(value))
    d.pallet_kind.setText('KPP');d.size.setText('1100');d.quantity.setText('3')


def test_kpp_draft_bypasses_no_confirmation_and_ready_keeps_confirmation(app,tmp_path,monkeypatch):
    from test_pallet_ui import seed
    called=[];monkeypatch.setattr('kpp_movement_ui.confirm',lambda *args:called.append(args) or False)
    with closing(ShippingStore(tmp_path/'s.db')) as s:
        c,p=seed(s);d=MovementEditor(s);d.memo.setPlainText('합성 미완성');before=s.connection.serialize()
        d.save();assert d.draft_session.current and not called and s.connection.serialize()==before
        fill_kpp(d,c,p);assert d.save_button.property('uniSaveRoute')=='ready';d.save()
        assert called and not d.saved and not s.movements.list()
        d.quantity.setText('abc');called.clear();d.save()
        assert d.save_button.property('uniSaveRoute')=='ready' and not called and not s.movements.list()
        assert d.quantity.text()=='abc';release(app,d)


def test_kpp_correction_missing_reason_preserves_original_and_then_uses_one_id(app,tmp_path,monkeypatch):
    from test_pallet_ui import seed
    monkeypatch.setattr('kpp_movement_ui.confirm',lambda *args:True)
    with closing(ShippingStore(tmp_path/'s.db')) as s:
        c,p=seed(s);d=MovementEditor(s);fill_kpp(d,c,p);d.save();r=d.saved;release(app,d)
        d=MovementEditor(s,record=r);d.memo.setPlainText('합성 정정');d.save();row=d.draft_session.current
        assert row and s.movements.get(r['id'])==r
        d.why.setText('합성 확인');assert d.save_button.property('uniSaveRoute')=='ready';d.save()
        assert d.saved['id']==r['id'] and d.saved['revision']==2 and len(s.movements.list())==1
        release(app,d)


def test_calendar_missing_title_uses_draft_then_existing_color_repeat_store(app,tmp_path):
    path=tmp_path/'c.db'
    with closing(CalendarStore(path)) as s:
        host=CalendarPage(s);d=EventEditor(s,'2026-11-30',host)
        assert not d.save_button.isEnabled();d.details.setPlainText('합성 본문');d.kind.setCurrentIndex(d.kind.findData('monthly'))
        d.colors.buttons['pink'].click();assert d.save_button.text()=='임시 저장' and d.save_button.isEnabled()
        d.save();row=d.draft_session.current;assert row and not d.saved and not s.occurrences('2026-11-01','2027-02-28')
        release(app,d,host)
    with closing(CalendarStore(path)) as s:
        host=CalendarPage(s);d=EventEditor(s,'2026-11-24',host);d.draft_session.apply(row)
        d.title.setText('합성 일정');assert d.save_button.text()=='저장';d.save()
        rows=s.occurrences('2026-11-01','2027-02-28');assert len(rows)==4 and all(not r.done and r.event.color_key=='pink' for r in rows)
        release(app,d,host)


@pytest.mark.parametrize('kind',['todo','entry'])
def test_clear_existing_journal_content_only_drafts_never_deletes_record(app,tmp_path,kind):
    path=tmp_path/'j.db'
    with closing(JournalStore(path)) as s:
        if kind=='todo':
            key=s.add_todo('합성 기존 할 일');p=TodoPane(s);p.row_action(0,'edit');p.edit_text.clear()
        else:
            key=s.add_entry(QDate.currentDate().toString('yyyy-MM-dd'),'합성 기존 본문');p=EntriesPane(s);p.load(key);p.body.clear()
        before=s.connection.serialize();assert p.save_button.text()=='임시 저장' and p.save_button.isEnabled()
        p.save();row=p.draft_session.current;assert row and s.connection.serialize()==before
        assert row['payload']['values']['text']==''
        if kind=='todo':p.edit_text.setText('합성 보완');p.save();assert len(s.todos())==1 and s.todos()[0]['id']==key
        else:p.body.setPlainText('합성 보완');p.save();assert len(s.entries(p.current_day))==1 and s.entries(p.current_day)[0]['id']==key
        release(app,p)


def test_draft_failure_never_falls_through_to_business_save(app,tmp_path,monkeypatch):
    with closing(ShippingStore(tmp_path/'s.db')) as s:
        d=ShipmentEditor(s,Shipment());d.memo.setPlainText('합성 입력 유지')
        def fail(*args,**kwargs):raise DraftError('합성 임시 저장 실패')
        monkeypatch.setattr(DraftStore,'save',fail);d.save()
        assert not d.saved and not s.list() and d.memo.toPlainText()=='합성 입력 유지' and '실패' in d.error.text()
        release(app,d)


def test_prefilled_partial_shipment_is_not_mistaken_for_blank(app,tmp_path):
    with closing(ShippingStore(tmp_path/'s.db')) as s:
        d=ShipmentEditor(s,Shipment(customer='합성 미완성 거래처'))
        assert d.save_button.isEnabled() and d.save_button.text()=='임시 저장'
        d.save();assert d.draft_session.current and not s.list();release(app,d)
        d=ShipmentEditor(s,Shipment());select_company(d)
        d.shipping_company.setCurrentIndex(d.shipping_company.findData(''))
        assert not d.save_button.isEnabled();d.save()
        assert d.draft_session.current is None and not s.list();release(app,d)


def test_new_blank_and_whitespace_never_create_draft_files(app,tmp_path):
    with closing(JournalStore(tmp_path/'j.db')) as s:
        t=TodoPane(s);t.new_text.setText(' \t ');t.add()
        p=EntriesPane(s);p.body.setPlainText(' \n ');p.save()
        assert not s.todos() and not s.entries(p.current_day) and not draft_path(s.path,'journal').exists()
        release(app,t,p)
    with closing(ShippingStore(tmp_path/'s.db')) as s:
        d=ShipmentEditor(s,Shipment());d.memo.setPlainText(' \n ');d.save()
        assert not s.list() and not draft_path(s.path,'shipping').exists();release(app,d)


def test_automatic_draft_is_in_existing_backup2_and_reopens(app,tmp_path):
    from daily_backup import DailyBackups,restore_pair,read_archive
    path=tmp_path/'s.db';settings=tmp_path/'s.ini';settings.write_bytes(b'[synthetic]\n')
    with closing(ShippingStore(path)) as s:
        d=ShipmentEditor(s,Shipment());d.memo.setPlainText('  합성 자동 구분 원문  ');d.save();r=deepcopy(d.draft_session.current)
        assert r and not s.list();release(app,d)
        archive=DailyBackups(path,tmp_path/'backups').manual(settings.read_bytes())['path']
    stage=tmp_path/'verify';stage.mkdir();assert read_archive(archive,stage)['version']==2
    with closing(DraftStore(path,'shipping')) as ds:ds.save('shipment',{'changed':'synthetic'},basis={'record':None},identifier=r['id'],revision=r['revision'])
    restore_pair(path,settings,archive)
    with closing(ShippingStore(path)) as s:
        d=ShipmentEditor(s,Shipment());assert d.draft_session.apply(d.draft_session.choices()[0])
        assert d.memo.toPlainText()=='  합성 자동 구분 원문  ' and not s.list();release(app,d)


@pytest.mark.parametrize('kind',['shipment','kpp','calendar','todo','entry'])
def test_small_common_form_keeps_draft_button_and_normal_action_accessible(app,tmp_path,kind):
    from uni_ui.design import apply_design
    extra=[]
    if kind in ('shipment','kpp'):
        s=ShippingStore(tmp_path/'s.db');d=ShipmentEditor(s,Shipment()) if kind=='shipment' else MovementEditor(s)
        if kind=='shipment':d.memo.setPlainText('합성 미완성');d.inputs['customer'].setText('합성 거래처')
        else:d.memo.setPlainText('합성 미완성')
        if kind=='shipment':
            from shipping_design import style_editor
            style_editor(d)
        else:apply_design(d)
        button=d.save_button
    elif kind=='calendar':
        s=CalendarStore(tmp_path/'c.db');host=CalendarPage(s);host.apply_common_design();extra.append(host)
        d=EventEditor(s,'2026-11-24',host);d.details.setPlainText('합성 미완성 본문');button=d.save_button
    else:
        from work_journal.page import JournalPage
        from work_journal.design import apply_journal_design
        s=JournalStore(tmp_path/'j.db')
        if kind=='todo':s.add_todo('합성 기존 할 일')
        d=JournalPage(s);apply_journal_design(d);d.tabs.setCurrentIndex(0 if kind=='todo' else 1)
        if kind=='todo':d.todo.row_action(0,'edit');d.todo.edit_text.clear();button=d.todo.save_button
        else:d.entries.day.setDate(d.entries.day.date().addDays(-1));button=d.entries.save_button
    try:
        area=d.screen().availableGeometry();d.resize(min(760,area.width()-48),min(650,area.height()-80));d.move(area.topLeft()+QPoint(16,16));d.show();app.processEvents()
        assert button.property('uniSaveRoute')=='draft' and button.text()=='임시 저장' and button.isEnabled()
        assert button.isVisible() and d.rect().contains(QRect(button.mapTo(d,QPoint()),button.size()))
        if kind=='todo':assert d.todo.inline.rect().contains(QRect(button.mapTo(d.todo.inline,QPoint()),button.size()))
        if app.platformName()=='windows':assert area.contains(d.frameGeometry())
        assert d.grab().save(str(tmp_path/(kind+'-auto-draft.png')))
        before=s.connection.serialize()
        QTest.mouseClick(button,Qt.MouseButton.LeftButton);app.processEvents()
        editor=d.todo if kind=='todo' else d.entries if kind=='entry' else d
        assert editor.draft_session.current and s.connection.serialize()==before
        assert d.isVisible() and button.isVisible() # No implicit post/close/navigation.
    finally:release(app,d,*extra);s.close()
