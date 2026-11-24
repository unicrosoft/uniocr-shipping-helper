"""End-to-end overview/resume with synthetic stores only; old records stay separate."""
from contextlib import closing
from copy import deepcopy
from dataclasses import asdict
import pytest
from PySide6.QtCore import Qt,QDate,QPoint,QRect,QTimer
from PySide6.QtWidgets import QApplication,QWidget
from PySide6.QtTest import QTest
from shipping_store import ShippingStore,Shipment,Item
from shipping_ui import ShipmentEditor
from kpp_movement_ui import MovementEditor
from work_journal.store import JournalStore
from work_journal.page import JournalPage
from work_calendar.store import CalendarStore
from work_calendar.page import CalendarPage
from work_calendar.editor import EventEditor
from work_draft_index import DraftIndex
from work_draft_manager import DraftManager
from work_draft_browser import DraftBrowser
from uni_data.drafts import DraftStore,draft_path,DraftError


@pytest.fixture(scope='module')
def app():
    app=QApplication.instance() or QApplication([]);app.setQuitOnLastWindowClosed(False);return app


def dispose(app,*widgets):
    for w in widgets:w.hide();w.deleteLater()
    app.processEvents()


def save_working(editor):
    editor.draft_session.save();row=deepcopy(editor.draft_session.current);assert row;editor.hide();editor.deleteLater();return row


def seed(shipping,journal,calendar):
    d=ShipmentEditor(shipping,Shipment());d.memo.setPlainText('  합성 출고 <원문>\n보존  ');d.add_item(Item('합성 품목','12?','박스','규격'))
    shipment=save_working(d)
    d=MovementEditor(shipping);d.memo.setPlainText('합성 KPP 미완성');d.quantity.setText('12?');save_working(d)
    j=JournalPage(journal);j.todo.new_text.setText('합성 할 일');save_working(j.todo)
    j.entries.body.setPlainText('합성 기록\n여러 줄');save_working(j.entries);j.hide();j.deleteLater()
    host=CalendarPage(calendar);d=EventEditor(calendar,'2026-11-30',host);d.details.setPlainText('합성 반복');d.kind.setCurrentIndex(d.kind.findData('monthly'));d.colors.buttons['pink'].click();save_working(d);host.deleteLater()
    return shipment


def test_overview_reads_all_five_working_types_and_does_not_create_absent_files(app,tmp_path):
    with closing(ShippingStore(tmp_path/'s.db')) as s,closing(JournalStore(tmp_path/'j.db')) as j,closing(CalendarStore(tmp_path/'c.db')) as c:
        index=DraftIndex(s,journal=j.path,calendar=c.path)
        assert index.collect()==([],[]) and all(not draft_path(o,r).exists() for r,o in index.owners.items())
        seed(s,j,c);before=[x.connection.serialize() for x in (s,j,c)];copies={r:draft_path(o,r).read_bytes() for r,o in index.owners.items()}
        rows,errors=index.collect();assert not errors and {r.kind for r in rows}=={'shipment','kpp','todo','entry','event'}
        assert '<원문>' in next(r.detail for r in rows if r.kind=='shipment')
        assert before==[x.connection.serialize() for x in (s,j,c)] and copies=={r:draft_path(o,r).read_bytes() for r,o in index.owners.items()}
        assert not s.list() and not s.movements.list() and not j.todos() and not c.occurrences('2026-01-01','2027-12-31')


def test_browser_search_filters_and_pending_applied_are_read_only(app,tmp_path):
    with closing(ShippingStore(tmp_path/'s.db')) as s:
        d=ShipmentEditor(s,Shipment());d.memo.setPlainText('고유 검색어 <b>본문</b>');row=save_working(d)
        before=s.connection.serialize();host=QWidget();manager=DraftManager(host,s);browser=DraftBrowser(host,manager.index,manager.resume)
        assert len(browser.filtered)==1;browser.query.setText('고유 검색어');assert len(browser.filtered)==1
        browser.kind.setCurrentIndex(browser.kind.findData('kpp'));assert not browser.filtered and not browser.continue_button.isEnabled()
        browser.kind.setCurrentIndex(0)
        with closing(DraftStore(s.path,'shipping')) as ds:p=ds.transition(row['id'],row['revision'],'pending')
        browser.reload();assert '반영 결과' in browser.notice.text() and not browser.continue_button.isEnabled()
        with closing(DraftStore(s.path,'shipping')) as ds:ds.transition(p['id'],p['revision'],'applied',result_ref='known')
        browser.reload();assert not browser.filtered
        browser.scope.setCurrentIndex(1);assert len(browser.filtered)==1 and not browser.continue_button.isEnabled()
        assert s.connection.serialize()==before;dispose(app,browser,host)


