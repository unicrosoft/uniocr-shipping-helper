"""Required captions follow existing operations; no storage/completion changes."""
from contextlib import closing
import pytest
from PySide6.QtWidgets import QApplication,QWidget
from PySide6.QtCore import QPoint,QRect
from shipping_store import ShippingStore,Shipment
from shipping_ui import ShipmentEditor
from uni_ui.design import apply_design


@pytest.fixture(scope='module')
def qapp():
    app=QApplication.instance() or QApplication([]);app.setQuitOnLastWindowClosed(False);return app


def required(caption,control):
    assert caption.property('uniRequired') and '#B42318' in caption.text()
    assert '필수' in control.accessibleName()


def release(qapp,*widgets):
    for widget in widgets:
        if hasattr(widget,'done'):widget.done(0)
        else:widget.hide()
        widget.deleteLater()
    qapp.processEvents()


def test_shipping_optional_schedule_ocr_exception_and_conditional_cancellation(qapp,tmp_path):
    with closing(ShippingStore(tmp_path/'shipping.db')) as s:
        before=s.connection.serialize();d=ShipmentEditor(s,Shipment())
        required(d.required_labels[d.inputs['customer']],d.inputs['customer'])
        required(d.required_labels[d.shipping_company],d.shipping_company)
        assert not d.required_labels[d.loading].property('uniRequired')
        assert not d.required_labels[d.inputs['unloading_place']].property('uniRequired')
        d.show();qapp.processEvents()
        d.status.setCurrentIndex(d.status.findData('cancelled'));qapp.processEvents()
        required(d.required_labels[d.cancel_reason],d.cancel_reason)
        d.status.setCurrentIndex(d.status.findData('active'));qapp.processEvents()
        assert not d.required_labels[d.cancel_reason].property('uniRequired') and '필수' not in d.cancel_reason.accessibleName()
        assert s.connection.serialize()==before
        release(qapp,d)
        review=ShipmentEditor(s,Shipment(),customer_required=False)
        assert not review.required_labels[review.inputs['customer']].property('uniRequired')
        release(qapp,review)


def test_movement_and_aj_review_have_distinct_required_fields(qapp,tmp_path):
    from kpp_movement_ui import MovementEditor
    from pallet_ui import ActionDialog,EntryEditor
    with closing(ShippingStore(tmp_path/'shipping.db')) as s:
        before=s.connection.serialize();d=MovementEditor(s)
        assert len(d.required_labels)==8
        for control,caption in d.required_labels.items():required(caption,control)
        assert d.memo not in d.required_labels and not s.movements.list()
        review=ActionDialog('기재 수량 검수',quantity=True)
        actual=ActionDialog('실제 이동 확인',quantity=True,actual=True)
        assert review.note not in review.required_labels and actual.note in actual.required_labels
        old=EntryEditor(s,[])
        old.kind.setCurrentIndex(old.kind.findData('adjust'))
        required(old.reason_caption,old.why)
        old.kind.setCurrentIndex(old.kind.findData('out'))
        assert not old.reason_caption.property('uniRequired')
        assert s.connection.serialize()==before
        release(qapp,d,review,actual,old)


def test_calendar_weekday_only_for_weekly_and_journal_content_is_required(qapp,tmp_path):
    from work_calendar.store import CalendarStore
    from work_calendar.page import CalendarPage
    from work_calendar.editor import EventEditor
    from work_journal.store import JournalStore
    from work_journal.page import JournalPage
    with closing(CalendarStore(tmp_path/'calendar.db')) as store:
        page=CalendarPage(store);d=EventEditor(store,'2026-11-24',page)
        for control,caption in d.required_labels.items():required(caption,control)
        assert not d.weekday_label.property('uniRequired')
        d.kind.setCurrentIndex(d.kind.findData('weekly'));required(d.weekday_label,d.weekday)
        d.kind.setCurrentIndex(d.kind.findData('monthly'));assert not d.weekday_label.property('uniRequired')
        assert not store.occurrences('2026-11-01','2026-11-30')
        release(qapp,d,page)
    with closing(JournalStore(tmp_path/'journal.db')) as store:
        page=JournalPage(store)
        from work_journal.design import apply_journal_design
        from PySide6.QtCore import Qt
        apply_journal_design(page)
        for caption,control in ((page.todo.new_caption,page.todo.new_text),(page.todo.edit_caption,page.todo.edit_text),(page.entries.day_caption,page.entries.day),(page.entries.body_caption,page.entries.body)):required(caption,control)
        assert page.entries.body_caption.textFormat()==Qt.TextFormat.RichText
        assert not store.todos() and not store.entries('2026-11-24')
        release(qapp,page)


