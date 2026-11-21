from dataclasses import asdict
from PySide6.QtGui import QPalette
from shipping_store import Shipment,Item

def sample(store,**changes):
    values=dict(customer='합성 거래처',shipping_company='jiwoo',request_date='2034-06-21',loading_date='2034-06-21',unloading_date='2034-06-21',
                loading_place='합성 상차지',unloading_place='합성 하차지',items=[Item('합성 종이컵','24','박스','6.5온스','원문 비고')],special='특이사항 원문\n원문 그대로 보존')
    values.update(changes);return store.save(Shipment(**values))

def test_dashboard_text_is_not_clipped_after_narrow_to_maximized_reflow(env,qapp):
    from shipping_design import apply_shipping_design
    owner,w,store=env;sample(store);w.refresh();apply_shipping_design(w)
    before=store.connection.serialize()
    for width in (640,1220,1920,640,1920):
        # The integrated shell reapplies its scoped background on theme changes;
        # Qt repolishes descendants even when the shipping design stays light.
        owner.setStyleSheet('QMainWindow {background:'+('#F8FAFC' if width==1920 else '#171B23')+';}')
        owner.resize(width,1009)
        for _ in range(6):qapp.processEvents()
        for card in w.dashboard.cards.values():
            assert w.dashboard.rect().contains(card.geometry()),(width,w.dashboard.size(),card.geometry())
            for label in (card.caption,card.value,card.hint):
                if label.isVisible():
                    assert label.height()>=label.sizeHint().height(),(width,card.key,label.text(),label.size(),label.sizeHint())
    assert store.connection.serialize()==before

def test_narrow_delivery_control_is_reachable_after_sidebar_width_is_reserved(env,qapp):
    from PySide6.QtCore import QPoint
    from PySide6.QtTest import QTest
    from shipping_design import apply_shipping_design
    from uni_ui.pages import PageMenu,PageSpec,Page
    owner,w,store=env;sample(store);w.refresh();apply_shipping_design(w)
    before=store.connection.serialize()
    owner.takeCentralWidget()
    menu=PageMenu([PageSpec('shipping','출고도우미',lambda:Page(w))],navigation_mode='sidebar')
    owner.setCentralWidget(menu);menu.select('shipping')
    owner.setMinimumSize(640,445);owner.resize(640,445);qapp.processEvents();w.workbench.choose(1);qapp.processEvents()
    assert owner.width()==640 and menu.compact_button.isVisible()
    assert w.width()==menu.stack.width()==menu.width()-menu.compact_bar.width()
    scroll=w.workbench.work_scroll;control=w.detail.delivery_button
    scroll.ensureWidgetVisible(control,4,4);QTest.qWait(30);qapp.processEvents()
    outer=w.high_visibility_design.scroll;outer.ensureWidgetVisible(control,4,4);qapp.processEvents()
    rect=control.rect().translated(control.mapTo(scroll.viewport(),QPoint()))
    assert scroll.viewport().rect().contains(rect),(scroll.viewport().rect(),rect)
    assert outer.viewport().rect().contains(control.rect().translated(control.mapTo(outer.viewport(),QPoint())))
    assert control.isVisible() and control.height()>=48
    assert store.connection.serialize()==before

def test_opt_in_changes_presentation_without_query_or_data_writes(env,qapp):
    from shipping_design import apply_shipping_design
    owner,w,store=env;record=sample(store);w.refresh();before=asdict(store.get(record.id))
    rows=list(w.rows);writes=store.connection.total_changes;palette=QPalette(qapp.palette());font=qapp.font().toString()
    queries=[];store.connection.set_trace_callback(queries.append)
    design=apply_shipping_design(w)
    store.connection.set_trace_callback(None);assert queries==[]
    qapp.processEvents()
    assert w.property('shippingDesignEnabled') is True and design is apply_shipping_design(w)
    assert list(w.rows)==rows and asdict(store.get(record.id))==before and store.connection.total_changes==writes
    assert qapp.palette()==palette and qapp.font().toString()==font
    assert w.day.displayFormat()=='yyyy.MM.dd' and w.day.date().toString('yyyy-MM-dd')=='2034-06-21'
    assert w.day.width()>=208

