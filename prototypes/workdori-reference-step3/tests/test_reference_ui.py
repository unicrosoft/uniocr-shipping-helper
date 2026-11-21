from copy import deepcopy
from pathlib import Path
import json
import pytest
from PySide6.QtCore import Qt,QPoint
from PySide6.QtGui import QPalette
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QLabel,QPushButton
from fixtures import CUSTOMER_FORM,PRODUCT_FORM,CUSTOMERS,PRODUCTS


@pytest.mark.parametrize('code',['N16','N17','N18','N19','N20','N21'])
def test_six_screens_and_original_fields(page,qapp,code):
    view, ports = page
    assert view.show_screen(code); qapp.processEvents()
    recorded = json.loads((Path(__file__).parent/'fixtures/original-contract.json').read_text(encoding='utf-8'))[code]
    old_navigation = {'홈','출고','문서 인식','파레트','마감·정산','일정·업무','기준정보','설정'}
    assert view.title.text() == recorded['title']
    assert [b.text() for b in view.findChildren(QPushButton) if b.isVisibleTo(view)] == [b for b in recorded['buttons'] if b not in old_navigation]
    if code in ('N20','N21'):
        assert view.editor.values() == recorded['fields']
        assert view.editor.values() == (CUSTOMER_FORM if code == 'N20' else PRODUCT_FORM)
        assert [view.editor.cancel.text(),view.editor.save.text()] == ['취소','저장']
        assert view.editor.cancel.height() >= 48 and view.editor.save.height() >= 48
    assert ports.rows('customers') == tuple(map(tuple,CUSTOMERS))
    assert ports.rows('products') == tuple(map(tuple,PRODUCTS))
    assert ports.save_count == 0


def test_customer_search_selection_empty_and_full_detail(page,qapp):
    view, ports = page; p = view.pages['customers']
    p.query.setText('서울 가상구'); qapp.processEvents()
    assert p.table.rowCount() == 1 and p.selected == 1
    assert CUSTOMERS[1][5] in p.detail.toPlainText()
    assert p.table.item(0,0).toolTip() == CUSTOMERS[1][0]
    p.query.setText('존재하지 않는 합성 값')
    assert p.table.rowCount() == 0 and p.selected is None
    assert p.detail.toPlainText() == '조회된 내용이 없습니다.'
    assert all(not action.isEnabled() for action in p.actions)
    assert ports.save_count == 0


def test_product_search_and_label_choice_only_change_display(page,qapp):
    view, ports = page; view.show_screen('N17'); p = view.pages['products']
    before = deepcopy(ports.data)
    p.query.setText('190g'); p.label_types.setCurrentText('박스 라벨')
    assert p.selected == 1 and '190g 무지' in p.detail.toPlainText()
    assert '박스 라벨' in p.detail.toPlainText() and ports.data == before and ports.save_count == 0
    p.query.clear(); p.table.setCurrentCell(0,0); qapp.processEvents()
    assert p.selected == 0 and p.product_title.text() == PRODUCTS[0][0]


def test_price_filters_keep_unknown_amount_and_do_not_apply_price(page):
    view, ports = page; view.show_screen('N18'); p = view.pages['prices']
    before = deepcopy(ports.data)
    p.customer_filter.setCurrentText('합성 거래처 B')
    assert p.table.rowCount() == 1 and p.table.item(0,3).text() == '확인 필요'
    assert p.table.item(0,3).textAlignment() & Qt.AlignmentFlag.AlignRight
    assert p.table.horizontalHeaderItem(3).textAlignment() == p.table.item(0,3).textAlignment()
    p.query.setText('없음'); assert p.table.rowCount() == 0
    assert ports.data == before and ports.save_count == 0


def test_company_selection_and_demo_are_not_setting_changes(page):
    view, ports = page; view.show_screen('N19'); p = view.pages['companies']
    p.table.setCurrentCell(1,0)
    assert '현대크린상사' in p.detail.toPlainText()
    view.show_demo('업체 정보 수정','합성 안내')
    assert set(view.dialog.buttons) == {'close'} and ports.save_count == 0
    view.dialog.buttons['close'].click()


def test_customer_register_save_edit_and_unrelated_record_preserved(page):
    view, ports = page; before = deepcopy(ports.data)
    view.show_screen('N20'); view.editor.inputs['거래처명'].setText('추가 합성 거래처')
    view.editor.inputs['메모'].setText('다른 입력과 별도로 보존')
    view.editor.save.click()
    assert view.current_screen == 'N16' and view.editor is None
    assert ports.data['customers'][:2] == before['customers'] and len(ports.data['customers']) == 3
    p = view.pages['customers']; p.query.setText('추가 합성 거래처')
    view.open_editor('거래처 수정')
    assert view.editor.inputs['메모'].text() == '다른 입력과 별도로 보존'
    view.editor.inputs['담당자'].setText('수정한 합성 담당자'); view.editor.save.click()
    assert ports.data['customers'][2][3] == '수정한 합성 담당자'
    assert ports.data['prices'] == before['prices'] and ports.data['products'] == before['products']


def test_product_edit_preserves_all_form_values_without_calculation(page):
    view, ports = page; original = deepcopy(ports.data['products'][1])
    view.show_screen('N21'); view.editor.inputs['칸 수'].setText('미정')
    view.editor.inputs['비고'].setText('긴 원문\n대신 이 필드는 한 줄 원문 입력')
    view.editor.inputs['박스당 제품 수량'].setText('사용자 확인 필요')
    view.editor.save.click(); view.open_editor('제품 수정')
    assert view.editor.inputs['칸 수'].text() == '미정'
    assert view.editor.inputs['박스당 제품 수량'].text() == '사용자 확인 필요'
    assert ports.data['products'][1] == original


