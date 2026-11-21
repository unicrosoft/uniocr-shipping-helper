from pathlib import Path
from dataclasses import asdict,FrozenInstanceError
from copy import deepcopy
import json,hashlib,sys
import pytest
from PySide6.QtCore import Qt,QDate,QRect
from PySide6.QtGui import QPalette,QImage,QPainter
from PySide6.QtWidgets import QPushButton,QStyleOptionViewItem,QStyle
from PySide6.QtTest import QTest
from fixtures import FREIGHT,AJ,MemoryClosingPorts
from closing_ui import ClosingWorkspace,ClosingData


def contract():return json.loads((Path(__file__).parent/'fixtures/original-contract.json').read_text(encoding='utf-8'))
def rows(table):return [[table.item(r,c).text() for c in range(table.columnCount())] for r in range(table.rowCount())]
def close_scope(view,qapp):
    QTest.mouseClick(view.dialog.buttons['close'],Qt.MouseButton.LeftButton);qapp.processEvents()


def test_original_n11_two_areas_values_dates_actions_and_initial_selection(page,qapp):
    view,ports=page;old=contract();nav={'홈','출고','문서 인식','파레트','마감·정산','일정·업무','기준정보','설정'}
    assert [(b.text(),b.isEnabled()) for b in view.findChildren(QPushButton) if b.isVisibleTo(view)]==[(text,enabled) for text,enabled in old['buttons'] if text not in nav]
    assert [view.start.date().toString('yyyy.MM.dd'),view.end.date().toString('yyyy.MM.dd')]==old['dates']
    for i,panel in enumerate((view.freight,view.aj)):
        assert rows(panel.table)==old['tables'][i]
        assert [panel.table.horizontalHeaderItem(c).text() for c in range(3)]==old['headers'][i]
        assert panel.total.text()==old['totals'][i][1]
    assert {name:b.isChecked() for name,b in view.carriers.items()}==old['carriers']
    assert ports.data.freight_rows==FREIGHT and ports.data.aj_rows==AJ


@pytest.mark.parametrize('name',['전체','제이엘','고쏙'])
def test_carrier_filter_matches_previous_scope_and_never_changes_aj(page,qapp,name):
    view,ports=page;before=deepcopy(ports.data);old=contract()['snapshots'][name]
    aj_rows=rows(view.aj.table);aj_total=view.aj.total.text()
    view.carriers[name].click();qapp.processEvents()
    current=json.loads(json.dumps(asdict(view.print_snapshot()),ensure_ascii=False))
    assert current==old
    assert rows(view.freight.table)==contract()['tables'][0]
    assert rows(view.aj.table)==aj_rows and view.aj.total.text()==aj_total
    assert ports.data==before and sum(b.isChecked() for b in view.carriers.values())==1


def test_print_scope_keeps_original_text_buttons_targets_and_all_results(page,qapp):
    view,_=page;view.freight.table.selectRow(8);view.print_button.click();qapp.processEvents()
    d=view.dialog;old=contract()['print_dialog']
    assert d.windowTitle()==old['title'] and d.message.text()==old['body']
    assert [(key,b.text(),b.isEnabled()) for key,b in d.buttons.items()]==[tuple(x) for x in old['buttons']]
    assert [d.freight.text(),d.aj.text()]==old['targets'] and d.summary.toPlainText()==old['summary']
    assert len(d.snapshot.freight_rows)==26 and len(d.snapshot.aj_rows)==26
    QTest.mouseClick(d.buttons['print'],Qt.MouseButton.LeftButton);assert view.dialog is d
    assert 'PySide6.QtPrintSupport' not in sys.modules


@pytest.mark.parametrize('freight,aj',[(True,True),(True,False),(False,True),(False,False)])
def test_scope_target_choices_are_display_only(page,qapp,freight,aj):
    view,ports=page;before=deepcopy(ports.data);view.carriers['제이엘'].click();view.open_print_scope();d=view.dialog
    d.freight.setChecked(freight);d.aj.setChecked(aj);qapp.processEvents();text=d.summary.toPlainText()
    assert ('운송비 대상  제이엘' in text)==freight and ('AJ 대상  전체 26건' in text)==aj
    assert ('출력할 대상을 선택해 주세요.' in text)==(not freight and not aj)
    assert not d.buttons['print'].isEnabled() and ports.data==before
    close_scope(view,qapp);assert view.current_carrier=='제이엘' and view.aj.table.rowCount()==26


