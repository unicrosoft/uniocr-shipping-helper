from dataclasses import asdict,replace
import pytest
from PySide6.QtCore import Qt,QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QDialog,QMessageBox
from shipping_store import Shipment,Item
from shipping_ui import ShipmentEditor
from request_review import RequestReview
from test_request_document import packet

def close(dialog,qapp):
    dialog.done(QDialog.DialogCode.Rejected);dialog.deleteLater();qapp.processEvents()

def active(dialog,qapp):
    dialog.show();dialog.raise_();dialog.activateWindow()
    assert QTest.qWaitForWindowActive(dialog,3000)
    qapp.processEvents()

def record(store,**changes):
    return store.save(Shipment(customer='합성 거래처',shipping_company='jiwoo',**changes))

def review(store,owner,source=None):
    return RequestReview(store,source or packet(['거래처: 합성 거래처','상차지: 합성 상차장',
        '상차일: 2026-11-10','하차일: 2026-11-11','도착요청시간: 오전 중',
        '품목: 품목A 수량: 12 단위: 박스','품목: 품목B 수량: 7 단위: 박스']),owner)

def test_choices_are_explicit_read_only_field_specific_and_undoable(store,owner,qapp):
    original=record(store,loading_place='합성 상차장',vehicle='1톤 카고',dispatch_note='수작업 요청')
    store.approve_dictionary('customer','승인 표현','승인 거래처')
    store.approve_dictionary('destination','승인 하차 표현','승인 하차지')
    from editor_assistance import choices
    before=store.connection.total_changes
    values=choices(store)
    assert ('승인 거래처','사용자 승인 사전') in values['customer']
    assert ('승인 하차지','사용자 승인 사전') in values['unloading_place']
    d=ShipmentEditor(store,Shipment(),owner)
    try:
        assert asdict(d.value())==asdict(d.record)
        d.inputs['customer'].setText('직접 입력')
        action=d.assistance.buttons['customer'].menu().actions()[0];action.trigger()
        assert d.inputs['customer'].text()==original.customer and not d.inputs['loading_place'].text()
        d.inputs['customer'].undo();assert d.inputs['customer'].text()=='직접 입력'
        assert store.connection.total_changes==before and store.get(original.id)==original
    finally:close(d,qapp)

def test_cancelled_and_trashed_values_are_not_suggested(store):
    a=record(store,loading_place='취소 상차지');a.status='cancelled';a.cancel_reason='합성';store.save(a)
    b=record(store,loading_place='휴지통 상차지');store.set_trashed(b.id,b.version,True)
    from editor_assistance import choices
    assert not choices(store)['loading_place']

def test_item_add_remove_restore_preserves_all_five_columns(store,owner,qapp):
    item=Item('품목','1O','박스','규격 원문','비고 원문')
    d=ShipmentEditor(store,Shipment(items=[item]),owner)
    try:
        active(d,qapp);d.tabs.setCurrentIndex(1);d.items.setCurrentCell(0,1);d.items.setFocus()
        QTest.keyClick(d.items,Qt.Key.Key_Delete,Qt.KeyboardModifier.AltModifier)
        assert d.items.rowCount()==0 and d.undo_item_button.isEnabled()
        d.undo_item_button.click()
        assert d.value().items==[item]
        d.add_item_button.click();qapp.processEvents()
        assert d.items.rowCount()==2 and d.items.currentRow()==1 and d.items.currentColumn()==0
    finally:close(d,qapp)

def test_ctrl_s_commits_table_quantity_and_unknown_dates_remain_unknown(store,owner,qapp):
    d=ShipmentEditor(store,Shipment(customer='합성',shipping_company='jiwoo',items=[Item('품목','1','박스')]),owner)
    try:
        active(d,qapp);d.tabs.setCurrentIndex(1);d.items.setCurrentCell(0,1);d.items.editItem(d.items.item(0,1))
        edit=d.focusWidget();QTest.keyClick(edit,Qt.Key.Key_A,Qt.KeyboardModifier.ControlModifier);QTest.keyClicks(edit,'123')
        QTest.keyClick(edit,Qt.Key.Key_S,Qt.KeyboardModifier.ControlModifier);qapp.processEvents()
        assert d.saved and d.saved.items[0].quantity=='123'
        assert not d.saved.loading_date and not d.saved.loading_time and not d.saved.unloading_date
        assert store.get(d.saved.id).items[0].quantity=='123'
    finally:close(d,qapp)

