from dataclasses import replace,asdict
from datetime import datetime
import hashlib
import pytest
from PySide6.QtCore import QObject,Signal,Qt,QDate,QTimer
from PySide6.QtWidgets import QMessageBox
from shipping_store import ShippingStore,Shipment,Item,Task,ShippingError
from shipping_query import Inquiry,fetch,identifiers
from uni_data import proof_review,delivery_storage
import proof_storage as storage
from proof_queue_data import ReviewScope,capture,distinct_reasons,short_reasons
from proof_queue_ui import ProofQueueDialog
from proof_review_ui import ProofReviewDialog
from test_app import qapp
from test_proof_storage import file,task


class QuietOCR(QObject):
    changed=Signal();idle=Signal();progress=Signal(str)
    def __init__(self,store,shipment_id,parent=None):
        super().__init__(parent);self.shipment_id=shipment_id;self.running=False;self.can_stop=True;self.jobs=[]
    def enqueue(self,ids):self.jobs.extend(ids);self.running=True;self.changed.emit()
    def cancel(self):self.running=False;self.idle.emit()
    def shutdown(self):
        if not self.can_stop:return False
        self.cancel();return True


@pytest.fixture
def store(tmp_path):
    store=ShippingStore(tmp_path/'queue-test.sqlite3')
    yield store
    store.close()


def shipment(store,**kw):
    values=dict(customer='합성 거래처',shipping_company='jiwoo',request_date='2034-06-21',
                unloading_date='2034-06-22',items=[Item('합성 컵','12','박스')])
    values.update(kw);return store.save(Shipment(**values))


def attach(store,record,kind='statement',color='white',ocr=True):
    identifier=storage.add(store,record,kind,[file(color)])[0]
    if ocr:
        raw={'engine':'synthetic existing-engine result','offline':True,'pages':[{'index':0,'width':60,'height':40,
            'words':[{'text':text,'polygon':[[1,1+i*10],[59,1+i*10],[59,9+i*10],[1,9+i*10]],'line':i,'order':0,'confidence':.99}
                     for i,text in enumerate(('거래처: '+record.customer,'품목명: 합성 컵 | 수량: 12'))]}]}
        run=proof_review.start(store,store.get(record.id),identifier)
        proof_review.finish(store,record.id,identifier,run,raw=raw)
    return identifier


def queue(store,records,qapp,**kw):
    d=ProofQueueDialog(store,[r.id for r in records],'합성 자료 · 현재 조건 전체',ocr_factory=QuietOCR,**kw)
    d.show();qapp.processEvents();return d


def dispose(d,qapp):
    if d.panel is not None:d.panel.note.clear()
    if d.ocr is not None:d.ocr.can_stop=True;d.ocr.running=False
    d.reject();d.deleteLater();qapp.processEvents()


def test_all_query_ids_share_filters_order_without_100_limit_or_writes(store):
    with store._transaction():
        records=[shipment(store,customer=f'합성 {i:03}',loading_date='2034-06-21',loading_time='11:00') for i in range(205)]
        shipment(store,shipping_company='hyundai')
    spec=Inquiry(company='jiwoo',sort='loading',page=1,page_size=100)
    before=store.connection.total_changes
    queries=[];store.connection.set_trace_callback(queries.append)
    all_ids=identifiers(store,spec)
    store.connection.set_trace_callback(None)
    pages=[row['id'] for page in range(3) for row in fetch(store,replace(spec,page=page))['rows']]
    assert tuple(pages)==all_ids==tuple(r.id for r in records)
    assert store.connection.total_changes==before and not store.connection.in_transaction
    assert not any('raw_json' in sql or 'length(original)' in sql or 'SELECT * FROM proof_files' in sql for sql in queries)


def test_id_snapshot_preserves_callers_transaction_and_literal_search(store):
    with store._transaction():
        r=shipment(store,customer='합성 %_명')
        assert identifiers(store,Inquiry(query='%_명'))==(r.id,)
        assert store.connection.in_transaction
    assert identifiers(store,Inquiry(query="%' OR 1=1 --"))==()