def test_editor_design_keeps_unknowns_items_and_required_rules(env,qapp):
    from shipping_design import apply_shipping_design
    from shipping_ui import ShipmentEditor
    owner,w,store=env;apply_shipping_design(w)
    record=Shipment(customer='미정 일정 합성',shipping_company='jiwoo',items=[Item('품목 원문','1O','박스','규격 원문','비고 원문')])
    editor=ShipmentEditor(store,record,w)
    try:
        editor.show();qapp.processEvents()
        assert asdict(editor.value())==asdict(record)
        assert editor.save_button.height()>=48 and editor.loading.value()=='' and editor.unloading.value()==''
        assert editor.items.itemDelegate().metaObject().className()=='RowDelegate'
    finally:editor.hide();editor.deleteLater()


def test_editor_customer_tab_moves_to_recipient_without_changing_input(env,qapp):
    from shipping_design import apply_shipping_design
    from shipping_ui import ShipmentEditor
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    _,w,store=env;apply_shipping_design(w)
    record=Shipment(customer='탭 이동 합성',shipping_company='jiwoo')
    editor=ShipmentEditor(store,record,w)
    try:
        editor.show();editor.activateWindow();qapp.processEvents()
        editor.inputs['customer'].setFocus();qapp.processEvents()
        QTest.keyClick(editor.inputs['customer'],Qt.Key.Key_Tab);qapp.processEvents()
        assert editor.focusWidget() is editor.inputs['recipient']
        assert asdict(editor.value())==asdict(record)
    finally:editor.hide();editor.deleteLater()


def test_preview_uses_shipping_ports_for_real_inquiry_navigation(qapp,tmp_path):
    import runpy
    from pathlib import Path
    helper=runpy.run_path(str(Path(__file__).resolve().parents[3]/'scripts/preview-shipping-design.py'))
    owner=helper['PreviewWindow'](tmp_path)
    try:
        owner.show();qapp.processEvents()
        owner.workspace.inquiry_buttons['all'].click();qapp.processEvents()
        assert owner.workspace.mode=='search' and owner.workspace.pages.currentIndex()==1
        owner.workspace.inquiry_buttons['day'].click();qapp.processEvents()
        assert owner.workspace.mode=='day' and owner.workspace.pages.currentIndex()==0
    finally:owner.close();owner.deleteLater();qapp.processEvents()


def test_tool_button_text_toolbar_and_dynamic_checklist_are_accessible(env,qapp):
    from shipping_design import apply_shipping_design
    from PySide6.QtCore import Qt
    from PySide6.QtWidgets import QToolButton
    _,w,store=env;sample(store);w.refresh();apply_shipping_design(w);qapp.processEvents()
    for control in (w.request_button,w.detail.delivery_button,w.detail.confirmation_button):
        assert control.toolButtonStyle()==Qt.ToolButtonStyle.ToolButtonTextBesideIcon
        assert control.text() and control.height()>=48
    for control in w.daily_heading_bar.findChildren(QToolButton):
        assert w.daily_heading_bar.rect().contains(control.geometry())
    before=[(t.id,t.state,t.completed_at) for t in w.current.tasks]
    for _ in range(3):w.refresh();qapp.processEvents()
    assert [(t.id,t.state,t.completed_at) for t in w.current.tasks]==before
    assert all(t.width()>=32 for t in w.detail.task_toggles.values())
    assert all(b.height()>=48 for b in w.detail.task_menu_buttons.values())


