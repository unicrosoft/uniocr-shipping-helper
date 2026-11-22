from copy import deepcopy
from decimal import Decimal
import pytest
from preview_model import PreviewModel,boxes,money


def test_rowwise_loading_sums_without_pooling_leftovers():
    m=PreviewModel();s=m.summary()
    assert (s['boxes'],s['pallets'],s['loose'])==(145,2,25)
    assert s['groups']=={'unknown':Decimal('1615000')}
    m.lines[1]['item']['quantity']='25';m.confirm(1,'8000','','',False)
    assert (m.summary()['pallets'],m.summary()['loose'])==(1,50)


def test_current_price_change_does_not_mutate_saved_or_applied_values():
    m=PreviewModel('changed');before=deepcopy(m.saved)
    assert m.current_candidate(0)['amount']=='20000'
    assert m.lines[0]['binding']['applied']['unit_price']=='15000'
    assert m.summary()['groups']['unknown']==Decimal('1615000')
    assert m.saved==before and not m.dirty()


def test_current_candidate_apply_is_not_confirmation_or_save():
    m=PreviewModel('changed');before=deepcopy(m.saved)
    value=m.set_current_candidate(0);m.set_draft(0,value,'','',False)
    assert m.state(0)!='행 검수 완료' and m.saved==before
    m.confirm(0,value,'','',False)
    assert m.lines[0]['binding']['applied']['final']=='1300000' and m.saved==before
    m.save();assert m.saved!=before


def test_manual_values_survive_quantity_change_until_explicit_confirmation():
    m=PreviewModel('manual');assert m.draft(0)[:2]==('14000','900000')
    assert m.state(0)=='입력 변경 · 계산 확인'
    assert m.lines[0]['binding']['applied']['boxes']==65
    assert m.summary()['pending']==1
    m.confirm(0,*m.draft(0),True)
    assert m.lines[0]['binding']['applied']['boxes']==70
    assert m.lines[0]['binding']['applied']['calculated']=='980000'
    assert m.lines[0]['binding']['applied']['final']=='900000'
    assert m.plan_override['pallets']==3
    assert not m.plan_is_current()


def test_unknown_and_legacy_data_remain_uninterpreted():
    m=PreviewModel('legacy');before=deepcopy(m.lines)
    assert m.summary()['pending']==1
    with pytest.raises(ValueError):boxes(m.lines[0]['item'])
    m.save();assert m.lines==before and m.saved['lines'][0]['item']['quantity']=='2박스+낱개3'
    missing=PreviewModel('missing');assert missing.summary()['loading_pending']==1 and missing.summary()['pending']==1


def test_exact_decimal_and_zero_distinct_from_missing():
    m=PreviewModel();assert m.proposal(0,'15000.125')['calculated']=='975008.125'
    assert m.proposal(0,'0')['final']=='0'
    with pytest.raises(ValueError):m.proposal(0,'')
    m.edit(0,'quantity','0');assert m.proposal(0,'15000')['boxes']==0


def test_mixed_tax_and_customer_change_do_not_guess():
    m=PreviewModel('mixed');assert set(m.summary()['groups'])=={'included','excluded'}
    c=PreviewModel('customer');assert c.current_candidate(0) is None and c.summary()['pending']==2
    before=deepcopy(c.lines[0]['binding']['applied'])
    with pytest.raises(ValueError):c.confirm(0,'15000','','',False)
    assert c.lines[0]['binding']['applied']==before


def test_row_identity_and_full_undo_preserve_sources():
    m=PreviewModel('manual');saved=deepcopy(m.lines);m.reorder([1,0])
    assert m.lines[1]['key']==saved[0]['key'] and m.lines[1]['binding']==saved[0]['binding']
    m.remove(1);m.undo();assert m.lines[1]==saved[0]


def test_save_error_and_pending_inputs_are_retained():
    m=PreviewModel('changed');before=deepcopy(m.saved)
    m.set_draft(0,'미정','직접 확인','미저장 검수 메모',False);draft=m.value()
    m.fail_save=True
    with pytest.raises(OSError):m.save()
    assert m.value()==draft and m.saved==before
    m.fail_save=False;m.save();assert m.saved['lines'][0]['pending_input']['note']=='미저장 검수 메모'


def test_product_picker_has_no_automatic_selection(qapp):
    from preview import Preview,ProductPicker
    w=Preview('unlinked');d=ProductPicker(w)
    assert d.selected is None and not d.apply.isEnabled()
    d.list.setCurrentCell(0,0);assert d.apply.isEnabled()
    before=deepcopy(w.model.value());d.reject();assert w.model.value()==before
    w.hide()


def test_ui_row_apply_memory_save_and_original_independence(qapp):
    from preview import Preview
    w=Preview('normal');w.show();qapp.processEvents()
    original=deepcopy(w.model.lines[0]['original'])
    w.quantity.setText('70');w.unit_price.setText('14000');w.amount.setText('900000');w.note.setText('합성 정정')
    assert w.model.state(0)!='행 검수 완료' and w.model.saved is None
    w.confirm_button.click();assert w.model.saved is None
    w.save_button.click();assert w.model.saved['lines'][0]['binding']['applied']['final']=='900000'
    assert w.model.lines[0]['original']==original
    w.hide()


def test_ui_unsaved_close_and_scenario_protection(qapp,monkeypatch):
    import preview
    w=preview.Preview('changed');w.show();qapp.processEvents();w.note.setText('저장 전 메모')
    monkeypatch.setattr(preview,'ask',lambda *a:False);w.close();assert w.isVisible()
    w.scenario.setCurrentIndex(w.scenario.findData('legacy'))
    assert w.previous_scenario=='changed' and w.note.text()=='저장 전 메모'
    w.model.fail_save=True;w.save();assert w.note.text()=='저장 전 메모' and '유지' in w.notice.text()
    monkeypatch.setattr(preview,'ask',lambda *a:True);w.close()


def test_ui_current_price_comparison_keeps_manual_amount(qapp):
    from preview import Preview,PriceComparison
    w=Preview('manual');w.model.prices['demo-a']['amount']='20000';w.load_row()
    d=PriceComparison(w);d.take_candidate()
    assert w.unit_price.text()=='20000' and w.amount.text()=='900000'
    assert w.model.lines[0]['binding']['applied']['unit_price']=='14000'
    w.hide()
