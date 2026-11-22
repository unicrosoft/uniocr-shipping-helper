from copy import deepcopy
import importlib,sys
import pytest
from PySide6.QtCore import Qt,QPoint
from PySide6.QtTest import QTest
from model import PreviewState,ProposalError,DAY,numbers,total,basis
from preview import PreviewWindow,SalesEditor,SourcePicker,inside
import preview


def settle(app):
    for _ in range(4):app.processEvents();QTest.qWait(15)


def test_manual_sales_date_and_whole_shipment():
    s=PreviewState();d=s.candidate('f');assert d['day']==''and len(d['lines'])==len(s.sources['f']['lines'])
    with pytest.raises(ProposalError,match='판매일'):s.save(d,confirm=True)
    d['day']=DAY;r=s.save(d,confirm=True);assert r['state']=='confirmed'and s.sources['f']['loading']=='2026-11-24'


def test_draft_with_unknown_quantity_preserved():
    s=PreviewState();d=deepcopy(s.records[2]);before=deepcopy(d['lines']);r=s.save(d)
    assert r['lines']==before and r['day']==''and r['state']=='draft'
    r['day']=DAY
    with pytest.raises(ProposalError,match='박스'):s.save(r,confirm=True)


@pytest.mark.parametrize('raw',['','2박스+낱개3','1O','-1','1.5'])
def test_unknown_quantities_never_interpreted(raw):
    d=PreviewState().candidate('f');d['lines'][0]['quantity']=raw
    with pytest.raises(ProposalError):numbers(d['lines'][0])


def test_snapshot_manual_price_and_separate_tax_groups():
    s=PreviewState();r=s.records[0];old=deepcopy(r)
    s.current_prices['합성 종이컵 A']='999999';s.sources['a']['memo']='메모만 변경'
    assert r==old and not s.source_changes(r)
    assert numbers(r['lines'][0])==('910000','900000')
    result=s.summary(s.query());assert result==dict(count=3,boxes=195,groups={('합성 우리 업체 A','excluded'):'2000000',('합성 우리 업체 A','included'):'360000'})
    assert 'grand_total'not in result


def test_source_change_keeps_old_sales_and_only_flags_relevant_values():
    s=PreviewState();r=s.records[3];old=deepcopy(r)
    assert s.source_changes(r)==['품목·수량·출고 계산 변경']and r==old
    r['source_basis']=basis(s.sources['d']);assert not s.source_changes(r)and r['lines'][0]['quantity']=='20'


def test_correction_reason_and_old_revision_preserved():
    s=PreviewState();old=deepcopy(s.records[0]);d=deepcopy(old);d['lines'][0]['manual_amount']='950000'
    with pytest.raises(ProposalError,match='사유'):s.save(d,confirm=True)
    r=s.save(d,confirm=True,why='직접 금액 확인');assert r['history'][0]==old['history'][0]
    assert r['history'][-1]['lines'][0]['manual_amount']=='950000'and old['lines'][0]['manual_amount']=='900000'


def test_cancel_retains_sources_other_records_and_history():
    s=PreviewState();sources=deepcopy(s.sources);r=s.records[0];before=deepcopy(r['history'])
    with pytest.raises(ProposalError):s.cancel(r['id'],'')
    s.cancel(r['id'],'중복 확인');assert r['state']=='cancelled'and r['history'][:-1]==before and s.sources==sources
    assert s.summary(s.query())['count']==2 and s.summary(s.query())['groups'][('합성 우리 업체 A','excluded')]=='300000'


def test_duplicate_source_and_confirmed_downgrade_blocked():
    s=PreviewState();d=s.candidate('a');d['day']=DAY
    with pytest.raises(ProposalError,match='이력'):s.save(d,confirm=True)
    with pytest.raises(ProposalError,match='정정 확정'):s.save(deepcopy(s.records[0]),why='확인')


def test_failed_save_is_atomic_and_inputs_remain():
    s=PreviewState();d=s.candidate('f');d['day']=DAY;before=deepcopy(s.records);s.fail_save=True
    with pytest.raises(ProposalError,match='입력'):s.save(d,confirm=True)
    assert s.records==before and d['day']==DAY


def test_large_exact_decimal():
    d=PreviewState().candidate('f')['lines'][0];d['quantity']='9'*45;d['unit_price']='0.01'
    assert numbers(d)[1]=='9'*43+'.99'
    assert total(['0.1','0.2'])=='0.3'


def test_filters_and_empty_and_sales_date_independence():
    s=PreviewState();assert len(s.query(undated=False))==4
    assert len(s.query(state='confirmed'))==3
    assert not s.query(text='없는 거래처')
    assert len(s.query(company='합성 우리 업체 B'))==1