@pytest.mark.parametrize('dismiss',['continue','close','escape'])
def test_unsaved_tab_move_keeps_inputs_and_two_button_contract(page,qapp,dismiss):
    view, ports = page; view.show_screen('N20'); editor = view.editor
    editor.inputs['거래처명'].setText('미저장 합성 입력'); view.tabs.setCurrentIndex(1)
    qapp.processEvents(); prompt = view.dialog
    assert prompt is not None
    assert [(b.text(),key) for key,b in prompt.buttons.items()] == [('계속 편집','continue'),('저장하고 이동','save')]
    assert view.tabs.currentIndex() == 0 and view.current_screen == 'N20'
    if dismiss == 'continue':prompt.buttons['continue'].click()
    elif dismiss == 'close':prompt.reject()
    else:QTest.keyClick(prompt,Qt.Key.Key_Escape)
    qapp.processEvents()
    assert view.dialog is None and view.editor is editor and editor.inputs['거래처명'].text() == '미저장 합성 입력'
    assert ports.save_count == 0


def test_explicit_save_and_move_and_clean_cancel(page):
    view, ports = page; view.show_screen('N20')
    view.editor.inputs['거래처명'].setText('저장 후 이동 확인')
    assert not view.show_screen('N18')
    view.dialog.buttons['save'].click()
    assert view.current_screen == 'N18' and view.editor is None and ports.save_count == 1
    view.show_screen('N21'); view.editor.cancel.click()
    assert view.current_screen == 'N17' and view.editor is None and ports.save_count == 1


def test_failed_save_does_not_move_or_change_snapshot(page):
    view, ports = page; before = deepcopy(ports.data); ports.fail_save = True
    view.show_screen('N20'); editor = view.editor
    editor.inputs['거래처명'].setText('저장 실패 입력 보존')
    view.show_screen('N17'); view.dialog.buttons['save'].click()
    assert ports.data == before and ports.save_count == 0 and view.current_screen == 'N20'
    assert view.editor is editor and editor.dirty
    assert '입력 내용을 유지' in view.dialog.findChild(QLabel,'contentBody').text()
    view.dialog.buttons['close'].click()
    ports.fail_save = False; editor.save.click()
    assert ports.save_count == 1 and view.current_screen == 'N16'


def test_memory_only_restart_and_place_demo_no_actual_linkage(page):
    from memory_demo import MemoryReferencePorts
    view, ports = page; before = deepcopy(ports.data)
    view.open_editor('장소 등록'); view.editor.inputs['장소명'].setText('합성 장소 입력')
    view.editor.save.click()
    assert ports.data == before
    assert ports.forms[('장소 등록',0)]['장소명'] == '합성 장소 입력'
    fresh = MemoryReferencePorts()
    assert fresh.data == before and fresh.forms == {} and fresh.save_count == 0


def test_empty_and_many_rows_keep_valid_selection_and_footer(page,qapp):
    view, ports = page
    ports.data['customers'] = []
    p = view.pages['customers']; p.reload()
    assert p.selected is None and p.table.rowCount() == 0
    ports.data['customers'] = [list(CUSTOMERS[i%2]) for i in range(25)]
    p.reload(); p.table.setCurrentCell(24,0)
    assert p.selected == 24 and p.table.rowCount() == 25
    view.show_screen('N20'); qapp.processEvents()
    for control in (view.editor.save,view.editor.cancel):
        point = control.mapTo(view,QPoint(0,0))
        assert view.rect().contains(point) and view.rect().contains(point+QPoint(control.width()-1,control.height()-1))


def test_no_global_font_palette_changes_and_repeated_editor_released(qapp):
    from reference_ui import ReferenceWorkspace
    from memory_demo import MemoryReferencePorts
    font = qapp.font().toString(); palette = QPalette(qapp.palette())
    view = ReferenceWorkspace(MemoryReferencePorts())
    try:
        for _ in range(10):view.show_screen('N20'); view.editor.cancel.click()
        assert view.stack.count() == 4 and view.editor is None
        assert qapp.font().toString() == font and qapp.palette() == palette
    finally:view.close(); view.deleteLater()


def test_design_background_and_semibold_delegate_are_actually_rendered(page,qapp):
    from uni_ui.design import RowDelegate
    view,_ = page; qapp.processEvents()
    assert view.grab().toImage().pixelColor(8,8).name() == '#f8fafc'
    assert isinstance(view.pages['customers'].table.itemDelegate(),RowDelegate)


@pytest.mark.parametrize('decision',['continue','save'])
def test_preview_window_close_protects_unsaved_form(qapp,decision):
    from app import PreviewWindow
    window = PreviewWindow(); window.show(); window.page.show_screen('N20')
    window.page.editor.inputs['거래처명'].setText('창 닫기 시험용 입력')
    try:
        assert not window.close() and window.isVisible()
        prompt = window.page.dialog; assert prompt is not None
        prompt.buttons[decision].click(); qapp.processEvents()
        if decision == 'continue':
            assert window.isVisible() and window.page.editor.dirty and window.ports.save_count == 0
            window.page.editor.inputs['거래처명'].setText(window.page.editor.initial['거래처명'])
            assert window.close()
        else:
            assert not window.isVisible() and window.ports.save_count == 1
    finally:
        if window.page.dialog is not None:window.page.dialog.done(0)
        window.hide(); window.deleteLater(); qapp.processEvents()