def test_existing_required_company_customer_remain_required(store,owner,qapp):
    d=ShipmentEditor(store,Shipment(),owner)
    try:
        d.assistance.save();assert d.saved is None and d.error.text()
        assert store.list()==[]
    finally:close(d,qapp)

def test_fields_mark_source_without_changing_copy_selection_or_original(store,owner,qapp):
    source=packet(['거래처: 합성상사','수신인: 합성수신','상차일: 2026-11-10'])
    d=review(store,owner,source)
    try:
        active(d,qapp);nav=d.review_assistance;view=d.evidence.view
        view.select([0]);selected=set(view.selected);before=store.connection.total_changes
        nav.focus('recipient');qapp.processEvents()
        assert nav.markers and view.selected==selected and d.packet==source
        d.inputs['recipient'].setText('직접 수정');assert '수정값' in nav.comparison.toPlainText()
        assert '합성수신' in nav.comparison.toPlainText()
        assert store.connection.total_changes==before
    finally:close(d,qapp)

def test_source_selection_links_field_without_stealing_copy_focus(store,owner,qapp):
    d=review(store,owner,packet(['거래처: 합성상사','수신인: 합성수신']))
    try:
        active(d,qapp);view=d.evidence.view;view.setFocus()
        i=next(i for i,w in enumerate(view.words) if w.text=='합성수신');view.select([i])
        nav=d.review_assistance
        assert nav.related.currentData()=='recipient' and view.hasFocus()
        assert d.inputs['recipient'].text()=='합성수신'
        d.evidence.copy_selection();assert owner.copied=='합성수신'
        nav.jump.click();assert d.focusWidget() is d.inputs['recipient']
    finally:close(d,qapp)

def test_low_confidence_and_unclassified_queue_keyboard_does_not_confirm_or_fill(store,owner,qapp):
    source=packet(['거래처: 합성상사','상차일: 2026-11-10'])
    page=source.sources[0].pages[0]
    words=tuple(replace(w,confidence=.2) if w.text=='합성상사' else w for w in page.words)
    source=replace(source,sources=(replace(source.sources[0],pages=(replace(page,words=words),)),))
    d=review(store,owner,source)
    try:
        active(d,qapp);nav=d.review_assistance;before=asdict(d.value())
        assert any('신뢰도' in nav.issues.itemText(i) for i in range(nav.issues.count()))
        d.inputs['customer'].setFocus();QTest.keyClick(d.inputs['customer'],Qt.Key.Key_F6)
        assert nav.current_key and asdict(d.value())==before and not d.assignments
        QTest.keyClick(d.focusWidget(),Qt.Key.Key_F6,Qt.KeyboardModifier.ShiftModifier)
        assert asdict(d.value())==before and d.packet==source
    finally:close(d,qapp)

def test_multi_page_field_link_and_source_mode_do_not_apply_candidate(store,owner,qapp):
    source=packet(['거래처: 합성A'],extra=(['하차지: 합성하차장'],),original=['처음 OCR'])
    d=review(store,owner,source)
    try:
        active(d,qapp);d.review_assistance.focus('unloading_place')
        assert d.evidence.pages.currentIndex()==1 and d.review_assistance.markers
        d.evidence.mode.setCurrentIndex(d.evidence.mode.findData(1))
        assert not d.review_assistance.markers and d.packet==source and not d.assignments
    finally:close(d,qapp)

def test_review_items_and_unsaved_cancel_remain_preserved(store,owner,qapp,monkeypatch):
    d=review(store,owner)
    try:
        active(d,qapp);before=asdict(d.value());d.inputs['customer'].setText('미저장')
        monkeypatch.setattr(QMessageBox,'question',lambda *a: QMessageBox.StandardButton.Cancel)
        d.reject();assert d.isVisible() and d.inputs['customer'].text()=='미저장' and store.list()==[]
        assert len(d.value().items)==len(before['items'])==2
    finally:close(d,qapp)

