"""Actual closing/JL/proof dialogs with common presentation and synthetic stores."""
from copy import deepcopy
from dataclasses import asdict
import pytest
from PySide6.QtCore import Qt,QDate,QPoint,QRect,QObject,Signal
from PySide6.QtGui import QPalette,QFont
from PySide6.QtWidgets import QMessageBox,QPushButton,QScrollArea,QStyleOptionViewItem
from PySide6.QtTest import QTest
from conftest import wait
import _uni_ui_library
from uni_ui.design.theme import COLORS as C
from closing_ui import ClosingDialog
from closing_probe import seed
from jl_ui import RequestDialog,ConfirmationDialog,CompanySelection
from jl_dispatch import seed as draft_seed,text,Confirmation
from proof_ui import ProofDialog
from proof_review_ui import ProofReviewDialog
from proof_queue_ui import ProofQueueDialog
from uni_data import proof_review,jl_review
import jl_storage
from shipping_store import Shipment,Item,ShippingError


class QuietOCR(QObject):
    changed=Signal();idle=Signal();progress=Signal(str)
    def __init__(self,*args):super().__init__(args[-1]);self.running=False;self.enqueued=[]
    def enqueue(self,ids):self.enqueued.extend(ids)
    def cancel(self):self.running=False
    def shutdown(self):self.running=False;return True


@pytest.fixture(autouse=True)
def no_native_hotkey(monkeypatch):
    import ocr_runtime
    from hotkey_settings import hotkey_spec
    class Hotkey:
        def __init__(self,callback,sequence):self.spec=hotkey_spec(sequence);self.registered=False
        def close(self):self.registered=False
    monkeypatch.setattr(ocr_runtime,'GlobalCaptureHotkey',Hotkey)


@pytest.fixture
def fixture(qapp,assembled):
    m=assembled();m.host.show();values=seed(m.store);dialogs=[]
    yield m,values,dialogs
    for d in reversed(dialogs):
        if isinstance(d,ClosingDialog):wait(qapp,lambda:not d.busy);d.reject()
        elif isinstance(d,ProofQueueDialog):
            if d.panel is not None:d.panel.note.clear()
            d.done(0)
        elif isinstance(d,ProofReviewDialog):d.panel.note.clear();d.done(0)
        else:d.done(0)
        d.deleteLater()
    settle(qapp)


def settle(app):
    for _ in range(5):app.processEvents();QTest.qWait(15)


def inside(root,w):return w.isVisible() and root.rect().contains(QRect(w.mapTo(root,QPoint()),w.size()))


def request(m):
    r=m.store.save(Shipment(customer='합성 요청 거래처',shipping_company='jiwoo',dispatch_method='jl',loading_place='충북 음성군 합성로 1',
        unloading_place='경기 가상시 합성로 2',loading_date='2026-11-10',loading_time='11:00',special='원문\n수작업',items=[Item('합성 컵','40','박스','규격 원문','비고 원문')]))
    draft=draft_seed(r);draft.destination_phone='010-0000-0000';draft.reference_fare='150000';draft.payment='착불';draft.vehicle='5톤 윙';draft.body=text(draft,r.shipping_company)
    jl_storage.save_draft(m.store,r,draft,0)
    return r


@pytest.mark.parametrize('theme',['dark','light'])
def test_closing_common_display_is_read_only_keeps_preview_and_semantic_colors(qapp,fixture,theme):
    m,v,ds=fixture;m.host.theme_choice.setCurrentIndex(0 if theme=='dark'else 1)
    before=m.store.connection.serialize();palette=QPalette(qapp.palette())
    d=ClosingDialog(m.store,m.shipping.workspace,day=QDate(2026,11,15));ds.append(d);d.show();d.reload();wait(qapp,lambda:not d.busy and not d.pending_detail)
    assert d.property('commonAuxDesign') and d.palette().color(QPalette.ColorRole.Window).name()==C['canvas'].lower()
    assert d.start.displayFormat()=='yyyy.MM.dd' and d.query.font().pixelSize()==18
    assert d.table.rowCount()==6 and not d.print_button.isEnabled()and not d.save_button.isEnabled()
    warning=next(i for i,row in enumerate(d.snapshot['rows'])if row['proof_status'].get('warning'))
    d.table.selectRow(warning);settle(qapp)
    item=d.table.item(warning,0);index=d.table.model().index(warning,0);delegate=d.table.itemDelegate()
    assert item.background().color().name()=='#fff3c4' and delegate.colors(index,True)[0]=='#fff3c4'
    option=QStyleOptionViewItem();option.initFrom(d.table);assert delegate.paint_font(option,True).weight()==QFont.Weight.DemiBold
    wait(qapp,lambda:not d.busy);d.show_preview();wait(qapp,lambda:not d.busy)
    assert '회사 양식' in d.preview.toPlainText() and 'OCR 후보' in d.preview.toPlainText()
    assert m.store.connection.serialize()==before and qapp.palette()==palette


