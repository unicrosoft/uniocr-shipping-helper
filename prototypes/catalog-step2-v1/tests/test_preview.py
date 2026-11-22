from copy import deepcopy
import pytest
from catalog_preview import MemoryCatalog,Workspace,Editor,ImportReview,PreviewWindow


def dispose(qapp,*widgets):
    for w in widgets:w.done(0) if isinstance(w,(Editor,ImportReview)) else w.close();w.deleteLater()
    qapp.processEvents()


def test_save_then_reedit_keeps_all_groups_and_other_product(qapp):
    m=MemoryCatalog();other=deepcopy(m.products[1]);d=Editor(m,'products',0)
    d.inputs['name'].setText('수정한 합성 제품');d.inputs['formtec'].setText('원래 파일명 그대로')
    d.inputs['loading'].setText('');d.save()
    assert m.products[1]==other and len(m.history)==1
    again=Editor(m,'products',0)
    assert again.inputs['name'].text()=='수정한 합성 제품' and again.inputs['loading'].text()==''
    assert again.inputs['formtec'].text()=='원래 파일명 그대로'
    dispose(qapp,d,again)


def test_save_failure_and_retry_keeps_typed_value_and_history(qapp):
    m=MemoryCatalog();d=Editor(m,'products',0);before=deepcopy(m.products)
    d.inputs['spec'].setText('긴 규격 · 임시 입력');m.fail_next=True;d.save()
    assert m.products==before and not m.history and d.inputs['spec'].text()=='긴 규격 · 임시 입력'
    assert '저장하지 못했습니다' in d.notice.text()
    d.save();assert m.products[0]['spec']=='긴 규격 · 임시 입력'
    dispose(qapp,d)


def test_unsaved_editor_and_main_close_veto(qapp,monkeypatch):
    import catalog_preview
    w=PreviewWindow();w.show();d=Editor(w.page.model,'products',0,w.page);w.page.editor=d;d.show();qapp.processEvents()
    d.inputs['name'].setText('미저장');monkeypatch.setattr(catalog_preview,'ask',lambda *a:False)
    d.reject();assert d.isVisible()
    w.close();assert w.isVisible() and d.inputs['name'].text()=='미저장'
    w.page.tabs.setCurrentIndex(1);assert w.page.current==0
    w.page.editor=None;dispose(qapp,d,w)


def test_empty_query_clears_selection_and_blank_draft_is_not_saved(qapp):
    w=Workspace();w.query.setText('없는 제품');assert w.selected() is None and not w.edit_button.isEnabled()
    assert w.detail.toPlainText()=='조회된 내용이 없습니다.'
    d=Editor(w.model,'products');before=deepcopy(w.model.products);d.save()
    assert w.model.products==before and '빈 자료' in d.notice.text()
    dispose(qapp,d,w)


def test_price_zero_and_missing_are_distinct_and_products_unchanged(qapp):
    m=MemoryCatalog();before=deepcopy(m.products);d=Editor(m,'prices',0)
    d.inputs['amount'].setText('0');d.save()
    assert m.prices[0]['amount']=='0' and m.products==before
    d2=Editor(m,'prices',0);d2.inputs['amount'].setText('');d2.save()
    assert m.prices[0]['amount']=='' and m.prices[0]['tax']=='미확인'
    dispose(qapp,d,d2)


def test_import_requires_explicit_mapping_target_and_confirmation(qapp,monkeypatch):
    import catalog_preview
    m=MemoryCatalog();d=ImportReview(m);before=deepcopy(m.products)
    assert not d.apply.isEnabled()
    d.grid.setCurrentCell(0,0);d.mappings['제품명'].setCurrentIndex(1);d.mappings['규격'].setCurrentIndex(2)
    d.target.setCurrentIndex(2);assert not d.apply.isEnabled()
    d.confirmed.setChecked(True);assert d.apply.isEnabled()
    monkeypatch.setattr(catalog_preview,'ask',lambda *a:False);d.apply_row();assert m.products==before
    monkeypatch.setattr(catalog_preview,'ask',lambda *a:True);d.apply_row()
    assert m.products[1]==before[1] and len(m.history)==1 and not d.apply.isEnabled()
    d.confirmed.setChecked(True);assert not d.apply.isEnabled()
    dispose(qapp,d)


def test_import_failure_keeps_selection_and_earlier_records(qapp,monkeypatch):
    import catalog_preview
    m=MemoryCatalog();before=deepcopy(m.products);d=ImportReview(m)
    d.grid.setCurrentCell(0,0);d.mappings['제품명'].setCurrentIndex(1);d.mappings['규격'].setCurrentIndex(2)
    d.target.setCurrentIndex(2);d.confirmed.setChecked(True);m.fail_next=True
    monkeypatch.setattr(catalog_preview,'ask',lambda *a:True);d.apply_row()
    assert m.products==before and not m.history and not d.applied_rows
    assert d.apply.isEnabled() and '반영하지 못했습니다' in d.notice.text()
    d.apply_row();assert len(m.history)==1 and not d.apply.isEnabled()
    dispose(qapp,d)


@pytest.mark.parametrize('row',[1,2,3])
def test_unimplemented_incomplete_formula_rows_do_not_pretend_to_import(qapp,row):
    d=ImportReview(MemoryCatalog());d.mappings['제품명'].setCurrentIndex(1);d.mappings['규격'].setCurrentIndex(2)
    d.target.setCurrentIndex(1);d.grid.setCurrentCell(row,0);d.confirmed.setChecked(True)
    assert not d.apply.isEnabled() and '전체 매핑/행 검수는 승인 후' in d.comparison.toPlainText()
    dispose(qapp,d)


@pytest.mark.parametrize('size',[(1920,1009),(960,650)])
def test_shell_bottom_actions_reachable(qapp,size):
    from PySide6.QtCore import QRect,QPoint
    w=Workspace();w.resize(*size);w.show();qapp.processEvents()
    assert w.width()==size[0]
    for control in (w.add,w.import_button,w.edit_button,w.toggle_button,w.history_button):
        assert w.rect().contains(QRect(control.mapTo(w,QPoint()),control.size()))
    dispose(qapp,w)