def test_calendar_scope_matches_existing_group_and_ignores_hidden_search_filters(qapp,tmp_path):
    from request_verification import window_for,close
    window=window_for(tmp_path);w=window.workspace;store=window.store
    try:
        w.clock=lambda:datetime(2034,6,21,10);w.day.setDate(QDate(2034,6,21))
        r=shipment(store);other=shipment(store,request_date='2034-07-01',unloading_date='2034-07-02')
        attach(store,r);attach(store,other)
        w.search.setText('아무것도 없음');w.inquiry.company.setCurrentIndex(w.inquiry.company.findData('hyundai'))
        w.show_daily();w.set_dashboard_filter('proof')
        assert capture(store,w.review_scope)==(r.id,)==tuple(x['id'] for x in w.rows)
        w.show_proof_warnings()
        assert set(capture(store,w.review_scope))=={r.id,other.id}
        assert w.review_scope.inquiry.company=='all' and w.review_scope.inquiry.proof_only
        w.inquiry.company.setCurrentIndex(w.inquiry.company.findData('hyundai'));w.refresh()
        assert capture(store,w.review_scope)==()
    finally:close(qapp,window)


def test_confirm_complete_next_are_independent_and_originals_preserved(store,qapp,monkeypatch):
    r=shipment(store);other=shipment(store,customer='합성 다른 출고');proof_id=attach(store,r)
    storage.set_pallet(store,r,'no',0)
    before=asdict(store.get(r.id));original=storage.load(store,r.id,proof_id);raw=proof_review.read(store,r.id,proof_id)['raw']
    d=queue(store,[r,other],qapp)
    monkeypatch.setattr(QMessageBox,'question',lambda *a:QMessageBox.StandardButton.Yes)
    try:
        d.panel.note.setPlainText('합성 검수 메모');d.confirm_button.click()
        assert proof_review.read(store,r.id,proof_id)['verified_at']
        assert task(store.get(r.id),'영수증 처리').state=='pending' and d.position==0 and d.list.count()==2
        d.panel.note.setPlainText('완료 후에도 남아야 할 메모');d.complete_button.click()
        assert task(store.get(r.id),'영수증 처리').state=='done' and d.position==0
        assert d.panel.note.toPlainText()=='완료 후에도 남아야 할 메모' and '미저장' in d.save_hint.text()
        assert not d.rows[0]['work_complete']
        assert storage.load(store,r.id,proof_id)==original and proof_review.read(store,r.id,proof_id)['raw']==raw
        assert store.get(r.id).items==r.items and store.get(r.id).customer==before['customer']
        monkeypatch.setattr(QMessageBox,'question',lambda *a:QMessageBox.StandardButton.Cancel)
        d.next.click();assert d.position==0 and d.panel.note.toPlainText()
        monkeypatch.setattr(QMessageBox,'question',lambda *a:QMessageBox.StandardButton.Discard)
        history=store.history(r.id);d.next.click()
        assert d.position==1 and store.history(r.id)==history and d.list.count()==2
    finally:dispose(d,qapp)


def test_completion_without_verification_keeps_warning_and_does_not_advance(store,qapp):
    r=shipment(store);proof_id=attach(store,r);d=queue(store,[r],qapp)
    try:
        d.complete_button.click()
        assert task(store.get(r.id),'영수증 처리').state=='done'
        assert not proof_review.read(store,r.id,proof_id)['verified_at']
        assert d.rows[0]['proof_status']['warning'] and not d.rows[0]['work_complete'] and d.position==0
        stamp=task(store.get(r.id),'영수증 처리').completed_at;changes=store.connection.total_changes
        d.complete();assert task(store.get(r.id),'영수증 처리').completed_at==stamp and changes==store.connection.total_changes
    finally:dispose(d,qapp)


