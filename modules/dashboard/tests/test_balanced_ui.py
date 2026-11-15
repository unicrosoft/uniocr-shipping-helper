"""Balanced layout contracts. All records and settings come from temporary fixtures."""
from dataclasses import asdict
import pytest
from PySide6.QtCore import Qt,QRect
from PySide6.QtGui import QColor,QPalette,QImage,QPainter
from PySide6.QtTest import QSignalSpy,QTest
from PySide6.QtWidgets import QLabel,QToolButton,QStyleOptionViewItem
from shipping_store import Task
from test_dashboard import record


def test_heading_and_inquiry_share_one_row(workspace,qapp):
    workspace.resize(1000,820);qapp.processEvents()
    heading=workspace.dashboard_heading;nav=workspace.inquiry_navigation
    assert heading.parentWidget() is workspace.heading_bar
    assert nav.parentWidget() is workspace.heading_bar
    assert heading.geometry().center().y()==nav.geometry().center().y()
    assert workspace.heading_bar.height()<45
    assert workspace.inquiry_buttons['all'].isVisible()


def test_existing_task_shortcuts_are_identifiable_and_preserve_long_original(store,workspace,qapp):
    value=record(store,special='전달사항 원문\n'*35);before=asdict(value)
    workspace.refresh();qapp.processEvents();d=workspace.detail;nav=d.priority_label
    workspace.activateWindow();assert QTest.qWaitForWindowActive(workspace,3000)
    assert any('업무 바로가기' in label.text() for label in nav.findChildren(QLabel))
    assert '체크리스트' in nav.toggle.text() and '이동' in nav.toggle.toolTip()
    writes=store.connection.total_changes
    nav.toggle.click();qapp.processEvents()
    action,control=next((a,b) for a,b in zip(nav.actions,nav.buttons) if a.target=='task' and a.label=='영수증 처리')
    d.ensureWidgetVisible(control);control.click();qapp.processEvents()
    assert d.task_toggles[action.field].hasFocus()
    assert d.special_text.text()==value.special and asdict(store.get(value.id))==before
    assert store.connection.total_changes==writes


@pytest.mark.parametrize('width,columns,height',[(1000,6,56),(720,3,48),(520,3,48)])
def test_six_cards_compact_and_reachable(workspace,qapp,width,columns,height):
    workspace.resize(width,820);qapp.processEvents()
    assert workspace.dashboard.columns==columns
    assert len(workspace.dashboard.cards)==6
    for card in workspace.dashboard.cards.values():
        assert card.height()==height and card.width()>140
        assert workspace.dashboard.rect().contains(card.geometry())
        assert card.value.isVisible() and card.caption.isVisible()
        assert '카드끼리 겹칠 수 있어' in card.toolTip()
    assert workspace.splitter.height()>400


def test_proof_and_actions_precede_all_original_information(store,workspace,qapp):
    from uni_data import delivery_storage
    value=record(store,special='아주 긴 특이사항 원문\n'*30,loading_place='')
    delivery_storage.set_completed(store,value,True,0)
    before=asdict(store.get(value.id));writes=store.connection.total_changes
    workspace.refresh();d=workspace.detail
    assert d.proof_attention.objectName()=='proofAttention'
    indices=[workspace.workbench.work_layout.indexOf(w) for w in (d.task_page,d.proof_attention,d.proof_actions,d.priority_label)]
    assert indices==sorted(indices) and min(indices)>=0
    assert d.layout.indexOf(d.special_text)<d.layout.indexOf(d.basic_info)<d.layout.indexOf(d.items_section)
    assert all(a.target!='proof' for a in d.priority_label.actions)
    assert d.dispatch_notice and d.layout.indexOf(d.dispatch_notice)<d.layout.indexOf(d.basic_info)
    assert d.dispatch_notice.toolTip()
    assert d.calendar_reason and d.layout.indexOf(d.calendar_reason)<d.layout.indexOf(d.items_section)
    assert d.special_text.text()==value.special
    assert asdict(store.get(value.id))==before and store.connection.total_changes==writes


