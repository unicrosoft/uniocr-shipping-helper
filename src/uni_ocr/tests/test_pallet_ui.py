"""Actual synthetic pallet UI lifecycle, save failures and independent actions."""
from contextlib import closing
from copy import deepcopy
import pytest
from PySide6.QtWidgets import QApplication
from shipping_store import ShippingStore,ShippingError
import pallet_ui as ui
from uni_data.reference_data import MASTER_FIELDS
from uni_data.pallets.documents import AJ_FIELDS


@pytest.fixture(scope='module')
def qapp():
    app=QApplication.instance() or QApplication([]);app.setQuitOnLastWindowClosed(False);return app


def seed(s):
    c=s.references.save('customers',dict.fromkeys(MASTER_FIELDS['customers'],'')|dict(name='합성 고객',business_number='0000000000'),state='ready')
    p=s.references.save('places',dict.fromkeys(MASTER_FIELDS['places'],'')|dict(customer_id=c['id'],address='합성 시험로 1',contact='합성 담당',phone='000-0000'),state='ready')
    return c,p


def values():
    return dict.fromkeys(AJ_FIELDS,'')|dict(number='합성 AJ1',pallet_type='아주',sent_day='2026-11-22',quantity='12',direction='출고',sender='합성 발송',destination='합성 수신')


def test_account_and_entry_save_ui_negative_dirty_failure(qapp,tmp_path,monkeypatch):
    monkeypatch.setattr(ui,'confirm',lambda *a:True)
    path=tmp_path/'test.sqlite3'
    with closing(ShippingStore(path)) as s:
        c,p=seed(s);d=ui.AccountEditor(s);d.show();d.company.setCurrentIndex(d.company.findData('jiwoo'));d.customer.setCurrentIndex(d.customer.findData(c['id']));d.place.setCurrentIndex(d.place.findData(p['id']));d.kind.setText('KPP');d.size.setText('1100');d.save();a=d.saved
        assert a and not d.isVisible()
        d=ui.EntryEditor(s,[a],opening=True);d.show();d.account_box.setCurrentIndex(1);d.date.setText('2026-11-01');d.quantity.setText('10');assert d.save_button.isEnabled();d.save();assert d.saved
        e=ui.EntryEditor(s,[a]);e.show();e.account_box.setCurrentIndex(1);e.kind.setCurrentIndex(e.kind.findData('return'));e.date.setText('2026-11-02');e.quantity.setText('11');assert not e.save_button.isEnabled() and '음수' in e.impact.text()
        monkeypatch.setattr(ui,'confirm',lambda *a:False);e.reject();assert e.isVisible() and e.quantity.text()=='11'
        monkeypatch.setattr(ui,'confirm',lambda *a:True);e.quantity.setText('2')
        with monkeypatch.context() as m:
            m.setattr(s.pallets.__class__,'save_entry',lambda *a,**k:(_ for _ in ()).throw(ShippingError('합성 저장 실패')))
            e.save();assert e.isVisible() and e.quantity.text()=='2' and s.pallets.project(a['id'])['balance']==10
        e.save();assert e.saved and s.pallets.project(a['id'])['balance']==8
    with closing(ShippingStore(path)) as s:assert s.pallets.project(a['id'])['balance']==8


def test_aj_draft_formal_quantity_confirm_and_original_values(qapp,tmp_path,monkeypatch):
    monkeypatch.setattr(ui,'confirm',lambda *a:True)
    with closing(ShippingStore(tmp_path/'test.sqlite3')) as s:
        d=ui.AJEditor(s);d.show();d.inputs['memo'].setText('미확인 원문');d.save();assert d.saved['state']=='draft'
        e=ui.AJEditor(s,d.saved);e.show();e.why.setText('합성 임시 보완');e.save()
        assert e.saved['state']=='draft' and e.saved['fields']['memo']=='미확인 원문'
        e=ui.AJEditor(s,e.saved);e.show();e.why.setText('합성 정식 전환')
        for k,v in values().items():e.inputs[k].setText(v)
        e.company.setCurrentIndex(e.company.findData('jiwoo'));e.save();doc=e.saved;assert doc['state']=='ready'
        a=ui.ActionDialog('기재 수량 검수',quantity=True);a.handler=lambda x:s.pallets.confirm_document(doc['id'],doc['revision'],x.qty.text());a.show();a.qty.setText('1O');a.submit();assert a.isVisible() and a.qty.text()=='1O'
        a.qty.setText('12');a.submit();assert a.saved['review']['quantity']=='12' and a.saved['actual'] is None
        assert not s.list() and not s.pallets.entries()


