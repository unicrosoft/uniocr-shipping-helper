from copy import deepcopy
from pathlib import Path
import json
import pytest
from PySide6.QtCore import Qt,QRect
from PySide6.QtGui import QPalette,QImage,QPainter,QColor
from PySide6.QtWidgets import QPushButton,QLabel,QStyle,QStyleOptionViewItem
from PySide6.QtTest import QTest
from fixtures import AJ,AJ_FORM,KPP_SUMMARY,KPP_TABLES
from pallet_ui.workspace import SAVE_BODY,UNSAVED_BODY


def table_values(view):return [[view.item(r,c).text() for c in range(view.columnCount())] for r in range(view.rowCount())]

def choose(view,choice,qapp):
    dialog=view.dialog;assert dialog is not None
    QTest.mouseClick(dialog.buttons[choice],Qt.MouseButton.LeftButton);qapp.processEvents()

def contract():return json.loads((Path(__file__).parent/'fixtures/original-contract.json').read_text(encoding='utf-8'))

@pytest.mark.parametrize('code',['N08','N09','N10'])
def test_three_original_screen_contracts(page,qapp,code):
    view,ports=page;assert view.show_screen(code);qapp.processEvents();old=contract()[code]
    nav={'홈','출고','문서 인식','파레트','마감·정산','일정·업무','기준정보','설정'}
    assert [b.text() for b in view.findChildren(QPushButton) if b.isVisibleTo(view)]==[b for b in old['buttons'] if b not in nav]
    if code=='N08':
        assert table_values(view.aj.table)==old['rows'] and view.aj.detail.toPlainText()==old['detail']
        assert [view.aj.table.horizontalHeaderItem(c).text() for c in range(5)]==old['headers']
    elif code=='N09':assert view.editor.values()==old['fields']==AJ_FORM
    else:
        assert [view.kpp.tabs.tabText(i) for i in range(4)]==old['tabs']
        for table,data in zip(view.kpp.tables,old['tables']):
            assert table_values(table)==data['rows']
            assert [table.horizontalHeaderItem(c).text() for c in range(table.columnCount())]==data['headers']
    assert ports.save_count==ports.review_count==0


def test_aj_search_select_and_empty_do_not_keep_stale_target(page,qapp):
    view,ports=page;p=view.aj
    p.query.setText('청주');assert p.table.rowCount()==1 and p.selected==1
    assert 'AJ-예시-002' in p.detail.toPlainText()
    p.edit.click();assert view.editor.inputs['전표 번호'].text()=='AJ-예시-002'
    view.show_screen('N08');p.query.setText('없음')
    assert p.table.rowCount()==0 and p.selected is None
    assert p.detail.toPlainText()=='조회된 내용이 없습니다.' and p.empty.isVisible()
    assert all(not b.isEnabled() for b in (p.edit,p.review,p.history))
    view.open_editor(False);view.review();assert view.editor is None and view.dialog is None
    p.query.clear();assert p.selected==0 and ports.aj_rows()==AJ


def test_save_click_requires_exact_original_confirmation(page,qapp):
    view,ports=page;view.show_screen('N09');view.editor.inputs['비고'].setText('합성 메모')
    view.editor.save.click();qapp.processEvents();d=view.dialog
    assert d.windowTitle()==contract()['N09']['confirmation']['title']
    assert [(key,b.text()) for key,b in d.buttons.items()]==[tuple(v) for v in contract()['N09']['confirmation']['actions']]
    assert SAVE_BODY in '\n'.join(w.text() for w in d.findChildren(QLabel))
    assert ports.save_count==0 and ports.aj_rows()==AJ


