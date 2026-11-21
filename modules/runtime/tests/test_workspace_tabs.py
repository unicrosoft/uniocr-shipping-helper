from dataclasses import asdict
import threading
import pytest
from PySide6.QtGui import QPalette
from PySide6.QtCore import Qt, QDate
from PySide6.QtTest import QTest
from conftest import wait


@pytest.mark.menu_integration
def test_actual_tab_theme_veto_preserves_editor_and_database(qapp, assembled):
    from shipping_store import Shipment
    from shipping_ui import ShipmentEditor
    palette = QPalette(qapp.palette()); module = assembled()
    host = module.host; menu = host.menu
    record = module.store.save(Shipment(customer='합성 거래처', shipping_company='jiwoo', request_date='2026-11-12'))
    module.shipping.workspace.day.setDate(QDate(2026, 11, 12)); module.shipping.workspace.refresh()
    before = asdict(module.store.get(record.id))
    editor = ShipmentEditor(module.store, module.store.get(record.id), module.shipping.workspace)
    module.shipping.workspace.editor = editor
    editor.inputs['customer'].setText('미저장 입력')
    try:
        menu.navigation.setCurrentIndex(2)
        assert menu.current_key == 'shipping' and menu.navigation.currentIndex() == 1
        host.theme_choice.setCurrentIndex(1)
        assert host.workspace_theme.name == 'dark' and host.theme_choice.currentIndex() == 0
        assert editor.inputs['customer'].text() == '미저장 입력' and asdict(module.store.get(record.id)) == before
    finally:
        editor.inputs['customer'].setText(record.customer); editor.reject()
        module.shipping.workspace.editor = None; editor.deleteLater()
    host.theme_choice.setCurrentIndex(1)
    assert host.workspace_theme.name == 'light' and qapp.palette() == palette
    assert menu.select('ocr') and menu.select('home') and menu.select('shipping')
    assert module.shipping.workspace.day.date() == QDate(2026, 11, 12)
    assert asdict(module.store.get(record.id)) == before


@pytest.mark.menu_integration
def test_busy_ocr_can_finish_on_hidden_tab_without_recreating_or_switching(qapp, assembled, samples):
    from core import Word
    module = assembled(); host = module.host; ocr = module.ocr
    entered = threading.Event(); release = threading.Event()
    class Engine:
        def recognize(self, image, *, enhance=False):
            entered.set()
            assert release.wait(15), 'UI did not release owned synthetic OCR'
            return [Word('합성 원문', ((10,10),(100,10),(100,40),(10,40)), 0, 0, .99)]
    ocr.worker.ocr = Engine()
    page = ocr.ocr_page; shipping = module.shipping
    try:
        ocr.start(str(samples/'sample.png'), 0)
        wait(qapp, entered.is_set)
        assert ocr.busy and host.menu.current_key == 'ocr'
        assert host.menu.select('shipping') and host.menu.select('home')
        release.set(); wait(qapp, lambda: not ocr.busy)
        assert host.menu.current_key == 'home' and not ocr.worker.cancelled.is_set()
        assert ocr.ocr_page is page and module.shipping is shipping
        assert [w.text for w in ocr.view.words] == ['합성 원문'] and ocr.original_words == tuple(ocr.view.words)
        host.menu.select('ocr'); ocr.view.select([0]); ocr.view.zoom(1.2)
        before = set(ocr.view.selected), ocr.view.transform(), ocr.preview.toPlainText()
        host.menu.select('shipping'); host.theme_choice.setCurrentIndex(1); host.menu.select('ocr')
        assert (set(ocr.view.selected), ocr.view.transform(), ocr.preview.toPlainText()) == before
    finally: release.set()


@pytest.mark.shipping_module
def test_standalone_keeps_original_host_and_no_workspace_theme(qapp, assembled):
    module = assembled('shipping')
    assert not hasattr(module.host, 'theme_choice') and not hasattr(module.host, 'menu')
    assert module.shipping.workspace.styleSheet().find('QWidget#shippingWorkspace') >= 0
    assert not hasattr(module.shipping, 'workspace_theme')


@pytest.mark.menu_integration
def test_ocr_preview_and_document_list_have_readable_local_dark_palette(qapp, assembled):
    module = assembled(); module.reveal_ocr(); qapp.processEvents()
    preview = module.ocr.preview; listing = module.ocr.documents.list
    preview.setPlainText('원문 미리보기')
    assert module.ocr.ocr_page.property('commonOCRDesign')
    assert preview.palette().color(QPalette.ColorRole.Text).lightness() < 128
    assert listing.palette().color(QPalette.ColorRole.Text).lightness() < 128
    scene = module.ocr.view.scene()
    module.host.theme_choice.setCurrentIndex(1); qapp.processEvents()
    assert preview.palette().color(QPalette.ColorRole.Text).lightness() < 128
    assert preview.toPlainText() == '원문 미리보기' and module.ocr.view.scene() is scene