def test_source_item_moves_to_matching_row_not_previously_selected_row(store,owner,qapp):
    d=review(store,owner)
    try:
        active(d,qapp);d.items.setCurrentCell(0,0)
        view=d.evidence.view;view.fit_page();view.setFocus()
        transform=view.transform();scroll=(view.horizontalScrollBar().value(),view.verticalScrollBar().value())
        i=next(i for i,w in enumerate(view.words) if w.text=='품목B');view.select([i])
        assert d.review_assistance.related.count()==1
        assert d.items.currentRow()==1 and view.hasFocus() and d.tabs.currentIndex()==1
        assert view.transform()==transform and (view.horizontalScrollBar().value(),view.verticalScrollBar().value())==scroll
        assert d.value().items[0].name=='품목A' and d.value().items[1].quantity=='7'
    finally:close(d,qapp)

def test_source_repeated_quantity_offers_rows_without_guessing(store,owner,qapp):
    d=review(store,owner,packet(['품목: 품목A 수량: 7 단위: 박스','품목: 품목B 수량: 7 단위: 박스']))
    try:
        active(d,qapp);view=d.evidence.view
        i=next(i for i,w in enumerate(view.words) if w.text=='7');view.select([i])
        nav=d.review_assistance
        assert nav.related.count()==2
        assert {nav.related.itemData(n,Qt.ItemDataRole.UserRole+1) for n in range(2)}=={0,1}
        nav.related.setCurrentIndex(1);nav.jump_related();assert d.items.currentRow()==1
    finally:close(d,qapp)

def test_manual_designation_changes_only_link_not_initial_archive(store,owner,qapp):
    source=packet(['거래처: 합성상사','수신인: 원문수신'])
    d=review(store,owner,source)
    try:
        active(d,qapp);view=d.evidence.view
        selected=next(i for i,w in enumerate(view.words) if w.text=='합성상사')
        view.select([selected]);d.target.setCurrentIndex(d.target.findData('recipient'));d.assign_selection()
        d.review_assistance.focus('recipient')
        assert len(d.review_assistance.markers)==1
        assert d.classification_source['proposed']['recipient']=='원문수신' and d.packet==source
        assert d.inputs['recipient'].text()=='합성상사'
    finally:close(d,qapp)

def test_row_scoped_review_never_marks_another_shipment_row(store,owner,qapp):
    from test_request_split import dispatch_form
    from request_split import classify_many,registration_evidence
    source=dispatch_form(merged=False);drafts=classify_many(source)
    pairs=[(replace(d.record,shipping_company='jiwoo'),registration_evidence(source,d)) for d in drafts]
    saved=store.register_requests(pairs)
    archive=store.request_evidence(saved[2].id)
    archived_packet=archive['packet']
    d=RequestReview(store,archive['packet'],owner,record=saved[2],archive=archive)
    try:
        active(d,qapp);nav=d.review_assistance;nav.focus('item_name')
        raw=nav.comparison.toPlainText()
        assert '합성제품3' in raw and '합성제품1' not in raw
        assert d.evidence.row_focus.location.row==3 and d.packet==archived_packet
        # Existing registration remaps source identities for each archived shipment.
        assert d.packet.sources[0].data==source.sources[0].data
        assert d.packet.sources[0].pages[0].words==source.sources[0].pages[0].words
        assert d.packet.sources[0].pages[0].original_words==source.sources[0].pages[0].original_words
        assert len(store.list())==4
    finally:close(d,qapp)

def test_save_failure_keeps_manual_edits_and_ocr(store,owner,qapp,monkeypatch):
    from shipping_store import ShippingError
    d=review(store,owner)
    try:
        active(d,qapp);source=d.packet;d.inputs['customer'].setText('실패시 보존');d.shipping_company.setCurrentIndex(d.shipping_company.findData('jiwoo'))
        monkeypatch.setattr(store,'register_request',lambda *_:(_ for _ in ()).throw(ShippingError('합성 저장 실패')))
        d.assistance.save()
        assert not d.saved and d.isVisible() and d.inputs['customer'].text()=='실패시 보존' and d.packet==source
        assert store.list()==[]
    finally:close(d,qapp)