@pytest.mark.parametrize('dismissal',['cancel','escape','close'])
def test_save_confirmation_cancel_escape_and_close_keep_input(page,qapp,dismissal):
    view,ports=page;view.show_screen('N09');view.editor.inputs['비고'].setText('유지할 입력')
    before=view.editor.values();view.request_save();d=view.dialog
    if dismissal=='cancel':choose(view,'cancel',qapp)
    elif dismissal=='escape':QTest.keyClick(d,Qt.Key.Key_Escape);qapp.processEvents()
    else:d.close();qapp.processEvents()
    assert view.dialog is None and view.editor.values()==before and view.dirty
    assert ports.aj_rows()==AJ and ports.save_count==0


def test_selected_aj_edit_save_reopen_preserves_other_fields_and_kpp(page,qapp):
    view,ports=page;view.aj.query.setText('청주');view.open_editor(False)
    before=ports.aj_rows();editor=view.editor
    editor.inputs['수량'].setText('19');editor.inputs['비고'].setText('  사용자 원문 메모\n둘째 줄  ')
    editor.inputs['운송회사'].setText('합성 운송사 B')
    expected=editor.values();view.request_save();choose(view,'save',qapp)
    assert view.current_screen=='N08' and view.editor is None and view.aj.selected==1
    assert ports.aj_rows()[0]==before[0] and ports.aj_rows()[2]==before[2]
    assert ports.aj_rows()[1][5:] == ('19','미검수')
    view.open_editor(False);assert view.editor.values()==expected
    assert ports.kpp_summary()==KPP_SUMMARY and ports.kpp_tables()==KPP_TABLES
    assert '실제 출고 수량  별도 확인 필요' in ports.detail_text(1) and '전표 마감  미완료' in ports.detail_text(1)


def test_new_aj_adds_one_row_only_after_explicit_save(page,qapp):
    view,ports=page;view.aj.register.click();view.editor.inputs['전표 번호'].setText('합성 신규 전표')
    view.editor.inputs['도착일'].setText('미정');view.editor.inputs['수량'].setText('1O')
    values=view.editor.values();view.request_save();assert len(ports.aj_rows())==3
    choose(view,'save',qapp);assert len(ports.aj_rows())==4 and ports.aj_rows()[:3]==AJ
    assert view.aj.selected==3 and ports.aj_rows()[3][5]=='1O'
    view.open_editor(False);assert view.editor.values()==values
    # Existing prototype accepts nonempty strings; do not add quantity/date inference.


@pytest.mark.parametrize('missing',[('수량',),('전표 번호','운송 연락처')])
def test_original_required_fields_fail_without_confirmation_or_data_change(page,qapp,missing):
    view,ports=page;view.show_screen('N09')
    for key in missing:view.editor.inputs[key].clear()
    before=view.editor.values();view.request_save()
    text='\n'.join(w.text() for w in view.dialog.findChildren(QLabel))
    assert all(key in text for key in missing) and '입력 내용은 유지했습니다.' in text
    assert list(view.dialog.buttons)==['close'];choose(view,'close',qapp)
    assert view.editor.values()==before and ports.save_count==0
    assert all(view.editor.inputs[key].property('invalid') for key in missing)


def test_save_failure_keeps_input_current_screen_and_retry(page,qapp,monkeypatch):
    view,ports=page;view.show_screen('N09');view.editor.inputs['비고'].setText('실패 후 보존할 메모')
    expected=view.editor.values();original=ports.save_aj
    def fail(*_):raise OSError('Synthetic failure')
    monkeypatch.setattr(ports,'save_aj',fail);view.request_save();choose(view,'save',qapp)
    assert view.dialog.windowTitle()=='저장 실패' and '입력 내용을 유지' in '\n'.join(w.text() for w in view.dialog.findChildren(QLabel))
    assert ports.aj_rows()==AJ and view.editor.values()==expected and view.current_screen=='N09'
    choose(view,'close',qapp);monkeypatch.setattr(ports,'save_aj',original)
    view.request_save();choose(view,'save',qapp);assert ports.save_count==1 and view.current_screen=='N08'