def test_kpp_can_be_found_by_current_link_name_without_changing_saved_values(app,tmp_path):
    from test_pallet_ui import seed as parties
    with closing(ShippingStore(tmp_path/'s.db')) as s:
        customer,place=parties(s);d=MovementEditor(s)
        for control,key in ((d.company,'jiwoo'),(d.customer,customer['id']),(d.place,place['id'])):control.setCurrentIndex(control.findData(key))
        d.memo.setPlainText('합성 미완성');saved=save_working(d);before=draft_path(s.path,'shipping').read_bytes();normal=s.connection.serialize()
        host=QWidget();manager=DraftManager(host,s);browser=DraftBrowser(host,manager.index,manager.resume)
        browser.query.setText(customer['name']);assert len(browser.filtered)==1 and '현재 연결' in browser.preview.toPlainText()
        assert customer['id'] not in browser.preview.toPlainText() and place['id'] not in browser.preview.toPlainText()
        assert draft_path(s.path,'shipping').read_bytes()==before and s.connection.serialize()==normal
        with closing(DraftStore(s.path,'shipping')) as ds:assert ds.get(saved['id'])==saved
        dispose(app,browser,host)


def master_drafts(s):
    from uni_data.reference_data import MASTER_FIELDS
    from uni_data.catalog_data import PRODUCT_FIELDS
    c=s.references.save('customers',dict.fromkeys(MASTER_FIELDS['customers'],'')|{'name':'합성 거래처'},state='draft')
    s.references.save('companies',dict.fromkeys(MASTER_FIELDS['companies'],'')|{'name':'합성 업체'},state='draft')
    s.references.save('places',dict.fromkeys(MASTER_FIELDS['places'],'')|{'customer_id':c['id'],'memo':'합성 장소'},state='draft')
    s.catalog.save('products',dict.fromkeys(PRODUCT_FIELDS,'')|{'name':'합성 제품'},state='draft')
    from test_required_entry_forms import customer
    ready_customer=customer(s);ready_product=s.catalog.save('products',dict.fromkeys(PRODUCT_FIELDS,'')|{'name':'합성 정식 제품'},state='ready')
    s.catalog.save('prices',dict(customer_id=ready_customer['id'],product_id=ready_product['id'],amount='',tax='unknown',note='합성'),state='draft',expected=(ready_customer['revision'],ready_product['revision']))
    s.pallets.save_document({'number':'합성 전표'},state='draft')
    return ready_customer


def test_existing_master_drafts_and_aj_are_listed_without_turning_ready(app,tmp_path):
    with closing(ShippingStore(tmp_path/'s.db')) as s:
        ready_customer=master_drafts(s)
        before=s.connection.serialize();rows,errors=DraftIndex(s).collect()
        assert not errors and {r.kind for r in rows}=={'companies','customers','places','products','prices','aj'}
        assert ready_customer['name'] in next(r.title for r in rows if r.kind=='prices')
        assert before==s.connection.serialize()


