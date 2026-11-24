"""Saving input is separate from completion; existing explicit choices still apply."""
from contextlib import closing
from dataclasses import asdict
import pytest
from PySide6.QtCore import Qt,QPoint,QRect
from PySide6.QtWidgets import QApplication,QPushButton
from shipping_store import ShippingStore,Shipment,Task
from shipping_ui import ShipmentEditor
from shipping_design import style_editor
from reference_ui import ReferenceEditor
from catalog_ui import CatalogEditor
from kpp_movement_ui import MovementEditor
from work_calendar.store import CalendarStore
from work_calendar.page import CalendarPage
from work_calendar.editor import EventEditor
from work_calendar.rules import Event
from work_journal.store import JournalStore
from work_journal.page import TodoPane,EntriesPane
from uni_data import delivery_storage
from uni_data.drafts import DraftStore


@pytest.fixture(scope='module')
def app():
    a=QApplication.instance() or QApplication([]);a.setQuitOnLastWindowClosed(False);return a


def dispose(app,*widgets):
    for w in widgets:w.hide();w.deleteLater()
    app.processEvents()


@pytest.mark.parametrize('kind',['companies','customers','places','products','prices','review','shipment','kpp','event','todo','entry'])
def test_boundary_is_read_only_visible_and_keeps_existing_controls(app,tmp_path,kind):
    with closing(ShippingStore(tmp_path/'s.db')) as s,closing(CalendarStore(tmp_path/'c.db')) as c,closing(JournalStore(tmp_path/'j.db')) as j:
        host=None
        if kind in ('companies','customers','places'):d=ReferenceEditor(s,kind)
        elif kind in ('products','prices','review'):d=CatalogEditor(s,'products' if kind=='review' else kind,review=kind=='review')
        elif kind=='shipment':d=style_editor(ShipmentEditor(s,Shipment()))
        elif kind=='kpp':d=MovementEditor(s)
        elif kind=='event':host=CalendarPage(c);d=EventEditor(c,'2026-11-24',host)
        elif kind=='todo':d=TodoPane(j)
        else:d=EntriesPane(j)
        area=d.screen().availableGeometry();d.resize(min(760,area.width()-48),min(680,area.height()-48));d.move(area.topLeft()+QPoint(16,16));d.show();app.processEvents()
        notice=d.action_boundary_notice;controls=[(b.text(),b.isEnabled()) for b in d.findChildren(QPushButton)]
        before=[store.connection.serialize() for store in (s,c,j)]
        try:
            assert notice.isVisible() and d.rect().contains(QRect(notice.mapTo(d,QPoint()),notice.size()))
            for caption in (notice.storage_label,notice.completion_label):
                assert caption.isVisible() and caption.textFormat()==Qt.TextFormat.PlainText and caption.width()>40
                assert caption.text()==caption.toolTip()==caption.accessibleDescription()
            assert notice.storage_label.geometry().intersects(notice.completion_label.geometry()) is False
            assert '내용 저장' in notice.storage_text and '업무 완료' in notice.completion_text
            app.processEvents();assert controls==[(b.text(),b.isEnabled()) for b in d.findChildren(QPushButton)]
            assert before==[store.connection.serialize() for store in (s,c,j)]
            target=d.add_button if kind=='todo' else d.save_button
            assert target.isVisible() and d.rect().contains(QRect(target.mapTo(d,QPoint()),target.size()))
            assert d.grab().save(str(tmp_path/(kind+'-save-completion.png')))
            if kind=='review':assert target.text()=='검수 내용 적용' and '행의 검수' in notice.storage_text and not hasattr(d,'draft_session')
        finally:dispose(app,d,*([host] if host else []))


@pytest.mark.parametrize('done',[False,True])
def test_shipment_save_and_applied_copy_preserve_completion_and_timestamps(app,tmp_path,done):
    path=tmp_path/'s.db'
    with closing(ShippingStore(path)) as s:
        r=s.save(Shipment(customer='합성 거래처',shipping_company='jiwoo',tasks=[Task('합성 확인 업무',state='done' if done else 'pending')]))
        if done:delivery_storage.set_completed(s,r,True,0)
        r=s.get(r.id);tasks=asdict(r)['tasks'];delivery=delivery_storage.read(s,r.id)
        d=style_editor(ShipmentEditor(s,r));d.memo.setPlainText('합성 내용 저장');d.draft_session.save();copy=d.draft_session.current
        d.save();assert d.saved
        with closing(DraftStore(path,'shipping')) as drafts:assert drafts.get(copy['id'])['state']=='applied'
        assert asdict(s.get(r.id))['tasks']==tasks and delivery_storage.read(s,r.id)==delivery
        dispose(app,d)
    with closing(ShippingStore(path)) as s:
        assert asdict(s.get(r.id))['tasks']==tasks and delivery_storage.read(s,r.id)==delivery


def test_explicit_checklist_choice_keeps_existing_save_rule(app,tmp_path):
    with closing(ShippingStore(tmp_path/'s.db')) as s:
        r=s.save(Shipment(customer='합성 거래처',shipping_company='jiwoo',tasks=[Task('합성 확인 업무')]))
        d=style_editor(ShipmentEditor(s,r));d.tasks.cellWidget(0,1).setCurrentIndex(d.tasks.cellWidget(0,1).findData('done'))
        d.save();saved=s.get(r.id)
        assert saved.tasks[0].state=='done' and saved.tasks[0].completed_at
        assert not delivery_storage.read(s,r.id)['completed_at'];dispose(app,d)