@pytest.mark.parametrize('dismissal',['continue','escape','close'])
def test_dirty_tab_navigation_keeps_input_and_original_selection(page,qapp,dismissal):
    view,ports=page;view.show_screen('N09');view.editor.inputs['수량'].setText('20');before=view.editor.values()
    view.tabs.setCurrentIndex(1);qapp.processEvents();d=view.dialog
    assert view.tabs.currentIndex()==0 and view.current_screen=='N09'
    assert UNSAVED_BODY in '\n'.join(w.text() for w in d.findChildren(QLabel))
    assert [(key,b.text()) for key,b in d.buttons.items()]==[('continue','계속 편집'),('save','저장하고 이동')]
    if dismissal=='continue':choose(view,'continue',qapp)
    elif dismissal=='escape':QTest.keyClick(d,Qt.Key.Key_Escape);qapp.processEvents()
    else:d.close();qapp.processEvents()
    assert view.editor.values()==before and view.tabs.currentIndex()==0 and ports.save_count==0


def test_save_and_move_requires_both_unsaved_and_aj_confirmation(page,qapp):
    view,ports=page;view.show_screen('N09');view.editor.inputs['수량'].setText('20')
    view.show_screen('N10');choose(view,'save',qapp)
    assert view.dialog.windowTitle()=='AJ 파레트 전표 저장' and ports.save_count==0
    choose(view,'cancel',qapp);assert view.current_screen=='N09' and view.dirty
    view.show_screen('N10');choose(view,'save',qapp);choose(view,'save',qapp)
    assert view.current_screen=='N10' and ports.save_count==1 and view.tabs.currentIndex()==1


def test_review_confirm_only_changes_selected_document_status(page,qapp):
    view,ports=page;view.aj.table.setCurrentCell(2,0);view.review();choose(view,'cancel',qapp)
    assert ports.aj_rows()==AJ
    view.review();choose(view,'confirm',qapp)
    assert ports.aj_rows()[:2]==AJ[:2] and ports.aj_rows()[2][:6]==AJ[2][:6]
    assert ports.aj_rows()[2][6]=='수량 확인 완료' and view.aj.selected==2
    assert '실제 출고 수량  별도 확인 필요' in view.aj.detail.toPlainText()
    assert '전표 마감  미완료' in view.aj.detail.toPlainText()
    assert ports.kpp_summary()==KPP_SUMMARY and ports.kpp_tables()==KPP_TABLES


def test_kpp_tabs_dates_and_demo_never_calculate_balances(page,qapp):
    view,ports=page;view.show_screen('N10');p=view.kpp
    for index in (1,2,3,0):p.tabs.setCurrentIndex(index)
    before=deepcopy(ports.__dict__);p.day.setDate(p.day.date().addDays(90));p.record.click();choose(view,'close',qapp)
    assert ports.__dict__==before
    assert [n.text() for n in p.summary_values]==['30장','12장','18장']
    view.show_screen('N08');view.show_screen('N10');assert p.tabs.currentIndex()==0
    assert p.day.date().toString('yyyy.MM.dd')=='2027.02.17'


def test_original_orange_alpha_selection_weight_and_stable_geometry(page,qapp):
    view,_=page;t=view.aj.table;index=t.model().index(0,0);delegate=t.itemDelegate()
    brush=index.data(Qt.ItemDataRole.BackgroundRole);assert brush.color().getRgb()==(244,151,67,102)
    plans=[];geometries=[];colors=[]
    for selected in (False,True):
        option=QStyleOptionViewItem();option.rect=QRect(0,0,176,96);option.font=t.font();option.palette=t.palette()
        option.state=QStyle.StateFlag.State_Enabled|(QStyle.StateFlag.State_Selected if selected else QStyle.StateFlag.State_None)
        image=QImage(176,96,QImage.Format.Format_ARGB32);image.fill(Qt.GlobalColor.white);painter=QPainter(image)
        delegate.paint(painter,option,index);painter.end()
        once=image.pixelColor(8,85).name();painter=QPainter(image)
        delegate.paint(painter,option,index);painter.end()
        assert image.pixelColor(8,85).name()==once
        plans.append(delegate.plan(index,option));geometries.append(t.visualRect(index))
        colors.append(image.pixelColor(8,85).name())
        assert int(delegate.paint_font(option,selected).weight())==(600 if selected else 400)
        if selected:assert image.pixelColor(1,30).name()=='#155eef'
    assert plans[0]==plans[1] and geometries[0]==geometries[1]
    assert colors==['#fbd5b4','#fbd5b4']