def test_refresh_keeps_each_proof_category_signal_single(store,workspace,qapp):
    from uni_data import delivery_storage
    value=record(store);delivery_storage.set_completed(store,value,True,0)
    for _ in range(4):workspace.refresh();qapp.processEvents()
    d=workspace.detail
    # This unit test checks emission; the existing module probe opens the real dialog.
    d.proof_requested.disconnect()
    spy=QSignalSpy(d.proof_requested);writes=store.connection.total_changes
    buttons=d.proof_actions.findChildren(QToolButton)
    assert len(buttons)==2
    for index,category in enumerate(('@receipt','@slip')):
        d.ensureWidgetVisible(buttons[index]);QTest.mouseClick(buttons[index],Qt.MouseButton.LeftButton)
        assert spy.count()==index+1 and spy.at(index)==[value.id,category]
    assert store.connection.total_changes==writes


def test_clear_proof_state_moves_nonwarning_controls_below_tasks(store,workspace):
    record(store);workspace.refresh();d=workspace.detail
    assert d.proof_attention.objectName()=='muted'
    layout=workspace.workbench.work_layout
    assert layout.indexOf(d.task_page)<layout.indexOf(d.proof_actions)<layout.indexOf(d.priority_label)
    assert d.layout.indexOf(d.special_text)<d.layout.indexOf(d.basic_info)


def test_existing_nine_tasks_and_detail_scroll_survive_refresh(store,workspace,qapp):
    value=record(store,special='긴 원문\n'*40)
    value.tasks.extend(Task(title='기존 사용자 업무 '+str(i)) for i in range(4))
    value=store.save(value);before=asdict(value);workspace.refresh();qapp.processEvents();d=workspace.detail
    assert len(d.task_toggles)==9
    d.verticalScrollBar().setValue(d.verticalScrollBar().maximum());qapp.processEvents()
    scroll=d.verticalScrollBar().value();assert scroll>0
    workspace.refresh();qapp.processEvents()
    assert d.verticalScrollBar().value()==scroll
    assert len(d.task_toggles)==9 and asdict(store.get(value.id))==before


def test_visit_details_keep_visit_schedule_and_dispatch_exclusion(store,workspace):
    record(store,shipment_type='visit',visit_date='2034-06-21',visit_start='10:30',visit_end='11:00',visit_place='합성 수령 장소')
    workspace.refresh();d=workspace.detail
    assert d.basic_values['방문 장소'].text()=='합성 수령 장소'
    assert '10:30' in d.basic_values['방문 예정'].text()
    assert not d.jl_button.isEnabled() and not d.confirmation_button.isEnabled()
    assert d.basic_values['배차 접수'].text()=='해당 없음'


def test_dark_workspace_has_readable_cards_and_warning(store,tmp_path,qapp):
    from shipping_ui import ShippingWorkspace
    from shipping_sort_settings import SortSettings
    original=qapp.palette();palette=QPalette(original)
    palette.setColor(QPalette.ColorRole.Window,QColor('#202226'))
    palette.setColor(QPalette.ColorRole.WindowText,QColor('#edf0f4'))
    qapp.setPalette(palette)
    w=None
    try:
        w=ShippingWorkspace(store,sort_settings=SortSettings(tmp_path/'dark.ini'))
        w.resize(1000,820);w.show();qapp.processEvents()
        style=w.styleSheet()
        assert 'background:#282b30' in style and 'color:#edf0f4' in style
        assert 'background:#5c4b22' in style and 'color:#fff4ce' in style
        assert not w.dashboard.cards['all'].value.styleSheet()
        card=w.dashboard.cards['all'];fg=card.value.palette().color(QPalette.ColorRole.WindowText)
        assert fg.lightness()>180
    finally:
        if w is not None:w.dispatch_timer.stop();w.close();w.deleteLater();qapp.processEvents()
        qapp.setPalette(original)


@pytest.mark.parametrize('text,window,expected',[('#27292d','#202226','#ffffff'),('#edf0f4','#ffffff','#282b30')])
def test_list_uses_its_actual_text_scheme_when_shell_palette_differs(store,workspace,text,window,expected):
    record(store);workspace.refresh()
    listing=workspace.daily_list;delegate=listing.itemDelegate()
    index=listing.model().index(0,0);option=QStyleOptionViewItem()
    option.rect=QRect(0,0,320,68);option.font=listing.font()
    option.palette.setColor(QPalette.ColorRole.Window,QColor(window))
    option.palette.setColor(QPalette.ColorRole.Text,QColor(text))
    image=QImage(320,68,QImage.Format.Format_ARGB32);image.fill(QColor('#ff00ff'))
    painter=QPainter(image)
    try:delegate.paint(painter,option,index)
    finally:painter.end()
    assert image.pixelColor(160,61).name()==expected