def test_source_link_layout_has_native_parent_before_controls(store,owner,qapp):
    import gc
    from PySide6.QtWidgets import QWidget
    d=review(store,owner)
    try:
        nav=d.review_assistance
        tools=d.review_workspace.tools_page
        row=next(tools.layout().itemAt(i).layout() for i in range(tools.layout().count())
                 if tools.layout().itemAt(i).layout() is not None and
                 tools.layout().itemAt(i).layout().indexOf(nav.related)>=0)
        assert row.parentWidget() is tools
        assert not any(isinstance(ref,QWidget) for ref in gc.get_referents(row))
    finally:close(d,qapp)

def test_edited_item_keeps_its_own_original_location_and_delete_undo_metadata(store,owner,qapp):
    d=review(store,owner)
    try:
        active(d,qapp);d.items.setCurrentCell(1,1);d.items.item(1,1).setText('99')
        nav=d.review_assistance;nav.focus('item_quantity')
        assert '수정값' in nav.comparison.toPlainText()
        assert '2행 수량' in nav.comparison.toPlainText() and '수량: 7' in nav.comparison.toPlainText() and '수량: 12' not in nav.comparison.toPlainText()
        assert nav.markers
        assert nav.markers[0].polygon()==d.evidence.view.polygons[nav.item_candidates('item_quantity')[0].words[0]]
        d.remove_item();d.undo_item_button.click();nav.focus('item_quantity')
        # Undo focuses the name column; explicitly return to its quantity.
        d.items.setCurrentCell(1,1);nav.focus('item_quantity')
        assert d.items.item(1,1).text()=='99' and nav.markers and '수량: 7' in nav.comparison.toPlainText()
    finally:close(d,qapp)

def test_unknown_company_is_not_mislabeled_as_edited_ocr(store,owner,qapp):
    d=review(store,owner)
    try:
        d.review_assistance.focus('shipping_company')
        assert '수정값' not in d.review_assistance.comparison.toPlainText()
        assert '미지정' in d.review_assistance.comparison.toPlainText()
    finally:close(d,qapp)

def test_folded_manual_designation_and_dictionary_remain_reachable(store,owner,qapp):
    d=review(store,owner)
    try:
        active(d,qapp);d.evidence.view.select([0])
        selected=set(d.evidence.view.selected)
        assert not d.review_tools.content.isVisible()
        QTest.mouseClick(d.review_tools.toggle,Qt.MouseButton.LeftButton);qapp.processEvents()
        assert d.assign_button.isVisible() and d.dictionary_manage_button.isVisible()
        assert d.evidence.view.selected==selected
        QTest.mouseClick(d.review_tools.toggle,Qt.MouseButton.LeftButton)
        assert not d.review_tools.content.isVisible() and d.evidence.view.selected==selected
    finally:close(d,qapp)

def test_native_copy_and_word_delete_are_not_replaced_by_row_shortcuts(store,owner,qapp):
    d=ShipmentEditor(store,Shipment(items=[Item('alpha beta','1','box')]),owner)
    try:
        active(d,qapp);d.tabs.setCurrentIndex(1);d.items.setCurrentCell(0,0);d.items.editItem(d.items.item(0,0))
        edit=d.focusWidget();edit.setCursorPosition(0)
        QTest.keyClick(edit,Qt.Key.Key_Delete,Qt.KeyboardModifier.ControlModifier)
        assert d.items.rowCount()==1
        QTest.keyClick(edit,Qt.Key.Key_Insert,Qt.KeyboardModifier.ControlModifier)
        assert d.items.rowCount()==1
        QTest.keyClick(edit,Qt.Key.Key_Insert,Qt.KeyboardModifier.AltModifier);qapp.processEvents()
        assert d.items.rowCount()==2 and d.items.currentRow()==1 and d.items.currentColumn()==0
    finally:close(d,qapp)

