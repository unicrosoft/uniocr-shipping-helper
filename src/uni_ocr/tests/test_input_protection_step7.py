"""Close/navigation protection uses existing decisions and synthetic stores only."""
from contextlib import closing
from copy import deepcopy
import pytest
from PySide6.QtCore import QDate,Qt,QTimer
from PySide6.QtWidgets import QApplication,QLineEdit,QMessageBox
from PySide6.QtTest import QTest
from shipping_store import ShippingStore,Shipment,Item
from shipping_ui import ShipmentEditor
from reference_ui import ReferenceEditor
from catalog_ui import CatalogEditor
from kpp_movement_ui import MovementEditor
from work_calendar.store import CalendarStore
from work_calendar.page import CalendarPage
from work_calendar.editor import EventEditor
from uni_data.drafts import DraftStore,DraftError


@pytest.fixture(scope='module')
def app():
    a=QApplication.instance() or QApplication([]);a.setQuitOnLastWindowClosed(False);return a


def dispose(app,*widgets):
    for w in widgets:w.hide();w.deleteLater()
    app.processEvents()


def shipment_editor(store,record):
    from shipping_design import style_editor
    return style_editor(ShipmentEditor(store,record))


def test_unknown_schedule_input_and_failed_copy_keep_close_guard(app,tmp_path,monkeypatch):
    with closing(ShippingStore(tmp_path/'synthetic.db')) as s:
        d=shipment_editor(s,Shipment());d.show();app.processEvents();before=s.connection.serialize()
        assert not d.loading.known.isChecked()
        chosen=d.loading.day.date().addDays(5);d.loading.known.setChecked(True)
        d.loading.day.setDate(chosen);d.loading.known.setChecked(False)
        def fail(*a,**kw):raise DraftError('합성 임시 보관 실패')
        monkeypatch.setattr(DraftStore,'save',fail);d.draft_session.save()
        seen=[]
        def cancel(*args):seen.append(args[1:]);return QMessageBox.StandardButton.Cancel
        monkeypatch.setattr(QMessageBox,'question',cancel)
        d.close()
        try:
            assert d.isVisible() and len(seen)==1
            assert d.loading.day.date()==chosen and not d.loading.known.isChecked()
            assert s.connection.serialize()==before and '실패' in d.error.text()
        finally:dispose(app,d)


@pytest.mark.parametrize('table_name,column',[('items',0),('tasks',0)])
def test_active_table_editor_survives_close_cancel_then_draft_save(app,tmp_path,monkeypatch,table_name,column):
    with closing(ShippingStore(tmp_path/'synthetic.db')) as s:
        record=s.save(Shipment(customer='합성 거래처',shipping_company='jiwoo',items=[Item('합성 품목','2','박스','규격')]))
        d=shipment_editor(s,record);d.show();app.processEvents();listing=getattr(d,table_name)
        for i in range(d.tabs.count()):
            if d.tabs.widget(i).isAncestorOf(listing):d.tabs.setCurrentIndex(i)
        listing.show();listing.setCurrentCell(0,column);listing.editItem(listing.item(0,column));app.processEvents()
        editors=[w for w in listing.findChildren(QLineEdit) if w.isVisible()]
        assert len(editors)==1
        editors[0].setText('synthetic edited title');editors[0].setFocus();app.processEvents()
        seen=[]
        monkeypatch.setattr(QMessageBox,'question',lambda *a:seen.append(a[1:]) or QMessageBox.StandardButton.Cancel)
        before=s.connection.serialize();d.close()
        try:
            assert d.isVisible() and len(seen)==1
            assert listing.item(0,column).text()=='synthetic edited title'
            d.draft_session.save();row=d.draft_session.current;assert row
            field='items' if table_name=='items' else 'tasks'
            key='name' if table_name=='items' else 'title'
            assert row['payload']['values']['record'][field][0][key]=='synthetic edited title'
            assert s.connection.serialize()==before
        finally:dispose(app,d)


def test_parent_close_negotiates_unapplied_expanded_field_first(app,tmp_path,monkeypatch):
    from shipment_editor_layout import ExpandedField
    with closing(ShippingStore(tmp_path/'synthetic.db')) as s:
        d=shipment_editor(s,Shipment());d.show();app.processEvents()
        expanded=ExpandedField(d.inputs['loading_place'],'상차지',d)
        d.editor_layout.expanded_dialog=expanded;expanded.edit.setPlainText('합성 아직 반영하지 않은 긴 장소');expanded.show();app.processEvents()
        seen=[]
        monkeypatch.setattr(QMessageBox,'question',lambda *a:seen.append(a[1:]) or QMessageBox.StandardButton.Cancel)
        d.close()
        try:
            assert d.isVisible() and expanded.isVisible() and len(seen)==1
            assert expanded.edit.toPlainText()=='합성 아직 반영하지 않은 긴 장소'
            assert d.inputs['loading_place'].text()=='' and not s.list()
        finally:d.editor_layout.expanded_dialog=None;dispose(app,expanded,d)