@pytest.mark.parametrize('which',['start','end'])
def test_unapplied_date_is_preserved_and_cannot_be_misreported_as_printed(page,qapp,which):
    view,ports=page;before=deepcopy(ports.data);control=getattr(view,which);original=control.date()
    control.setDate(original.addDays(1));qapp.processEvents()
    assert not view.print_button.isEnabled() and not view.query.isEnabled()
    assert '변경한 기간은 아직 조회되지 않았습니다.' in view.applied.text()
    assert all(s in view.applied.text() for s in contract()['dates'])
    view.open_print_scope();assert view.dialog is None
    view.carriers['고쏙'].click();assert not view.print_button.isEnabled() and control.date()!=original
    control.setDate(original);assert view.print_button.isEnabled() and ports.data==before
    view.open_print_scope();assert view.dialog.snapshot.period==tuple(contract()['dates'])


def test_scope_is_frozen_even_if_caller_or_table_values_change(page,qapp):
    view,ports=page;view.carriers['제이엘'].click();view.open_print_scope();d=view.dialog
    saved=d.snapshot;text=d.summary.toPlainText();before=asdict(saved)
    ports.data=ClosingData(('2030.01.01','2030.01.31'),(),())
    view.freight.table.item(0,2).setText('미확인')
    d.aj.setChecked(False);d.aj.setChecked(True)
    assert d.summary.toPlainText()==text and asdict(d.snapshot)==before
    with pytest.raises(FrozenInstanceError):saved.amount=0


@pytest.mark.parametrize('dismissal',['close','escape','x'])
def test_scope_dismissal_keeps_filter_dates_selection_and_scroll(page,qapp,dismissal):
    view,ports=page;view.carriers['고쏙'].click();t=view.freight.table;t.setCurrentCell(23,0);t.scrollToItem(t.item(23,0));qapp.processEvents()
    selected=t.currentRow();scroll=t.verticalScrollBar().value();before=deepcopy(ports.data)
    view.open_print_scope();d=view.dialog
    if dismissal=='close':close_scope(view,qapp)
    elif dismissal=='escape':QTest.keyClick(d,Qt.Key.Key_Escape);qapp.processEvents()
    else:d.close();qapp.processEvents()
    assert view.dialog is None and view.current_carrier=='고쏙' and t.currentRow()==selected
    assert t.verticalScrollBar().value()==scroll and ports.data==before


def test_unknown_amounts_and_quantities_remain_unknown(qapp):
    data=ClosingData(('2026.11.01','2026.11.30'),(('제이엘','합성 미정','1O0원'),),(('합성 전표','확인 필요','미검수'),))
    view=ClosingWorkspace(MemoryClosingPorts(data));view.show();qapp.processEvents()
    try:
        assert '확인 필요' in view.freight.total.text() and '확인 필요' in view.aj.total.text()
        view.open_print_scope();d=view.dialog
        assert d.snapshot.amount is None and d.snapshot.aj_quantity is None
        assert '확정 운임 합계  확인 필요' in d.summary.toPlainText()
        assert '문서 기재 수량 합계  확인 필요' in d.summary.toPlainText()
        assert view.freight.table.item(0,2).text()=='1O0원'
    finally:
        if view.dialog is not None:view.dialog.done(0)
        view.hide();view.deleteLater();qapp.processEvents()


def test_empty_and_no_carrier_match_show_empty_state_without_stale_selection(qapp):
    data=ClosingData(('2026.11.01','2026.11.30'),(('기타','합성 내역','미정'),),())
    view=ClosingWorkspace(MemoryClosingPorts(data));view.show();qapp.processEvents();events=[];view.record_requested.connect(events.append)
    try:
        view.carriers['제이엘'].click();assert view.freight.empty.isVisible() and view.aj.empty.isVisible()
        assert view.freight.table.currentRow()==-1 and view.print_snapshot().freight_rows==()
        view.request_record('freight',0);assert events==[]
        view.open_print_scope();assert view.dialog.snapshot.amount==0 and view.dialog.snapshot.aj_quantity==0
    finally:
        if view.dialog is not None:view.dialog.done(0)
        view.hide();view.deleteLater();qapp.processEvents()


def test_selection_signal_uses_clicked_source_row_and_does_not_infer_shipments(page,qapp):
    view,_=page;events=[];view.record_requested.connect(events.append)
    view.carriers['고쏙'].click();view.request_record('freight',1)
    assert events[-1].section=='freight' and events[-1].source_index==1 and events[-1].values==FREIGHT[1]
    view.request_record('aj',7);assert events[-1].values==AJ[7]
    count=len(events);view.request_record('freight',0);view.request_record('aj',-1)
    assert len(events)==count
    with pytest.raises(ValueError):view.request_record('unknown',0)