def test_page_filters_scope_unknown_dates_and_no_automatic_navigation(qapp,tmp_path):
    with closing(ShippingStore(tmp_path/'test.sqlite3')) as s:
        c,pl=seed(s);a=s.pallets.create_account('jiwoo',c['id'],pl['id'],'KPP','1100')
        s.pallets.save_entry(a['id'],'opening','2026-11-01','10')
        s.pallets.save_document(values(),company_id='jiwoo',state='ready');s.pallets.save_document({'number':'별도 날짜 미정'})
        p=ui.PalletPage(s);p.resize(1920,1000);p.show();qapp.processEvents()
        assert p.aj_table.rowCount()==2 and p.account_table.rowCount()==1
        p.start.setText('2026-12-01');p.reload();assert p.aj_table.rowCount()==1 and p.aj_rows[0]['fields']['number']=='별도 날짜 미정'
        p.query.setText('없는 자료');assert p.aj_table.rowCount()==0 and p.aj_detail.text()=='조회된 내용이 없습니다.'
        p.tabs.setCurrentIndex(1);p.reload();assert p.tabs.currentIndex()==1
        p.resize(640,600);qapp.processEvents();assert p.kpp_split.orientation().name=='Vertical'
        p.close()


def test_reclassification_keeps_prior_history_and_current_balances(qapp,tmp_path,monkeypatch):
    monkeypatch.setattr(ui,'confirm',lambda *a:True)
    with closing(ShippingStore(tmp_path/'test.sqlite3')) as s:
        c,pl=seed(s);a=s.pallets.create_account('jiwoo',c['id'],pl['id'],'KPP','1100')
        e=s.pallets.save_entry(a['id'],'opening','2026-11-01','10')
        editor=ui.AccountEditor(s,record=a);editor.show();editor.why.setText('복원 후 수동 연결 확인');editor.save()
        assert editor.saved['revision']==2 and s.pallets.entry(e['id'])['account_snapshot']['revision']==1
        assert s.pallets.project(a['id'])['balance']==10


def test_retained_originals_are_accessible_for_both_aj_and_kpp(qapp,tmp_path,monkeypatch):
    from io import BytesIO
    from PIL import Image
    from hashlib import sha256
    from uni_data.proof_files import ProofFile
    from PySide6.QtWidgets import QListWidget,QPushButton
    out=BytesIO();Image.new('RGB',(30,30),'white').save(out,format='PNG');raw=out.getvalue();file=ProofFile('합성 원본.png','image/png',raw,sha256(raw).hexdigest())
    with closing(ShippingStore(tmp_path/'test.sqlite3')) as s:
        c,pl=seed(s);a=s.pallets.create_account('jiwoo',c['id'],pl['id'],'KPP','1100')
        entry=s.pallets.save_entry(a['id'],'opening','2026-11-01','1',files=[file]);doc=s.pallets.save_document({'memo':'합성'},files=[file])
        for record in (entry,doc):
            f=s.pallets.files(record['id'])[0];s.pallets.retire_file(record['id'],f['id'],f['revision'],why='사용 해제 시험')
            d=ui.originals_dialog(s,record['id']);d.show();listing=d.findChild(QListWidget);assert '사용 해제 / 보존' in listing.item(0).text();listing.setCurrentRow(0)
            path=tmp_path/(record['id']+'.png');monkeypatch.setattr(ui.QFileDialog,'getSaveFileName',lambda *a,**k:(str(path),''))
            next(b for b in d.findChildren(QPushButton) if b.text()=='선택 원본 사본 저장').click()
            assert path.read_bytes()==raw;d.reject()