def test_two_reasons_plus_extra_keep_existing_order_and_update_in_place(store,qapp,monkeypatch):
    r=shipment(store);proof_id=attach(store,r,'pallet_slip')
    delivery_storage.set_completed(store,r,True,0)
    d=queue(store,[r,r],qapp);monkeypatch.setattr(QMessageBox,'question',lambda *a:QMessageBox.StandardButton.Yes)
    try:
        why=distinct_reasons(d.rows[0]);assert len(why)==3 and len(short_reasons(d.rows[0]))==3
        assert short_reasons(d.rows[0])[-1]=='외 1건의 증빙 사유'
        assert why[-1] in d.list.item(0).toolTip() and why[-1] in d.reasons.text()
        d.confirm_button.click()
        assert len(distinct_reasons(d.rows[0]))==2 and len(short_reasons(d.rows[0]))==2
        assert d.list.count()==1 and d.position==0
        row={'proof_status':{'reasons':['A','A','B','C','B']}}
        assert distinct_reasons(row)==('A','B','C') and short_reasons(row)==('A','B','외 1건의 증빙 사유')
    finally:dispose(d,qapp)


@pytest.mark.parametrize('count',[0,1,2])
def test_completion_uses_real_bound_name_and_never_guesses(store,qapp,count):
    r=shipment(store);proof_id=attach(store,r)
    t=task(r,'영수증 처리');t.title='이름을 바꾼 실제 증빙 업무'
    if count==0:t.excluded=True
    if count==2:r.tasks.append(Task('영수증 처리'))
    r=store.save(r);d=queue(store,[r],qapp)
    try:
        if count==1:
            assert d.current_task.title==t.title and t.title in d.complete_button.accessibleName()
            assert d.complete_button.isEnabled()
        else:
            assert d.current_task is None and not d.complete_button.isEnabled() and d.checklist_button.isVisible()
    finally:dispose(d,qapp)


def test_missing_processing_history_and_read_failure_disable_confirmation(store,qapp):
    r=shipment(store);d=queue(store,[r],qapp)
    try:assert d.panel is None and not d.confirm_button.isEnabled() and not d.complete_button.isEnabled()
    finally:dispose(d,qapp)
    proof_id=attach(store,r);first=proof_review.read(store,r.id,proof_id)['run_id']
    second=proof_review.start(store,store.get(r.id),proof_id)
    d=queue(store,[r],qapp)
    try:
        assert d.panel.data['state']=='processing' and not d.confirm_button.isEnabled()
        d.panel.run_choice.setCurrentIndex(d.panel.run_choice.findData(first))
        assert d.panel.data['historical'] and not d.confirm_button.isEnabled()
    finally:dispose(d,qapp)


def test_file_selection_reload_and_exit_protect_unsaved_note(store,qapp,monkeypatch):
    r=shipment(store);first=attach(store,r);second=attach(store,r,'delivery_receipt','red')
    d=queue(store,[r],qapp)
    monkeypatch.setattr(QMessageBox,'question',lambda *a:QMessageBox.StandardButton.Cancel)
    try:
        old=d.panel.identifier;d.panel.note.setPlainText('보호할 입력')
        d.file_choice.setCurrentIndex(d.file_choice.findData(second if old==first else first))
        assert d.panel.identifier==old and d.file_choice.currentData()==old and d.panel.note.toPlainText()=='보호할 입력'
        d.reload_current();assert d.panel.note.toPlainText()=='보호할 입력'
        d.reject();assert d.isVisible() and d.panel.note.toPlainText()=='보호할 입력'
        d.category.setCurrentIndex(d.category.findData('slip'))
        assert d.category.currentData()=='receipt' and d.panel.identifier==old
    finally:dispose(d,qapp)


def test_save_failure_and_external_change_do_not_erase_draft_or_confirm(store,qapp,monkeypatch):
    r=shipment(store);proof_id=attach(store,r);d=queue(store,[r],qapp)
    monkeypatch.setattr(QMessageBox,'question',lambda *a:QMessageBox.StandardButton.Yes)
    try:
        d.panel.note.setPlainText('보존 메모')
        latest=store.get(r.id);latest.customer='바뀐 거래처';store.save(latest)
        d.confirm_button.click()
        assert d.panel.note.toPlainText()=='보존 메모' and not d.confirm_button.isEnabled()
        assert not proof_review.read(store,r.id,proof_id)['verified_at']
        d.panel.reload();assert d.panel.note.toPlainText()=='보존 메모' and not d.confirm_button.isEnabled()
    finally:dispose(d,qapp)