def test_time_embedded_in_date_uses_its_original_span(store,owner,qapp):
    source=packet(['상차일: 2026-11-10 13:00'])
    d=review(store,owner,source)
    try:
        active(d,qapp);d.review_assistance.focus('loading_time')
        assert d.review_assistance.markers and '13:00' in d.review_assistance.comparison.toPlainText()
        assert d.loading.time_value()=='13:00' and d.packet==source
    finally:close(d,qapp)

def test_low_confidence_item_queue_moves_to_that_specific_row(store,owner,qapp):
    source=packet(['품목: 품목A 수량: 12 단위: 박스','품목: 품목B 수량: 7 단위: 박스'])
    page=source.sources[0].pages[0]
    page=replace(page,words=tuple(replace(w,confidence=.2) if w.text=='품목B' else w for w in page.words))
    source=replace(source,sources=(replace(source.sources[0],pages=(page,)),))
    d=review(store,owner,source)
    try:
        active(d,qapp);nav=d.review_assistance
        index=next(i for i in range(nav.issues.count()) if nav.issues.itemData(i)=='item_name')
        nav.jump_issue(index)
        assert d.items.currentRow()==1 and nav.markers and '품목B' in nav.comparison.toPlainText()
        assert d.packet==source and not d.assignments
    finally:close(d,qapp)

def test_dictionary_approval_and_deletion_refresh_choices_without_overwriting_input(store,owner,qapp):
    d=review(store,owner)
    try:
        active(d,qapp);initial=asdict(d.value());source=d.packet;entries=[]
        class Approve(QDialog):
            def exec(self):
                entries.append(store.approve_dictionary('customer','승인 표현','새 승인 거래처'))
                return 0
        d.run_dictionary_dialog(Approve(d))
        assert d.assistance.buttons['customer'].isVisible()
        assert [a.text() for a in d.assistance.buttons['customer'].menu().actions()]==['새 승인 거래처']
        class Remove(QDialog):
            def exec(self):
                store.delete_dictionary(entries[0].id,entries[0].revision)
                return 0
        d.run_dictionary_dialog(Remove(d))
        assert not d.assistance.buttons['customer'].isVisible()
        assert not d.assistance.buttons['customer'].menu().actions()
        assert asdict(d.value())==initial and d.packet==source and store.list()==[]
    finally:close(d,qapp)

def test_manual_text_only_designation_compares_raw_without_guessing_coordinates(store,owner,qapp):
    from PySide6.QtGui import QTextCursor
    source=packet(['거래처: 합성상사','수신인: 원문수신'])
    d=review(store,owner,source)
    try:
        active(d,qapp);d.evidence.tabs.setCurrentIndex(1)
        text=d.evidence.text.toPlainText();start=text.index('합성상사')
        cursor=d.evidence.text.textCursor();cursor.setPosition(start);cursor.setPosition(start+len('합성상사'),QTextCursor.MoveMode.KeepAnchor)
        d.evidence.text.setTextCursor(cursor);d.target.setCurrentIndex(d.target.findData('recipient'));d.assign_selection()
        d.review_assistance.focus('recipient')
        assert not d.review_assistance.markers and 'OCR 원문: 합성상사' in d.review_assistance.comparison.toPlainText()
        assert d.inputs['recipient'].text()=='합성상사' and d.packet==source
    finally:close(d,qapp)

def test_image_render_failure_does_not_apply_archived_indices_to_blank_scene(store,owner,qapp,monkeypatch):
    from PIL import Image
    source=packet(['수신인: 합성수신'])
    d=review(store,owner,source)
    try:
        active(d,qapp)
        def failed(*a,**kw):raise MemoryError('synthetic image allocation failure')
        monkeypatch.setattr(Image,'open',failed)
        d.evidence.show_page()
        d.review_assistance.focus('recipient')
        assert not d.review_assistance.markers and not d.evidence.view.words
        assert not d.evidence.copy_button.isEnabled() and d.packet==source and d.inputs['recipient'].text()=='합성수신'
        assert '표시하지 못' in d.evidence.notice.text() and store.list()==[]
    finally:close(d,qapp)