@pytest.mark.parametrize('kind',['jl','gosok'])
def test_closing_transport_choice_and_invalid_dates_preserve_snapshot(qapp,fixture,kind):
    m,v,ds=fixture;before=m.store.connection.serialize();d=ClosingDialog(m.store,m.shipping.workspace,day=QDate(2026,11,15));ds.append(d);d.show();d.choose(kind);wait(qapp,lambda:not d.busy)
    assert d.snapshot['spec'].kind==kind and d.snapshot['rows']
    old=d.snapshot;d.start.setDate(QDate(2027,1,1));d.reload()
    assert d.snapshot is old and not d.preview_button.isEnabled() and '시작일' in d.status.text()
    assert m.store.connection.serialize()==before


@pytest.mark.parametrize('size',[(1100,740),(700,480)])
def test_jl_manual_input_save_failure_retry_and_separate_generated_draft(qapp,fixture,monkeypatch,size):
    m,v,ds=fixture;r=request(m);d=RequestDialog(m.store,r,m.shipping.workspace,copy_owner=m.shipping);ds.append(d);d.show();d.resize(*size);settle(qapp)
    original=jl_storage.read(m.store,r.id)[0];d.version.setCurrentIndex(1);d.body.setPlainText(d.body.toPlainText()+'\n사용자 수기 원문')
    body=d.body.toPlainText();d.inputs['boxes'].setText('48');d.version.setCurrentIndex(0);d.version.setCurrentIndex(1)
    assert d.body.toPlainText()==body and d.inputs['boxes'].text()=='48'
    save=jl_review.save
    def fail(*a,**k):raise ShippingError('합성 수기 저장 실패 · 입력은 유지됩니다.')
    monkeypatch.setattr(jl_review,'save',fail);d.manual_save_button.click();settle(qapp)
    assert d.body.toPlainText()==body and '실패' in d.error.text() and jl_storage.read(m.store,r.id)[0]==original
    monkeypatch.setattr(QMessageBox,'question',lambda *_:QMessageBox.StandardButton.Cancel);d.reject();assert d.isVisible() and d.body.toPlainText()==body
    monkeypatch.setattr(jl_review,'save',save);d.manual_save_button.click();settle(qapp)
    saved=jl_review.read(m.store,r.id)[0];assert saved['manual']['body']==body and jl_storage.read(m.store,r.id)[0]==original
    assert d.property('commonAuxDesign') and (d.width(),d.height())==size
    for b in (d.save_button,d.manual_save_button,d.copy_button):assert inside(d,b)and b.height()>=48
    assert d.preview_pane._aux_scroll.widget().isAncestorOf(d.body)


def test_jl_copy_failure_keeps_receipt_pending_and_originals(qapp,fixture):
    m,v,ds=fixture;r=request(m);old=deepcopy(m.store.get(r.id))
    class Failure:
        def __init__(self,owner,body,callback,parent):self.callback=callback
        def start(self):self.callback(False)
    d=RequestDialog(m.store,r,m.shipping.workspace,copy_factory=Failure,copy_owner=m.shipping);ds.append(d);d.show();d.copy();settle(qapp)
    assert not d.pending and any(t.title=='배차 접수'and t.state=='pending'for t in m.store.get(r.id).tasks)
    assert m.store.get(r.id).items==old.items and m.store.get(r.id).special==old.special
    assert d.body.toPlainText() and d.error.text()


def test_company_choices_and_confirmation_require_explicit_actions(qapp,fixture,monkeypatch):
    m,v,ds=fixture;records=[Shipment(customer='합성 A'),Shipment(customer='합성 B')]
    before=m.store.connection.serialize();d=CompanySelection(records,m.shipping.workspace);ds.append(d);d.show();d.save()
    assert d.selected is None and all(not c.currentData()for c in d.choices)and d.error.text()
    assert m.store.connection.serialize()==before
    c=ConfirmationDialog(m.store,v['j'],m.shipping.workspace);ds.append(c);c.show();c.inputs['note'].setText('저장 전 기사 메모')
    monkeypatch.setattr(QMessageBox,'question',lambda *_:QMessageBox.StandardButton.Cancel);c.reject();assert c.isVisible()
    assert m.store.connection.serialize()==before and c.inputs['note'].text()=='저장 전 기사 메모'