@pytest.mark.parametrize('kind',['place','price','kpp','calendar'])
def test_reentrant_close_does_not_open_a_second_discard_question(app,tmp_path,monkeypatch,kind):
    with closing(ShippingStore(tmp_path/'synthetic.db')) as s,closing(CalendarStore(tmp_path/'calendar.db')) as c:
        host=None
        if kind=='place':d=ReferenceEditor(s,'places');d.inputs['memo'].setText('합성 미저장')
        elif kind=='price':d=CatalogEditor(s,'prices');d.inputs['note'].setText('합성 미저장')
        elif kind=='kpp':d=MovementEditor(s);d.memo.setPlainText('합성 미저장')
        else:host=CalendarPage(c);d=EventEditor(c,'2026-11-24',host);d.details.setPlainText('합성 미저장')
        d.show();app.processEvents();seen=[];expected=deepcopy(d.draft_session.capture())
        def cancel(*args):
            seen.append(args[1:])
            if len(seen)==1:d.reject()
            return False
        target='work_calendar.editor.ask' if kind=='calendar' else 'pallet_ui.confirm' if kind=='kpp' else 'catalog_ui.confirm' if kind=='price' else 'reference_ui.confirm'
        monkeypatch.setattr(target,cancel);d.reject()
        try:assert len(seen)==1 and d.isVisible() and d.draft_session.capture()==expected
        finally:dispose(app,d,*([host] if host else []))


@pytest.mark.parametrize('action',['cancel','escape','close','discard','reentrant'])
def test_real_shipment_close_decisions_keep_existing_text_and_buttons(app,tmp_path,action):
    with closing(ShippingStore(tmp_path/'synthetic.db')) as s:
        d=shipment_editor(s,Shipment());d.memo.setPlainText('  합성 미저장 원문\n내용  ');d.show();app.processEvents()
        seen=[];errors=[]
        def answer():
            modal=app.activeModalWidget()
            if not isinstance(modal,QMessageBox):return
            timer.stop()
            try:
                assert modal.windowTitle()=='입력 내용 보관'
                assert modal.text()=='아직 저장하지 않은 내용이 있습니다. 저장하지 않고 닫을까요?'
                assert modal.standardButtons()==QMessageBox.StandardButton.Discard|QMessageBox.StandardButton.Cancel
                assert modal.grab().save(str(tmp_path/('close-'+action+'.png')))
                seen.append(True)
                if action=='reentrant':
                    d.close();assert app.activeModalWidget() is modal and d.isVisible()
                if action=='escape':QTest.keyClick(modal,Qt.Key.Key_Escape)
                elif action=='close':modal.close()
                else:QTest.mouseClick(modal.button(QMessageBox.StandardButton.Discard if action=='discard' else QMessageBox.StandardButton.Cancel),Qt.MouseButton.LeftButton)
            except Exception as exc:errors.append(exc);modal.reject()
        timer=QTimer();timer.setInterval(5);timer.timeout.connect(answer);timer.start()
        watchdog=QTimer();watchdog.setSingleShot(True)
        def expire():
            errors.append(AssertionError('existing close question not shown'))
            modal=app.activeModalWidget()
            if modal:modal.reject()
        watchdog.timeout.connect(expire);watchdog.start(4000)
        try:
            d.close();assert seen and not errors
            assert d.isVisible()==(action!='discard') and not s.list()
            assert d.memo.toPlainText()=='  합성 미저장 원문\n내용  '
        finally:timer.stop();watchdog.stop();dispose(app,d)


def test_journal_date_and_exit_reentry_retain_input_and_selection(app,tmp_path,monkeypatch):
    import work_journal.page as page_module
    from work_journal.store import JournalStore
    from work_journal.page import JournalPage
    with closing(JournalStore(tmp_path/'journal.db')) as s:
        page=JournalPage(s);n=page.entries;n.body.setPlainText('합성 기록');n.save();selected=n.selected
        n.body.setPlainText('합성 미저장 기록');day=n.current_day;before=s.connection.serialize();seen=[]
        def reject(*a):
            seen.append(a)
            if len(seen)==1:assert not n.allow_change()
            return False
        monkeypatch.setattr(page_module,'_discard_input',reject)
        n.day.setDate(n.day.date().addDays(1))
        try:
            assert len(seen)==1 and n.current_day==day and n.selected==selected and n.body.toPlainText()=='합성 미저장 기록'
            seen.clear()
            def exit_reentry(*a):
                seen.append(a)
                if len(seen)==1:assert not page.prepare_close()
                return False
            monkeypatch.setattr(page_module,'_discard_input',exit_reentry)
            assert not page.prepare_close() and len(seen)==1 and s.connection.serialize()==before
        finally:dispose(app,page)