def test_owned_ocr_must_stop_before_navigation_or_close(store,qapp,monkeypatch):
    r=shipment(store);other=shipment(store);attach(store,r);d=queue(store,[r,other],qapp)
    monkeypatch.setattr(QMessageBox,'question',lambda *a:QMessageBox.StandardButton.Discard)
    try:
        owner=d.ocr;owner.running=True;owner.can_stop=False;d.panel.note.setPlainText('원래 출고 메모')
        d.next.click();assert d.position==0 and d.ocr is owner and d.panel.note.toPlainText()=='원래 출고 메모'
        d.reject();assert d.isVisible()
        owner.can_stop=True;d.next.click();assert d.position==1 and d.ocr.shipment_id==other.id
    finally:dispose(d,qapp)


def test_source_selection_copy_and_footer(store,qapp):
    r=shipment(store);proof_id=attach(store,r);d=queue(store,[r],qapp)
    try:
        d.resize(680,460);qapp.processEvents()
        for b in (d.confirm_button,d.complete_button,d.previous,d.next):
            assert d.footer.isAncestorOf(b) and b.isVisible()
            assert d.rect().contains(b.mapTo(d,b.rect().topLeft())) and d.rect().contains(b.mapTo(d,b.rect().bottomRight()))
        d.panel.view.select([0]);d.panel.copy_selection();qapp.processEvents()
        assert qapp.clipboard().text()=='거래처: '+r.customer
        before=d.footer.geometry();d.panel_area.verticalScrollBar().setValue(d.panel_area.verticalScrollBar().maximum());qapp.processEvents()
        assert d.footer.geometry()==before
    finally:qapp.clipboard().clear();dispose(d,qapp)


def test_single_file_wrapper_preserves_existing_review_and_unsaved_guard(store,qapp,monkeypatch):
    r=shipment(store);proof_id=attach(store,r)
    dialog=ProofReviewDialog(store,r.id,proof_id);dialog.show();qapp.processEvents()
    try:
        assert dialog.table.rowCount()>0 and dialog.raw.toPlainText() and dialog.confirm_button.isEnabled()
        dialog.note.setPlainText('기존 단건 메모');monkeypatch.setattr(QMessageBox,'question',lambda *a:QMessageBox.StandardButton.Cancel)
        dialog.reject();assert dialog.isVisible() and dialog.note.toPlainText()=='기존 단건 메모'
    finally:dialog.note.clear();dialog.reject();dialog.deleteLater();qapp.processEvents()


def test_no_pallet_keeps_existing_slip_exception_without_requiring_a_file(store,qapp):
    r=shipment(store);storage.set_pallet(store,r,'no',0);d=queue(store,[r],qapp)
    try:
        d.category.setCurrentIndex(d.category.findData('slip'))
        assert not d.confirm_button.isEnabled() and d.complete_button.isEnabled()
        d.complete_button.click();assert task(store.get(r.id),'전표 마감').state=='done'
        assert not storage.listing(store,r.id)
    finally:dispose(d,qapp)


def test_ambiguous_task_uses_actual_existing_checklist_editor(store,qapp):
    r=shipment(store);r.tasks.append(Task('영수증 처리'));r=store.save(r);d=queue(store,[r],qapp)
    observed=[]
    def inspect():
        editor=d.manager
        observed.append(editor.tabs.tabText(editor.tabs.currentIndex()))
        editor.reject()
    try:
        before=store.connection.total_changes;QTimer.singleShot(0,inspect);d.show_checklist()
        assert observed==['체크리스트'] and store.connection.total_changes==before
    finally:dispose(d,qapp)