@pytest.mark.parametrize('category',['receipt','slip'])
def test_proof_manager_preserves_attachment_task_and_fixed_actions(qapp,fixture,category):
    m,v,ds=fixture;before=m.store.connection.serialize();d=ProofDialog(m.store,v['a'],category,m.shipping.workspace,ocr_factory=QuietOCR);ds.append(d);d.show();d.resize(700,480);settle(qapp)
    assert d.property('commonAuxDesign')and(d.width(),d.height())==(700,480)
    assert d.ocr.enqueued==[] and m.store.connection.serialize()==before
    assert d._aux_scroll.widget().isAncestorOf(d.table)
    assert inside(d,d.complete_button) and d.complete_button.height()>=48
    d._aux_scroll.ensureWidgetVisible(d.add_button);settle(qapp);assert d.add_button.isVisible()
    d.resize(640,480);settle(qapp)
    for control in (d.review_button,d.retry_button,d.stop_button,d.remove_button):
        d._aux_scroll.ensureWidgetVisible(control);settle(qapp)
        assert d._aux_scroll.viewport().rect().contains(QRect(control.mapTo(d._aux_scroll.viewport(),QPoint()),control.size()))
        assert inside(d,d.complete_button)
    assert m.store.connection.serialize()==before


def test_proof_comparison_raw_memo_and_content_confirmation_stay_separate(qapp,fixture,monkeypatch):
    m,v,ds=fixture;before=deepcopy(m.store.get(v['a'].id));d=ProofReviewDialog(m.store,v['a'].id,v['slip'],m.shipping.workspace);ds.append(d);d.show();panel=d.panel
    raw=deepcopy(panel.data['raw']);panel.note.setPlainText('사용자 검수 메모 <원문>')
    monkeypatch.setattr(QMessageBox,'question',lambda *_:QMessageBox.StandardButton.Cancel);d.reject();assert d.isVisible() and panel.note.toPlainText()
    original=proof_review.confirm
    def fail(*a,**k):raise ShippingError('합성 확인 저장 실패')
    monkeypatch.setattr(proof_review,'confirm',fail);monkeypatch.setattr(QMessageBox,'question',lambda *_:QMessageBox.StandardButton.Yes)
    panel.confirm();assert panel.note.toPlainText()=='사용자 검수 메모 <원문>' and panel.data['raw']==raw
    monkeypatch.setattr(proof_review,'confirm',original);d.reload();panel.confirm();settle(qapp)
    assert m.store.get(v['a'].id).tasks==before.tasks and panel.data['raw']==raw
    assert any(e['note']=='사용자 검수 메모 <원문>'for e in panel.data['events'])


@pytest.mark.parametrize('size',[(1280,840),(700,460)])
def test_queue_keeps_list_roles_fixed_buttons_and_no_automatic_actions(qapp,fixture,size):
    m,v,ds=fixture;ids=[v[k].id for k in ('a','b','c')];before=m.store.connection.serialize()
    d=ProofQueueDialog(m.store,ids,'합성 전체 조건',m.shipping.workspace,ocr_factory=QuietOCR);ds.append(d);d.show();d.category.setCurrentIndex(1);d.resize(*size);settle(qapp)
    assert (d.width(),d.height())==size and d.list.count()==3 and d.identities==tuple(ids)
    for b in (d.confirm_button,d.complete_button,d.previous,d.next):assert inside(d,b)and d.footer.isAncestorOf(b)
    assert d.panel is not None and d.panel.property('commonAuxDesign') and not d.ocr.enqueued
    index=d.list.model().index(1,0);d.list.setCurrentIndex(index);settle(qapp)
    assert d.list.count()==3 and m.store.connection.serialize()==before
    # No selection, style or source view can confirm a file or finish a task.
    assert d.record.id==ids[1] and not d.ocr.enqueued


@pytest.mark.parametrize('mode',['shipping','ocr'])
def test_standalone_keeps_previous_dialog_opt_in_boundary(qapp,assembled,mode):
    m=assembled(mode)
    if mode=='ocr':assert m.backups is None;return
    r=request(m);d=RequestDialog(m.store,r,m.shipping.workspace)
    try:assert not d.property('commonAuxDesign')
    finally:d.done(0);d.deleteLater()