@pytest.mark.parametrize('done',[False,True])
def test_todo_content_save_preserves_done_and_new_todo_is_incomplete(app,tmp_path,done):
    path=tmp_path/'j.db'
    with closing(JournalStore(path)) as s:
        key=s.add_todo('합성 할 일');s.set_done(key,done);p=TodoPane(s);p.row_action(0,'edit');p.edit_text.setText('합성 내용만 변경')
        p.save();assert s.todos()[0]['done']==int(done)
        p.new_text.setText('합성 새 할 일');p.add();assert next(r for r in s.todos() if r['id']!=key)['done']==0
        dispose(app,p)
    with closing(JournalStore(path)) as s:assert next(r for r in s.todos() if r['id']==key)['done']==int(done)


@pytest.mark.parametrize('done',[False,True])
def test_calendar_content_save_preserves_occurrence_completion_and_history(app,tmp_path,done):
    path=tmp_path/'c.db'
    with closing(CalendarStore(path)) as s:
        s.add(Event('합성 일정','2026-11-24',kind='monthly'));item=s.occurrences('2026-11-24','2026-11-24')[0]
        if done:s.set_done(item,True)
        item=s.occurrences('2026-11-24','2026-11-24')[0];before=asdict(item)
        host=CalendarPage(s);d=EventEditor(s,item.date,host,item=item);d.details.setPlainText('합성 내용 수정');d.save();assert d.saved
        rows=s.occurrences('2026-11-24','2026-12-24');assert rows[0].done==item.done and rows[0].completed_at==item.completed_at
        assert not rows[1].done;dispose(app,d,host)
    with closing(CalendarStore(path)) as s:
        item=s.occurrences('2026-11-24','2026-11-24')[0];assert item.done==before['done'] and item.completed_at==before['completed_at']


@pytest.mark.parametrize('kind',['companies','customers','places','products','prices'])
def test_required_inputs_ready_is_only_a_proposal_until_save(app,tmp_path,kind):
    from test_pallet_ui import seed
    from uni_data.catalog_data import PRODUCT_FIELDS
    with closing(ShippingStore(tmp_path/'s.db')) as s:
        c,p=seed(s);product=s.catalog.save('products',dict.fromkeys(PRODUCT_FIELDS,'')|{'name':'합성 제품'},state='ready')
        if kind in ('companies','customers','places'):d=ReferenceEditor(s,kind,customer_id=c['id'] if kind=='places' else None)
        else:d=CatalogEditor(s,kind)
        before=s.connection.serialize()
        if kind=='companies':values={'name':'합성 신규 업체','display_name':'합성 문서명','business_number':'0000000000'}
        elif kind=='customers':values={'name':'합성 신규 거래처','business_number':'0000000000'}
        elif kind=='places':values={'address':'합성 시험로 1','contact':'합성 담당','phone':'000-0000'}
        elif kind=='products':values={'name':'합성 신규 제품'}
        else:
            d.inputs['customer_id'].setCurrentIndex(d.inputs['customer_id'].findData(c['id']))
            d.inputs['product_id'].setCurrentIndex(d.inputs['product_id'].findData(product['id']));values={'amount':'0'}
        for key,value in values.items():d.inputs[key].setText(value)
        assert d.state.currentData()=='ready' and d.saved is None and s.connection.serialize()==before
        assert d.action_boundary_notice.completion_text.endswith('출고·배차·마감과 별개');dispose(app,d)


@pytest.mark.parametrize('kind',['aj','kpp'])
def test_pallet_record_save_preserves_linked_shipment_work_and_delivery(app,tmp_path,monkeypatch,kind):
    from test_pallet_ui import seed,values
    from test_kpp_movement_ui import fill
    from pallet_ui import AJEditor
    monkeypatch.setattr('pallet_ui.confirm',lambda *a:True);monkeypatch.setattr('kpp_movement_ui.confirm',lambda *a:True)
    path=tmp_path/'s.db'
    with closing(ShippingStore(path)) as s:
        c,p=seed(s);r=Shipment(customer=c['name'],shipping_company='jiwoo')
        r.reference=s.references.select(r,customer_id=c['id'],place_id=p['id']);r=s.save(r)
        original=asdict(r);history=s.history(r.id);delivery=delivery_storage.read(s,r.id)
        if kind=='aj':
            d=AJEditor(s)
            for key,value in values().items():d.inputs[key].setText(value)
            d.company.setCurrentIndex(d.company.findData('jiwoo'));d.link=s.pallets.capture_source(r.id)
            assert '마감 완료는 별도' in d.notice.text();d.save();assert d.saved and d.saved['state']=='ready'
            assert d.saved['review'] is None and d.saved['actual'] is None
        else:
            d=MovementEditor(s);fill(d,c,p);d.save();assert d.saved
        assert asdict(s.get(r.id))==original and s.history(r.id)==history and delivery_storage.read(s,r.id)==delivery
        dispose(app,d)
    with closing(ShippingStore(path)) as s:assert asdict(s.get(r.id))==original and delivery_storage.read(s,r.id)==delivery