def test_native_item_editor_ctrl_s_saves_quantity_and_reopens_unknown_dates(env,qapp):
    from shipping_design import apply_shipping_design
    from shipping_ui import ShipmentEditor
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from shipping_store import ShippingStore
    _,w,store=env;apply_shipping_design(w)
    original=Shipment(customer='키보드 합성',shipping_company='jiwoo',special='변경하지 않을 원문',items=[Item('품목','1','박스','규격','비고 원문')])
    editor=ShipmentEditor(store,original,w)
    try:
        editor.show();editor.activateWindow();qapp.processEvents();editor.tabs.setCurrentIndex(1)
        editor.items.setCurrentCell(0,1);editor.items.editItem(editor.items.item(0,1));qapp.processEvents()
        field=editor.focusWidget();QTest.keyClick(field,Qt.Key.Key_A,Qt.KeyboardModifier.ControlModifier);QTest.keyClicks(field,'123')
        QTest.keyClick(field,Qt.Key.Key_S,Qt.KeyboardModifier.ControlModifier);qapp.processEvents()
        assert editor.saved and editor.saved.items[0].quantity=='123'
        other=ShippingStore(store.path)
        try:
            saved=other.get(editor.saved.id)
            assert saved.special==original.special and saved.items[0].note=='비고 원문'
            assert not saved.loading_date and not saved.loading_time and not saved.unloading_date
        finally:other.close()
    finally:editor.hide();editor.deleteLater()


def test_required_fields_save_failure_and_unsaved_cancel_preserve_input(env,qapp,monkeypatch):
    from shipping_design import apply_shipping_design
    from shipping_ui import ShipmentEditor
    from shipping_store import ShippingError
    from PySide6.QtWidgets import QMessageBox
    _,w,store=env;apply_shipping_design(w);editor=ShipmentEditor(store,Shipment(),w)
    try:
        editor.show();qapp.processEvents();editor.save()
        assert editor.saved is None and editor.error.text() and store.list()==[]
        editor.inputs['customer'].setText('보호할 합성 입력')
        editor.shipping_company.setCurrentIndex(editor.shipping_company.findData('jiwoo'))
        original_save=store.save
        def fail(record):raise ShippingError('합성 저장 실패')
        monkeypatch.setattr(store,'save',fail);editor.save()
        assert editor.saved is None and editor.error.text()=='합성 저장 실패'
        monkeypatch.setattr(QMessageBox,'question',lambda *a,**k:QMessageBox.StandardButton.Cancel)
        editor.reject();assert editor.isVisible() and editor.inputs['customer'].text()=='보호할 합성 입력'
        assert store.list()==[]
        monkeypatch.setattr(store,'save',original_save);editor.save()
        assert editor.saved and store.get(editor.saved.id).customer=='보호할 합성 입력'
    finally:editor.hide();editor.deleteLater()


def test_visit_and_cancel_restore_keep_existing_state_and_history(env,qapp):
    from shipping_design import apply_shipping_design
    from shipping_ui import ShipmentEditor
    from PySide6.QtCore import QDate
    _,w,store=env
    record=sample(store,shipment_type='visit',visit_date='2034-06-21',visit_start='09:00')
    w.refresh();before=asdict(store.get(record.id));apply_shipping_design(w)
    editor=ShipmentEditor(store,store.get(record.id),w)
    try:
        assert asdict(editor.value())==before
        assert editor.visit_date.value()=='2034-06-21' and editor.visit_start.value()=='09:00'
        assert editor.property('uniDesignDialogRoot') is True
    finally:editor.hide();editor.deleteLater()
    current=store.get(record.id);current.status='cancelled';current.cancel_reason='합성 취소';cancelled=store.save(current)
    w.refresh();current=store.get(record.id);current.status='active';restored=store.save(current);w.refresh()
    assert restored.shipment_type=='visit' and restored.visit_start=='09:00'
    assert len(store.history(record.id))>=2