def test_picker_explicit_selection_and_duplicate_reason(qapp):
    s=PreviewState();d=SourcePicker(s);d.show();settle(qapp);assert not d.take.isEnabled()and d.chosen is None
    d.list.setCurrentCell(0,0);settle(qapp);assert not d.take.isEnabled()and'이력'in d.notice.text()
    d.list.setCurrentCell(5,0);settle(qapp);d.take.click();assert d.chosen['source']=='f'and d.chosen['day']==''
    assert s.linked('f')is None;d.deleteLater()


def test_editor_date_unknown_then_manual_confirm_and_unsaved_cancel(qapp,monkeypatch):
    s=PreviewState();e=SalesEditor(s,s.candidate('f'));e.show();settle(qapp)
    assert not e.confirm.isEnabled()and e.day_stack.currentIndex()==0
    e.known.setChecked(True);settle(qapp);assert e.confirm.isEnabled()and e.day_stack.currentIndex()==1
    e.memo.setPlainText('보존할 메모');before=e.value();monkeypatch.setattr(preview,'ask',lambda *_:False)
    e.reject();assert e.isVisible()and e.value()==before and s.linked('f')is None
    e.done(0);e.deleteLater()


def test_editor_actual_save_failure_retry(qapp,monkeypatch):
    s=PreviewState();e=SalesEditor(s,s.candidate('f'));e.show();e.known.setChecked(True);e.memo.setPlainText('실패 후에도 보존')
    monkeypatch.setattr(preview,'ask',lambda *_:True);s.fail_save=True;e.confirm.click();settle(qapp)
    assert e.saved is None and e.memo.toPlainText()=='실패 후에도 보존'and e.isVisible()
    s.fail_save=False;e.confirm.click();assert e.saved['state']=='confirmed'and e.saved['memo']=='실패 후에도 보존'
    assert e.saved['lines']==s.sources['f']['lines'];e.deleteLater()


def test_confirmation_recheck_keeps_user_sales_values(qapp,monkeypatch):
    s=PreviewState();e=SalesEditor(s,s.records[3]);e.show();e.reason.setText('현재 출고와 직접 대조')
    monkeypatch.setattr(preview,'ask',lambda *_:True);before=e.value()['lines'];e.recheck.click()
    assert not s.source_changes(e.value())and e.value()['lines']==before
    assert s.source_changes(s.records[3]);e.done(0);e.deleteLater()


def test_main_list_selection_filter_totals_no_writes(qapp):
    w=PreviewWindow();w.show();settle(qapp);p=w.page;before=deepcopy(w.state.records)
    assert p.list.rowCount()==5 and p.count.text()=='3건'and p.boxes.text()=='195박스'
    p.list.setCurrentCell(3,0);settle(qapp);assert'원출고 변경'in p.warning.text()
    assert w.state.records==before
    p.query.setText('없는 합성 거래처');settle(qapp);assert p.empty.isVisible()and p.empty.text()=='조회된 내용이 없습니다.'and not p.edit.isEnabled()
    w.close();w.deleteLater()


def test_fixed_editor_actions_and_long_memo(qapp):
    s=PreviewState();e=SalesEditor(s,s.candidate('f'));e.show();e.resize(1200,760);e.memo.setPlainText('긴 메모 '*2000);settle(qapp)
    assert inside(e,e.back)and inside(e,e.confirm)and e.confirm.height()>=48
    e.body_scroll.verticalScrollBar().setValue(e.body_scroll.verticalScrollBar().maximum());settle(qapp)
    assert inside(e,e.confirm)and e.memo.toPlainText()=='긴 메모 '*2000;e.done(0);e.deleteLater()


def test_no_database_network_or_product_imports():
    with pytest.raises(AssertionError):importlib.import_module('sqlite3')
    with pytest.raises(PermissionError):sys.audit('sqlite3.connect','not-a-real-file.db')
    with pytest.raises(PermissionError):sys.audit('socket.connect',None,None)
    assert not any(k in sys.modules for k in ('shipping_store','uni_data','onnxruntime','rapidocr','desktop_composition'))


def test_company_subtotals_are_not_merged():
    s=PreviewState();d=s.candidate('f');d.update(day=DAY,company='합성 우리 업체 B');s.save(d,confirm=True)
    g=s.summary(s.query())['groups'];assert g[('합성 우리 업체 A','excluded')]=='2000000'and g[('합성 우리 업체 B','excluded')]=='150000'


def test_recheck_old_and_new_bases_remain_in_revisions():
    s=PreviewState();r=s.records[3];old=deepcopy(r['history'][0]['values']);d=deepcopy(r);d['source_basis']=basis(s.sources['d']);d['memo']='새 확인 메모'
    v=s.save(d,confirm=True,why='현재 자료 확인');assert v['history'][0]['values']==old
    assert v['history'][-1]['values']['source_basis']!=old['source_basis']and v['history'][-1]['values']['memo']=='새 확인 메모'


def test_cancelled_record_reactivation_is_not_silently_implemented():
    s=PreviewState()
    with pytest.raises(ProposalError,match='별도 검토'):s.save(deepcopy(s.records[-1]),confirm=True,why='다시 처리')