def test_preview_detail_and_back_keep_pending_dates_carrier_and_scroll(qapp):
    from app import PreviewWindow
    window=PreviewWindow();window.show();qapp.processEvents();view=window.page
    try:
        view.carriers['고쏙'].click();view.start.setDate(QDate(2026,11,2));table=view.freight.table
        table.setCurrentCell(19,0);table.scrollToItem(table.item(19,0));qapp.processEvents();position=table.verticalScrollBar().value()
        index=table.model().index(19,0);QTest.mouseClick(table.viewport(),Qt.MouseButton.LeftButton,pos=table.visualRect(index).center());qapp.processEvents()
        assert window.pages.currentWidget() is window.detail and FREIGHT[19][0] in window.detail_text.toPlainText()
        assert '합성 출고 B' in window.detail_text.toPlainText() and '실제 출고 상세' in window.detail.findChildren(type(view.applied))[1].text()
        window.back.click();qapp.processEvents()
        assert window.pages.currentWidget() is view and view.current_carrier=='고쏙'
        assert view.start.date()==QDate(2026,11,2) and not view.print_button.isEnabled()
        assert table.currentRow()==19 and table.verticalScrollBar().value()==position
    finally:window.close();window.deleteLater();qapp.processEvents()


def test_1920_panels_actions_numeric_alignment_and_large_fonts(page,qapp):
    view,_=page;assert view.freight.geometry().top()==view.aj.geometry().top()
    assert view.freight.geometry().right()<view.aj.geometry().left()
    for panel,column in ((view.freight,2),(view.aj,1)):
        assert panel.table.item(0,column).textAlignment()==panel.table.horizontalHeaderItem(column).textAlignment()
        assert panel.table.item(0,column).textAlignment() & Qt.AlignmentFlag.AlignRight
        assert panel.table.font().family()=='Pretendard' and panel.table.font().pixelSize()==18
    assert all(button.height()>=48 for button in view.findChildren(QPushButton))
    view.open_print_scope();qapp.processEvents();d=view.dialog
    assert d.height()<1009 and d.width()<1920
    assert d.rect().contains(d.buttons['close'].geometry().translated(d.buttons['close'].parentWidget().pos()))


def test_aj_warning_survives_selection_and_repainting(page,qapp):
    view,_=page;t=view.aj.table;index=t.model().index(0,0);delegate=t.itemDelegate()
    assert index.data(Qt.ItemDataRole.BackgroundRole).color().getRgb()==(244,151,67,102)
    plans=[]
    for selected in (False,True):
        option=QStyleOptionViewItem();option.rect=QRect(0,0,300,80);option.font=t.font();option.palette=t.palette()
        option.state=QStyle.StateFlag.State_Enabled|(QStyle.StateFlag.State_Selected if selected else QStyle.StateFlag.State_None)
        image=QImage(300,80,QImage.Format.Format_ARGB32);image.fill(Qt.GlobalColor.white)
        for _ in range(2):
            painter=QPainter(image);delegate.paint(painter,option,index);painter.end()
            assert image.pixelColor(8,70).name()=='#fbd5b4'
        plans.append(delegate.plan(index,option))
        assert int(delegate.paint_font(option,selected).weight())==(600 if selected else 400)
        if selected:assert image.pixelColor(1,30).name()=='#155eef'
    assert plans[0]==plans[1]


def test_radio_keyboard_and_modal_prevent_unintended_navigation(page,qapp):
    view,_=page;events=[];view.record_requested.connect(events.append)
    view.carriers['전체'].setFocus();QTest.keyClick(view.carriers['전체'],Qt.Key.Key_Right);qapp.processEvents()
    assert view.current_carrier=='제이엘' and len(view.print_snapshot().aj_rows)==26
    view.open_print_scope();original=view.dialog;view.open_print_scope();view.request_record('aj',0)
    assert view.dialog is original and events==[]


def test_assets_use_existing_pinned_printer_and_license():
    root=Path(__file__).parents[1]/'closing_ui/assets';origin=json.loads((root/'ORIGIN.json').read_text(encoding='utf-8'))
    assert origin['version']=='1.75.0'
    for local,key in (('printer.svg','icons/printer.svg'),('LICENSE-Lucide.txt','LICENSE-Lucide.txt')):
        assert hashlib.sha256((root/local).read_bytes()).hexdigest()==origin['files'][key]
    assert 'ISC License' in (root/'LICENSE-Lucide.txt').read_text(encoding='utf-8')


def test_view_does_not_change_application_palette_or_fetch_again(qapp):
    class Ports(MemoryClosingPorts):
        calls=0
        def snapshot(self):self.calls+=1;return super().snapshot()
    ports=Ports();palette=QPalette(qapp.palette());font=qapp.font().toString();view=ClosingWorkspace(ports)
    try:
        view.carriers['제이엘'].click();view.start.setDate(QDate(2026,11,2));view.print_snapshot()
        assert ports.calls==1 and ports.data.freight_rows==FREIGHT and ports.data.aj_rows==AJ
        assert qapp.palette()==palette and qapp.font().toString()==font
    finally:view.deleteLater();qapp.processEvents()


def test_invalid_period_is_rejected_without_inventing_today(qapp):
    data=ClosingData(('미확인','2026.11.30'),(),())
    with pytest.raises(ValueError):ClosingWorkspace(MemoryClosingPorts(data))
