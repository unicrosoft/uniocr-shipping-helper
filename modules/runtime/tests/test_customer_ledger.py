"""Opening a read-only report must never replace an unsaved shipment editor."""
from PySide6.QtWidgets import QDialog
from shipping_store import Shipment
from shipping_ui import ShipmentEditor


def test_customer_ledger_entry_protects_unsaved_editor(qapp,assembled):
    m=assembled();w=m.shipping.workspace
    r=m.store.save(Shipment(customer='합성 입력 보호 거래처',shipping_company='jiwoo'))
    before=m.store.connection.serialize();e=ShipmentEditor(m.store,r,w);w.editor=e
    try:
        e.inputs['unloading_place'].setText('아직 저장하지 않은 합성 하차지')
        w.customer_ledger_action.trigger()
        assert w.closing_dialog is None and '입력은 유지' in w.notice.text()
        assert e.inputs['unloading_place'].text()=='아직 저장하지 않은 합성 하차지'
        assert m.store.connection.serialize()==before
    finally:
        w.editor=None;e.done(QDialog.DialogCode.Rejected);e.deleteLater();qapp.processEvents()