def test_comparison_copy_uses_existing_original_clipboard_writer(store,owner,qapp):
    d=review(store,owner)
    try:
        active(d,qapp);d.review_assistance.focus('customer');comparison=d.review_assistance.comparison
        comparison.selectAll();comparison.setFocus()
        QTest.keyClick(comparison,Qt.Key.Key_C,Qt.KeyboardModifier.ControlModifier)
        assert owner.copied==comparison.toPlainText() and comparison.copy_caption=='비교 표시 복사'
        assert d.evidence.text.copy_caption=='원문 복사' and not d.assignments
    finally:close(d,qapp)

def test_source_item_selection_does_not_change_zoom_during_drag(store,owner,qapp):
    from PySide6.QtCore import QPointF
    d=review(store,owner)
    try:
        active(d,qapp);view=d.evidence.view
        first=next(i for i,w in enumerate(view.words) if w.text=='품목B')
        last=first+2
        box=view.polygons[first].boundingRect().united(view.polygons[last].boundingRect())
        view.fit_page();view.zoom(4);view.centerOn(box.center());qapp.processEvents()
        transform=view.transform()
        start=view.mapFromScene(box.topLeft()-QPointF(2,2));end=view.mapFromScene(box.bottomRight()+QPointF(2,2))
        QTest.mousePress(view.viewport(),Qt.MouseButton.LeftButton,pos=start)
        QTest.mouseMove(view.viewport(),end);QTest.mouseRelease(view.viewport(),Qt.MouseButton.LeftButton,pos=end)
        qapp.processEvents()
        assert view.transform()==transform and first in view.selected and last in view.selected
        d.evidence.copy_selection();assert '품목B' in owner.copied and '7' in owner.copied
    finally:close(d,qapp)

def test_visit_hidden_transport_target_is_opened_without_changing_type(store,owner,qapp):
    source=packet(['거래처: 합성','요청일: 2026-11-06','특이사항: 합성창고에서 11/10 오후 1시~2시 사이 방문출고 입니다.'])
    d=review(store,owner,source)
    try:
        active(d,qapp);before=asdict(d.value())
        assert d.shipment_type.currentData()=='visit' and not d.editor_layout.dispatch_fold.content.isVisible()
        d.review_assistance.focus('transport')
        assert d.editor_layout.dispatch_fold.content.isVisible() and d.transport.hasFocus()
        assert asdict(d.value())==before and d.packet==source
    finally:close(d,qapp)

def test_editor_shortcut_does_not_save_parent_while_child_dialog_is_active(store,owner,qapp):
    from PySide6.QtWidgets import QLineEdit,QVBoxLayout
    d=ShipmentEditor(store,Shipment(customer='합성',shipping_company='jiwoo'),owner)
    child=QDialog(d);layout=QVBoxLayout(child);edit=QLineEdit();layout.addWidget(edit)
    child.setWindowModality(Qt.WindowModality.ApplicationModal)
    try:
        active(d,qapp);active(child,qapp);edit.setFocus()
        QTest.keyClick(edit,Qt.Key.Key_S,Qt.KeyboardModifier.ControlModifier);qapp.processEvents()
        assert d.saved is None and store.list()==[] and d.isVisible()
    finally:child.done(0);close(d,qapp)

@pytest.mark.parametrize('width',[740,1000,1240])
def test_review_layout_controls_reachable_and_tab_customer_recipient(store,owner,qapp,width):
    d=review(store,owner)
    try:
        active(d,qapp);area=d.screen().availableGeometry();d.resize(min(width,area.width()-24),min(820,area.height()-48));qapp.processEvents()
        assert d.review_assistance.bar.isVisible() and d.save_button.isVisible()
        d.inputs['customer'].setFocus();QTest.keyClick(d.inputs['customer'],Qt.Key.Key_Tab)
        assert d.focusWidget() is d.inputs['recipient']
        assert d.evidence.view.width()>100 and d.editor_layout.scroll.viewport().width()>100
    finally:close(d,qapp)