@pytest.mark.parametrize('kind',['companies','customers','places','products','prices','aj'])
def test_saved_draft_resume_uses_same_record_and_existing_save_rules(app,tmp_path,monkeypatch,kind):
    monkeypatch.setattr('pallet_ui.confirm',lambda *a:True)
    with closing(ShippingStore(tmp_path/'s.db')) as s:
        master_drafts(s);host=QWidget();manager=DraftManager(host,s);item=next(i for i in manager.index.collect()[0] if i.kind==kind);before=s.connection.serialize()
        def action(editor):
            assert editor.record['id']==item.record['id'] and editor.saved is None and s.connection.serialize()==before
            if kind=='aj':editor.why.setText('합성 이어쓰기 정정')
            elif kind in ('companies','customers','places'):editor.inputs['memo'].setText('합성 이어쓰기 보완')
            elif kind=='products':editor.inputs['name'].setText('합성 제품 보완')
            else:editor.inputs['note'].setText('합성 단가 근거 보완')
            editor.save();assert editor.saved['id']==item.record['id'] and editor.saved['revision']==item.record['revision']+1
        drive_dialog(app,manager,action,lambda:manager.resume(item,host))
        assert not s.movements.list() and not s.list();dispose(app,host)


def test_one_unreadable_store_is_explicit_and_no_missing_owner_is_recreated(app,tmp_path):
    with closing(ShippingStore(tmp_path/'s.db')) as s:
        absent=tmp_path/'missing-journal.db';path=draft_path(absent,'journal');path.parent.mkdir(exist_ok=True);path.write_bytes(b'broken synthetic')
        before=path.read_bytes();rows,errors=DraftIndex(s,journal=absent).collect()
        assert not rows and errors and not absent.exists() and path.read_bytes()==before
        path.unlink()
        with closing(DraftStore(absent,'journal')) as ds:
            row=ds.save('entry',{'form_version':1,'values':{'text':'합성','day':'2026-11-24'}},basis={'record':None})
        host=QWidget();manager=DraftManager(host,s,journal_owner=absent,journal_page=lambda:pytest.fail('must not create missing main DB'))
        item=manager.index.collect()[0][0]
        with pytest.raises(DraftError,match='저장소'):manager.resume(item,host)
        assert not absent.exists();dispose(app,host)


def drive_dialog(app,manager,action,call):
    errors=[];seen=[]
    def tick():
        editor=manager.editor
        if editor is None:return
        timer.stop();seen.append(editor)
        try:action(editor)
        except Exception as exc:errors.append(exc);editor.done(0)
    timer=QTimer();timer.setInterval(5);timer.timeout.connect(tick);timer.start()
    watchdog=QTimer();watchdog.setSingleShot(True)
    def expired():
        errors.append(AssertionError('Continuation editor did not open'))
        active=app.activeModalWidget()
        if active is not None:active.done(0)
    watchdog.timeout.connect(expired);watchdog.start(5000)
    try:result=call()
    finally:timer.stop();watchdog.stop()
    assert seen and not errors,errors
    return result


@pytest.mark.parametrize('kind',['shipment','kpp','event'])
def test_resume_dialog_preserves_raw_input_then_explicit_save_or_cancel(app,tmp_path,kind):
    with closing(ShippingStore(tmp_path/'s.db')) as s,closing(JournalStore(tmp_path/'j.db')) as j,closing(CalendarStore(tmp_path/'c.db')) as c:
        seed(s,j,c);page=CalendarPage(c);host=QWidget();manager=DraftManager(host,s,journal_owner=j.path,calendar_owner=c.path,calendar_page=lambda:page)
        item=next(i for i in manager.index.collect()[0] if i.kind==kind);before=s.connection.serialize();c_before=c.connection.serialize()
        def action(editor):
            assert editor.draft_session.current==item.record
            if kind=='shipment':
                assert editor.memo.toPlainText()=='  합성 출고 <원문>\n보존  '
                editor.inputs['customer'].setText('합성 확정');editor.shipping_company.setCurrentIndex(editor.shipping_company.findData('jiwoo'));editor.save()
            elif kind=='event':
                assert editor.colors.key=='pink' and editor.kind.currentData()=='monthly'
                editor.title.setText('합성 확정 일정');editor.save()
            else:assert editor.quantity.text()=='12?';editor.reject()
        drive_dialog(app,manager,action,lambda:manager.resume(item,host))
        if kind=='shipment':assert len(s.list())==1 and s.get(s.list()[0]['id']).memo=='  합성 출고 <원문>\n보존  '
        else:assert s.connection.serialize()==before
        if kind=='event':assert len(c.occurrences('2026-11-01','2027-02-28'))==4
        else:assert c.connection.serialize()==c_before
        dispose(app,host,page)