@pytest.mark.parametrize('kind',['shipment','place','price','kpp','calendar'])
def test_failed_copy_keeps_old_history_and_new_input_on_cancelled_navigation(app,tmp_path,monkeypatch,kind):
    with closing(ShippingStore(tmp_path/'synthetic.db')) as s,closing(CalendarStore(tmp_path/'calendar.db')) as c:
        host=None
        if kind=='shipment':d=shipment_editor(s,Shipment());set_text=d.memo.setPlainText
        elif kind=='place':d=ReferenceEditor(s,'places');set_text=d.inputs['memo'].setText
        elif kind=='price':d=CatalogEditor(s,'prices');set_text=d.inputs['note'].setText
        elif kind=='kpp':d=MovementEditor(s);set_text=d.memo.setPlainText
        else:host=CalendarPage(c);d=EventEditor(c,'2026-11-24',host);set_text=d.details.setPlainText
        set_text('  합성 이전 보관  ');d.draft_session.save();row=deepcopy(d.draft_session.current);assert row
        set_text('  합성 새 입력\n원문 보존  ');before=deepcopy(d.draft_session.capture())
        def fail(*a,**kw):raise DraftError('합성 쓰기 실패')
        monkeypatch.setattr(DraftStore,'save',fail);d.draft_session.save();d.show();app.processEvents()
        monkeypatch.setattr(QMessageBox,'question',lambda *a:QMessageBox.StandardButton.Cancel)
        for target in ('reference_ui.confirm','catalog_ui.confirm','pallet_ui.confirm','work_calendar.editor.ask'):monkeypatch.setattr(target,lambda *a:False)
        d.reject()
        try:
            assert d.isVisible() and d.draft_session.capture()==before
            with closing(d.draft_session.store()) as store:assert store.get(row['id'])==row
            assert not s.list() and not s.movements.list() and not c.occurrences('2026-11-01','2026-12-01')
        finally:dispose(app,d,*([host] if host else []))


def test_saved_unconfirmed_schedule_can_close_without_another_question_and_reopens(app,tmp_path,monkeypatch):
    path=tmp_path/'synthetic.db'
    with closing(ShippingStore(path)) as s:
        d=shipment_editor(s,Shipment());d.loading.known.setChecked(True)
        d.loading.day.setDate(d.loading.day.date().addDays(5));d.loading.known.setChecked(False)
        d.draft_session.save();row=d.draft_session.current;assert row
        monkeypatch.setattr(QMessageBox,'question',lambda *a:pytest.fail('saved input asked to discard again'))
        d.show();app.processEvents();d.close();assert not d.isVisible();dispose(app,d)
    with closing(ShippingStore(path)) as s:
        d=shipment_editor(s,Shipment());assert d.draft_session.apply(row)
        assert d.draft_session.capture()['dates']==row['payload']['values']['dates']
        assert not d.loading.known.isChecked() and not d.value().loading_date and not s.list();dispose(app,d)


@pytest.mark.parametrize('kind',['customer','product','shipment'])
def test_real_read_only_normal_save_keeps_input_and_navigation_veto(app,tmp_path,monkeypatch,kind):
    from reference_ui import ReferencePage
    with closing(ShippingStore(tmp_path/'synthetic.db')) as s:
        if kind=='customer':
            d=ReferenceEditor(s,'customers');d.inputs['name'].setText('합성 거래처');d.inputs['business_number'].setText('123-45-67890')
            expected=deepcopy(d.value())
        elif kind=='product':d=CatalogEditor(s,'products');d.inputs['name'].setText('합성 제품');expected=deepcopy(d.value())
        else:
            d=shipment_editor(s,Shipment());d.inputs['customer'].setText('합성 거래처');d.shipping_company.setCurrentIndex(d.shipping_company.findData('jiwoo'));expected=deepcopy(d.draft_session.capture())
        page=ReferencePage(s);page.editor=d;d.show();app.processEvents();before=s.connection.serialize()
        s.connection.execute('PRAGMA query_only=ON');d.save()
        monkeypatch.setattr('reference_ui.confirm',lambda *a:False);monkeypatch.setattr('catalog_ui.confirm',lambda *a:False)
        monkeypatch.setattr(QMessageBox,'question',lambda *a:QMessageBox.StandardButton.Cancel)
        try:
            assert not d.saved and d.isVisible() and not page.may_leave()
            assert (d.draft_session.capture() if kind=='shipment' else d.value())==expected
            assert s.connection.serialize()==before
            assert ('저장' in d.error.text() if kind=='shipment' else '저장하지 못했습니다.' in d.notice.text())
            s.connection.execute('PRAGMA query_only=OFF');d.save();assert d.saved
        finally:page.editor=None;s.connection.execute('PRAGMA query_only=OFF');dispose(app,d,page)