def test_1920_layout_headers_buttons_footer_and_long_content(page,qapp):
    view,ports=page;view.show_screen('N10');qapp.processEvents()
    left=view.kpp.summary_region;right=view.kpp.detail_region
    assert left.geometry().top()==right.geometry().top() and left.geometry().right()<right.geometry().left()
    assert left.width()==360 and right.geometry().left()-left.geometry().right()-1==24
    for t in view.kpp.tables:
        assert t.item(0,2).textAlignment()==t.horizontalHeaderItem(2).textAlignment()
        assert t.item(0,2).textAlignment() & Qt.AlignmentFlag.AlignRight
    view.show_screen('N09');editor=view.editor
    editor.inputs['비고'].setText('긴 합성 원문 '*100);qapp.processEvents()
    for position in (0,editor.area.verticalScrollBar().maximum()):
        editor.area.verticalScrollBar().setValue(position);qapp.processEvents()
        assert editor.rect().contains(editor.footer.geometry())
        assert editor.save.height()>=48 and editor.cancel.height()>=48
    editor.inputs['전표 번호'].setFocus();QTest.keyClick(editor.inputs['전표 번호'],Qt.Key.Key_Tab)
    assert editor.focusWidget() is editor.inputs['파레트 유형']


def test_many_aj_rows_long_names_and_warning_follow_source_not_filter_position(page,qapp):
    view,ports=page;ports.data=AJ+tuple((f'합성-{i}','2026.11.19','긴 합성 발송처 '*12,'긴 합성 도착처 '*12,'아주파레트','미확인','미검수') for i in range(25))
    view.aj.reload();qapp.processEvents();assert view.aj.table.rowCount()==28
    view.aj.query.setText('AJ-예시-002');assert view.aj.selected==1
    assert view.aj.table.item(0,0).background().style()==Qt.BrushStyle.NoBrush
    view.aj.query.clear();view.aj.table.setCurrentCell(27,0)
    assert '긴 합성 도착처 '*12 in view.aj.detail.toPlainText()
    assert view.aj.table.item(27,2).toolTip().count('긴 합성')==24


def test_window_close_protects_input_then_explicit_confirmed_save(qapp):
    from app import PreviewWindow
    window=PreviewWindow();window.show();qapp.processEvents();view=window.page
    try:
        view.show_screen('N09');view.editor.inputs['비고'].setText('종료 전 입력')
        window.close();assert window.isVisible() and view.dialog is not None
        choose(view,'continue',qapp);assert view.dirty and window.isVisible()
        window.close();choose(view,'save',qapp);assert view.dialog.windowTitle()=='AJ 파레트 전표 저장'
        choose(view,'save',qapp);assert not window.isVisible() and window.ports.save_count==1
    finally:
        if view.dialog is not None:view.dialog.done(0)
        window.hide();window.deleteLater();qapp.processEvents()


def test_module_keeps_application_palette_and_new_demo_resets_memory(qapp):
    from memory_demo import MemoryPalletPorts
    from pallet_ui import PalletWorkspace
    palette=QPalette(qapp.palette());font=qapp.font().toString();ports=MemoryPalletPorts();view=PalletWorkspace(ports)
    try:
        ports.save_aj(None,AJ_FORM);assert len(ports.aj_rows())==4
        assert MemoryPalletPorts().aj_rows()==AJ and MemoryPalletPorts().editor_values(None)==AJ_FORM
        assert qapp.palette()==palette and qapp.font().toString()==font
    finally:view.deleteLater();qapp.processEvents()