@pytest.mark.parametrize('kind',['todo','entry'])
def test_journal_resume_protects_current_input_then_uses_existing_post_and_reopen(app,tmp_path,monkeypatch,kind):
    with closing(ShippingStore(tmp_path/'s.db')) as s,closing(JournalStore(tmp_path/'j.db')) as j:
        page=JournalPage(j);pane=page.todo if kind=='todo' else page.entries
        if kind=='todo':pane.new_text.setText('  합성 이어쓰기  ')
        else:pane.day.setDate(QDate(2026,10,20));pane.body.setPlainText('  합성 이어쓰기\n원문  ')
        pane.draft_session.save();row=deepcopy(pane.draft_session.current)
        if kind=='todo':pane.new_text.setText('아직 보관하지 않은 새 입력')
        else:pane.body.setPlainText('아직 보관하지 않은 새 입력')
        before=pane.draft_session.capture();manager=DraftManager(page,s,journal_owner=j.path,journal_page=lambda:page)
        item=next(i for i in manager.index.collect()[0] if i.kind==kind)
        monkeypatch.setattr('reference_ui.confirm',lambda *a:False)
        assert manager.resume(item,page) is None and pane.draft_session.capture()==before
        monkeypatch.setattr('reference_ui.confirm',lambda *a:True)
        assert manager.resume(item,page)=='journal' and pane.draft_session.current==row
        assert not j.todos() and not j.entries('2026-10-20')
        if kind=='todo':pane.add()
        else:pane.save()
        with closing(JournalStore(j.path)) as reopened:
            assert reopened.todos()[0]['text']=='  합성 이어쓰기  ' if kind=='todo' else reopened.entries('2026-10-20')[0]['text']=='  합성 이어쓰기\n원문  '
        dispose(app,page)


def test_stale_or_changed_original_draft_never_overwrites_existing_record(app,tmp_path):
    with closing(ShippingStore(tmp_path/'s.db')) as s:
        original=s.save(Shipment(customer='원기록',shipping_company='jiwoo'));d=ShipmentEditor(s,original);d.memo.setPlainText('합성 보관');row=save_working(d)
        manager=DraftManager(QWidget(),s);item=manager.index.collect()[0][0]
        from dataclasses import replace
        s.save(replace(s.get(original.id),memo='다른 정상 수정'))
        with pytest.raises(DraftError):manager.resume(item,manager.parent)
        assert s.get(original.id).memo=='다른 정상 수정'
        with closing(DraftStore(s.path,'shipping')) as ds:assert ds.get(row['id'])==row
        dispose(app,manager.parent)


def test_journal_load_race_restores_unsaved_body_context_and_source(app,tmp_path,monkeypatch):
    with closing(ShippingStore(tmp_path/'s.db')) as s,closing(JournalStore(tmp_path/'j.db')) as j:
        page=JournalPage(j);pane=page.entries;pane.body.setPlainText('합성 보관본');pane.draft_session.save()
        manager=DraftManager(page,s,journal_owner=j.path,journal_page=lambda:page);item=manager.index.collect()[0][0]
        pane.body.setPlainText('현재 미저장 원문\n유지');pane.status.setText('현재 저장 실패 안내')
        from work_draft_navigation import snapshot
        before=snapshot(pane,'entry');raw=j.connection.serialize()
        def change_during_confirmation(*args):
            row=item.record
            with closing(DraftStore(j.path,'journal')) as ds:ds.save('entry',row['payload'],basis=row['basis'],identifier=row['id'],revision=row['revision'],title='다른 창 수정')
            return True
        monkeypatch.setattr('reference_ui.confirm',change_during_confirmation)
        with pytest.raises(DraftError):manager.resume(item,page)
        assert snapshot(pane,'entry')==before and j.connection.serialize()==raw
        dispose(app,page)


