"""Actual composed module ownership and palette; isolated paths come from assembled."""
from dataclasses import asdict
import pytest
from PySide6.QtGui import QPalette
from shipping_store import Shipment


@pytest.mark.parametrize('mode,theme',[('menu','light'),('menu','dark'),('shipping','default')])
def test_owned_condition_dialog_blocks_tab_exit_only_while_visible(qapp,assembled,mode,theme):
    composition=assembled(mode);w=composition.shipping.workspace
    if mode=='menu':composition.host.theme_choice.setCurrentIndex(composition.host.theme_choice.findData(theme))
    record=composition.store.save(Shipment(customer='합성 조건 테마',shipping_company='jiwoo'))
    w.show_inquiry('all');qapp.processEvents();before=asdict(composition.store.get(record.id))
    palette=QPalette(qapp.palette());w.inquiry.conditions_button.click();qapp.processEvents()
    assert not composition.shipping.may_leave()
    assert w.inquiry.active_dialog is not None and w.inquiry.company.isVisible()
    if mode=='menu':
        # Step 4 explicitly opts shipping into the high-visibility light design.
        from uni_ui.design import COLORS
        assert w.inquiry.dialog.property('uniDesignDialogRoot')
        assert w.inquiry.dialog.palette().color(QPalette.ColorRole.Window).name()==COLORS['canvas'].lower()
    w.inquiry.dialog.reject();qapp.processEvents()
    assert composition.shipping.may_leave() and w.inquiry.active_dialog is None
    assert asdict(composition.store.get(record.id))==before and qapp.palette()==palette
    w.inquiry.conditions_button.click();qapp.processEvents()
    assert composition.shipping.prepare_close() and w.inquiry.active_dialog is None