def test_inquiry_conditions_preserve_filters_and_date_popup_contract(env,qapp):
    from shipping_design import apply_shipping_design
    _,w,store=env;sample(store);w.refresh();apply_shipping_design(w)
    w.show_search();before=w.inquiry.specification(w);writes=store.connection.total_changes
    w.inquiry.open_conditions();qapp.processEvents()
    try:
        assert w.inquiry.dialog.property('uniDesignDialogRoot') is True
        assert w.inquiry.close_button.height()>=48
        assert w.inquiry.start.displayFormat()=='yyyy.MM.dd'
        assert w.inquiry.specification(w)==before and store.connection.total_changes==writes
    finally:w.inquiry.dialog.accept();qapp.processEvents()


def test_day_search_switch_keeps_work_sections_separate_with_scrolling(env,qapp):
    from shipping_design import apply_shipping_design
    _,w,store=env;sample(store);w.refresh();apply_shipping_design(w)
    for width in (1920,1656):
        w.window().resize(width,1009)
        for mode in ('search','day','search'):
            w.set_mode(mode)
            for _ in range(5):qapp.processEvents()
            task=w.detail.task_page
            heading=w.workbench.delivery_heading
            assert task.geometry().bottom()<heading.geometry().top()
            assert w.workbench.delivery_row.geometry().bottom()<w.detail.proof_attention.geometry().top()


def test_warning_complete_and_selected_backgrounds_use_existing_results(env,qapp,tmp_path):
    import runpy
    from pathlib import Path
    from shipping_design import apply_shipping_design
    from PySide6.QtCore import Qt,QRect
    from PySide6.QtGui import QImage,QPainter
    from PySide6.QtWidgets import QStyleOptionViewItem,QStyle
    _,w,store=env;helper=runpy.run_path(str(Path(__file__).resolve().parents[3]/'scripts/preview-shipping-design.py'))
    helper['seed'](store);w.refresh();apply_shipping_design(w)
    assert any(r.get('work_complete') for r in w.rows)
    for rowindex,row in enumerate(w.rows):
        if not (row.get('work_complete') or row.get('proof_status',{}).get('warning')):continue
        modelindex=w.daily_list.model().index(rowindex,0);delegate=w.daily_list.itemDelegate()
        heights=[]
        for selected in (False,True):
            option=QStyleOptionViewItem();option.rect=QRect(0,0,420,200);option.font=w.daily_list.font();option.palette=w.daily_list.palette()
            option.state=QStyle.StateFlag.State_Enabled|(QStyle.StateFlag.State_Selected if selected else QStyle.StateFlag.State_None)
            heights.append(delegate.sizeHint(option,modelindex))
            image=QImage(420,200,QImage.Format.Format_ARGB32);image.fill(Qt.GlobalColor.white);painter=QPainter(image)
            delegate.paint(painter,option,modelindex);painter.end()
            expected='#fff3c4' if row.get('proof_status',{}).get('warning') else '#eef0f2'
            assert image.pixelColor(6,80).name()==expected
            if selected:assert image.pixelColor(2,20).name()=='#155eef'
        assert heights[0]==heights[1]


def test_shipping_page_connects_opt_in_without_starting_other_modules(env,qapp,tmp_path):
    from shipping_page import ShippingPage
    from uni_ui.workspace import DARK,LIGHT
    from PySide6.QtWidgets import QWidget
    _,_,store=env;sample(store);before=store.connection.total_changes
    class Backups:
        def show(self):pass
    page=ShippingPage(store,settings_path=tmp_path/'page.ini',backup_factory=lambda *_:Backups())
    try:
        assert not page.workspace.property('shippingDesignEnabled')
        page.apply_workspace_theme(DARK);design=page.workspace.high_visibility_design
        page.apply_workspace_theme(LIGHT)
        assert page.workspace.high_visibility_design is design
        assert page.workspace.palette().color(QPalette.ColorRole.Text).name()=='#182230'
        assert store.connection.total_changes==before
    finally:page.workspace.dispatch_timer.stop();page.hide();page.deleteLater();qapp.processEvents()