@pytest.mark.parametrize('kind',['todo','entry'])
def test_existing_journal_draft_is_found_across_source_and_date_after_reopen(app,tmp_path,monkeypatch,kind):
    path=tmp_path/'journal.db'
    with closing(JournalStore(path)) as j:
        key=j.add_todo('합성 원래 할 일') if kind=='todo' else j.add_entry('2026-09-15','합성 원래 일지')
        if kind=='todo':j.set_done(key,True)
        page=JournalPage(j);pane=page.todo if kind=='todo' else page.entries
        if kind=='todo':pane.row_action(0,'edit');pane.edit_text.setText('  합성 보관한 수정  ')
        else:pane.day.setDate(QDate(2026,9,15));pane.list.setCurrentRow(0);pane.body.setPlainText('  합성 보관한 수정  ')
        before=j.connection.serialize();pane.draft_session.save();row=deepcopy(pane.draft_session.current)
        assert row['source_ref']==str(key) and j.connection.serialize()==before;dispose(app,page)
    with closing(JournalStore(path)) as j,closing(ShippingStore(tmp_path/'shipping.db')) as s:
        page=JournalPage(j);pane=page.todo if kind=='todo' else page.entries
        if kind=='todo':pane.new_text.setText('별도의 새 할 일 입력은 유지')
        else:pane.body.setPlainText('현재 날짜의 미저장 입력')
        manager=DraftManager(page,s,journal_owner=j.path,journal_page=lambda:page)
        item=next(i for i in manager.index.collect()[0] if i.kind==kind)
        monkeypatch.setattr('reference_ui.confirm',lambda *a:True)
        assert manager.resume(item,page)=='journal' and pane.selected==key
        if kind=='todo':
            assert pane.new_text.text()=='별도의 새 할 일 입력은 유지' and pane.edit_text.text()=='  합성 보관한 수정  '
        else:assert pane.current_day=='2026-09-15' and pane.day.date()==QDate(2026,9,15)
        pane.save()
        with closing(JournalStore(path)) as reopened:
            actual=reopened.todos()[0] if kind=='todo' else reopened.entries('2026-09-15')[0]
            assert actual['id']==key and actual['text']=='  합성 보관한 수정  '
            if kind=='todo':assert actual['done']==1
        dispose(app,page)


@pytest.mark.parametrize('size',[(1920,1080),(640,480)])
@pytest.mark.parametrize('scene',['empty','many','pending'])
def test_overview_layout_keyboard_selection_and_full_list(app,tmp_path,size,scene):
    with closing(ShippingStore(tmp_path/'s.db')) as s:
        if scene!='empty':
            d=ShipmentEditor(s,Shipment());d.memo.setPlainText('합성 원문 '+('긴 내용 '*120));row=save_working(d)
            with closing(DraftStore(s.path,'shipping')) as ds:
                if scene=='many':
                    for i in range(125):ds.save('shipment',row['payload'],basis=row['basis'],title='합성 긴 거래처명 '+str(i)+' · '+('긴 제목 '*15),source_ref='')
                else:ds.transition(row['id'],row['revision'],'pending')
        host=QWidget();calls=[];d=DraftBrowser(host,DraftIndex(s),lambda *args:calls.append(args));area=d.screen().availableGeometry()
        d.resize(min(size[0],area.width()-48),min(size[1],area.height()-48));d.move(area.topLeft()+QPoint(16,16));d.show();app.processEvents()
        try:
            for w in (d.query,d.kind,d.scope,d.table,d.preview,d.continue_button):
                assert w.isVisible() and d.rect().contains(QRect(w.mapTo(d,QPoint()),w.size()))
            if app.platformName()=='windows':assert area.contains(d.frameGeometry())
            if scene=='many':
                assert len(d.filtered)==126 and d.table.verticalScrollBar().maximum()>0
                assert d.table.viewport().height()>=d.table.rowHeight(0)
                d.table.setFocus();QTest.keyClick(d.table,Qt.Key.Key_Down);QTest.keyClick(d.query,Qt.Key.Key_Return)
                assert not calls and '긴 내용' in d.preview.toPlainText()
            elif scene=='pending':
                assert len(d.filtered)==1 and not d.continue_button.isEnabled() and d.notice.isVisible()
                assert d.table.viewport().height()>=d.table.rowHeight(0)
            else:assert not d.filtered and not d.continue_button.isEnabled()
            assert d.grab().save(str(tmp_path/f'overview-{scene}-{size[0]}.png'))
        finally:dispose(app,d,host)