def test_jl_copy_requirements_are_not_draft_save_or_automatic_completion(qapp,tmp_path):
    from jl_ui import RequestDialog,ConfirmationDialog,CompanySelection
    with closing(ShippingStore(tmp_path/'shipping.db')) as s:
        r=s.save(Shipment(customer='합성 검수',shipping_company='jiwoo',dispatch_method='jl'))
        before=s.connection.serialize();d=RequestDialog(s,r)
        assert all('복사 시 필수' in c.toolTip() for c in d.required_labels.values())
        required(d.quantity_caption,d.inputs['boxes'])
        form=d.input_pane.widget().layout()
        assert form.getWidgetPosition(d.inputs['unloading_place'])[0]<form.getWidgetPosition(d.quantity_caption)[0]<form.getWidgetPosition(d.inputs['pallet_kind'])[0]
        assert not d.quantity_labels['pallet_quantity'].property('uniRequired')
        d.inputs['boxes'].setText('864')
        assert not d.quantity_labels['pallet_quantity'].property('uniRequired')
        d.inputs['pallet_quantity'].setText('12');required(d.quantity_labels['pallet_kind'],d.inputs['pallet_kind'])
        d.inputs['pallet_kind'].setText('AJ');required(d.quantity_labels['pallet_quantity'],d.inputs['pallet_quantity'])
        d.inputs['unloading_time'].setText('11:00');required(d.quantity_labels['unloading_date'],d.inputs['unloading_date'])
        d.inputs['unloading_time'].clear();assert not d.quantity_labels['unloading_date'].property('uniRequired')
        e=ConfirmationDialog(s,r)
        assert set(e.required_labels)=={e.inputs[k] for k in ('driver','vehicle','phone','confirmed_fare')}
        company=CompanySelection([r]);assert 2 in company.table.horizontalHeader().required_columns
        assert s.connection.serialize()==before and not any(t.state=='done' for t in s.get(r.id).tasks)
        release(qapp,d,e,company)


def test_sales_markers_leave_unfinished_draft_allowed_and_tax_optional(qapp,tmp_path):
    from test_sales_ui import seed
    from sales_ui import SalesEditor
    with closing(ShippingStore(tmp_path/'shipping.db')) as s:
        r,_=seed(s);d=SalesEditor(s,s.sales.candidate(r.id));before=s.connection.serialize()
        assert not d.confirm_button.isEnabled() and d.draft_button.isEnabled()
        assert set(d.grid.horizontalHeader().required_columns)=={0,1,2}
        assert not d.why_caption.property('uniRequired')
        assert s.connection.serialize()==before
        release(qapp,d)


@pytest.mark.parametrize('kind',['shipping','movement','calendar','journal','jl','confirmation','sales','company','rules','dictionary','proof'])
def test_actual_marker_windows_keep_save_and_text_accessible(qapp,tmp_path,kind):
    owner=QWidget();apply_design(owner);extra=[];stores=[]
    s=ShippingStore(tmp_path/'shipping.db');stores.append(s)
    try:
        if kind=='shipping':d=ShipmentEditor(s,Shipment(),owner)
        elif kind=='movement':
            from kpp_movement_ui import MovementEditor
            d=MovementEditor(s,owner)
        elif kind=='calendar':
            from work_calendar.store import CalendarStore
            from work_calendar.page import CalendarPage
            from work_calendar.editor import EventEditor
            store=CalendarStore(tmp_path/'calendar.db');stores.append(store);page=CalendarPage(store);extra.append(page);d=EventEditor(store,'2026-11-24',page)
        elif kind=='journal':
            from work_journal.store import JournalStore
            from work_journal.page import JournalPage
            store=JournalStore(tmp_path/'journal.db');stores.append(store);d=JournalPage(store)
            from work_journal.design import apply_journal_design
            apply_journal_design(d);d.resize(640,480);d.tabs.setCurrentIndex(1)
        elif kind in ('jl','confirmation','company','proof'):
            from jl_ui import RequestDialog,ConfirmationDialog,CompanySelection
            r=s.save(Shipment(customer='합성 화면 확인',shipping_company='jiwoo',dispatch_method='jl'))
            if kind=='company':d=CompanySelection([r],owner)
            elif kind=='jl':d=RequestDialog(s,r,owner)
            elif kind=='proof':
                from proof_ui import ProofDialog
                d=ProofDialog(s,r,'receipt',owner)
            else:d=ConfirmationDialog(s,r,owner)
        elif kind=='sales':
            from test_sales_ui import seed
            from sales_ui import SalesEditor
            r,_=seed(s);d=SalesEditor(s,s.sales.candidate(r.id),owner)
        elif kind=='rules':
            from dispatch_rules_ui import RuleEditor
            from dispatch_rule_settings import RuleSettings
            from uni_data.dispatch_rules import defaults
            d=RuleEditor(RuleSettings(tmp_path/'rules.ini'),defaults(),owner)
        else:
            from dictionary_ui import DictionaryEditor
            d=DictionaryEditor(s,owner)
        apply_design(d)
        if qapp.platformName()=='windows':
            area=d.screen().availableGeometry();d.resize(min(d.width(),area.width()-48),min(d.height(),area.height()-48));d.move(area.topLeft()+QPoint(16,16))
        d.show();qapp.processEvents()
        if qapp.platformName()=='windows':assert d.screen().availableGeometry().contains(d.frameGeometry())
        if hasattr(d,'save_button'):
            button=d.save_button
            assert button.isVisible() and d.rect().contains(QRect(button.mapTo(d,QPoint()),button.size()))
        assert d.grab().save(str(tmp_path/(kind+'-required.png')))
        release(qapp,d,*extra)
    finally:
        owner.hide();owner.deleteLater();qapp.processEvents()
        for store in reversed(stores):store.close()