def test_workspace_entry_keeps_filters_page_selection_and_collects_all(qapp,tmp_path):
    from request_verification import window_for,close
    window=window_for(tmp_path);w=window.workspace
    failures=[];seen=[]
    try:
        with window.store._transaction():
            for i in range(103):shipment(window.store,customer='합성 전체 '+str(i))
            shipment(window.store,shipping_company='hyundai')
        w.show_inquiry('all');w.search.setText('합성 전체');w.inquiry.page=1;w.refresh()
        selection=w.selected_id;spec=w.inquiry.specification(w)
        def drive():
            d=w.proof_dialog
            try:
                assert isinstance(d,ProofQueueDialog) and len(d.identities)==103
                assert d.record.id==selection and w.inquiry.specification(w)==spec
                seen.append(True)
            except Exception as exc:failures.append(exc)
            finally:
                if d is not None:d.reject()
        QTimer.singleShot(0,drive);w.open_proof_queue()
        assert not failures and seen and w.proof_dialog is None
        assert w.selected_id==selection and w.inquiry.specification(w)==spec
    finally:close(qapp,window)


@pytest.mark.parametrize('dark,warning,complete,expected',[
    (False,False,False,'#ffffff'),(False,True,False,'#fff3c4'),(False,False,True,'#eef0f2'),
    (True,False,False,'#282b30'),(True,True,False,'#5c4b22'),(True,False,True,'#383c42')])
def test_queue_row_background_ignores_conflicting_base_palette(qapp,dark,warning,complete,expected):
    from PySide6.QtCore import QRect
    from PySide6.QtGui import QImage,QPainter,QPalette,QColor
    from PySide6.QtWidgets import QListWidget,QListWidgetItem,QStyleOptionViewItem,QStyle
    from proof_queue_widgets import ReviewDelegate
    listing=QListWidget();item=QListWidgetItem('합성',listing)
    item.setData(Qt.ItemDataRole.UserRole+1,{'customer':'합성','queue_schedule':'미정','work_complete':complete,
                 'proof_status':{'warning':warning,'reasons':['확인 필요'] if warning else []}})
    image=QImage(300,100,QImage.Format.Format_RGB32);image.fill(QColor('magenta'))
    option=QStyleOptionViewItem();option.rect=QRect(0,0,300,100);option.state=QStyle.StateFlag.State_Selected
    option.palette.setColor(QPalette.ColorRole.Text,QColor('white' if dark else 'black'))
    option.palette.setColor(QPalette.ColorRole.Base,QColor('white' if dark else 'black'))
    painter=QPainter(image)
    try:ReviewDelegate(listing).paint(painter,option,listing.model().index(0,0))
    finally:painter.end()
    assert image.pixelColor(280,80).name()==expected
    listing.deleteLater()


def test_new_selection_wins_over_pending_saved_view_restoration(store,qapp):
    first=shipment(store);second=shipment(store);attach(store,first);d=queue(store,[first,second],qapp)
    try:
        d.panel.view.select([0]);d.go(1);d.go(0)
        d.panel.view.select([1]);qapp.processEvents()
        assert d.panel.view.selected=={1}
    finally:dispose(d,qapp)


def test_long_file_task_customer_and_scope_do_not_push_footer_outside_small_window(store,qapp):
    r=shipment(store,customer='합성 긴 거래처 이름 '*16)
    t=task(r,'영수증 처리');t.title='실제로 연결된 긴 증빙 확인 업무 '*10;r=store.save(r)
    original=file();storage.add(store,r,'statement',[replace(original,name='긴 합성 증빙 이름 '*16+'.png')])
    d=queue(store,[r],qapp)
    try:
        d.scope_label.setText('현재 조회 조건 전체 '*80);d.resize(680,460);qapp.processEvents()
        assert d.width()==680 and d.height()==460
        assert d.customer.toolTip()==r.customer and d.complete_button.toolTip()==t.title+' 완료'
        for b in (d.confirm_button,d.complete_button,d.previous,d.next):
            assert d.rect().contains(b.mapTo(d,b.rect().topLeft())) and d.rect().contains(b.mapTo(d,b.rect().bottomRight()))
    finally:dispose(d,qapp)
