"""Real page widgets in a menu; OCR execution is separately tested via its runtime."""
from PySide6.QtCore import QDate
from PySide6.QtGui import QImage
from core import Word
from ocr_page import OCRPage
from shipping_page import ShippingPage
from shipping_store import ShippingStore, Shipment
from shipping_ui import ShipmentEditor
from uni_ui.pages import Page, PageSpec, PageMenu
from test_ocr_page import Commands


def test_real_pages_preserve_selection_date_and_pending_edit(qapp, tmp_path):
    store = ShippingStore(tmp_path / 'synthetic.db')
    saved = store.save(Shipment(customer='합성 거래처', shipping_company='jiwoo', request_date='2026-11-10'))
    commands = Commands()
    menu = PageMenu([
        PageSpec('ocr', 'UniOCR', lambda: Page(OCRPage(commands))),
        PageSpec('shipping', '출고도우미', lambda: shipping_factory()),
    ])
    def shipping_factory():
        widget = ShippingPage(store, settings_path=tmp_path / 'settings.ini')
        return Page(widget, widget.may_leave)
    try:
        menu.select('ocr')
        ocr = menu.page('ocr').widget
        image = QImage(300, 180, QImage.Format.Format_RGB888)
        image.fill(0xffffff)
        words = [Word('원문', ((10, 10), (70, 10), (70, 40), (10, 40)), 0, 0, .9)]
        ocr.view.set_page(image, words)
        ocr.view.select([0])
        ocr.preview.setPlainText('원문에서 부분 선택')
        ocr.preview.setTextCursor(ocr.preview.textCursor())
        assert menu.select('shipping')
        shipping = menu.page('shipping').widget
        shipping.workspace.day.setDate(QDate(2026, 11, 10))
        assert shipping.workspace.selected_id == saved.id
        assert menu.select('ocr') and ocr.view.selected == {0}
        assert ocr.preview.toPlainText() == '원문에서 부분 선택'
        assert menu.select('shipping')
        assert shipping.workspace.day.date() == QDate(2026, 11, 10)
        editor = ShipmentEditor(store, store.get(saved.id), shipping.workspace)
        shipping.workspace.editor = editor
        editor.inputs['customer'].setText('저장 전 거래처')
        assert not menu.select('ocr') and editor.inputs['customer'].text() == '저장 전 거래처'
        assert store.get(saved.id).customer == '합성 거래처'
        shipping.workspace.editor = None
        editor.deleteLater()
        assert menu.select('ocr') and ocr.view.words == words
    finally:
        menu.deleteLater()
        store.close()
