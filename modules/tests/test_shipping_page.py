from dataclasses import asdict
import json
from PySide6.QtCore import QDate
from PySide6.QtWidgets import QDialog, QMainWindow
from shipping_store import ShippingStore, Shipment, Item
from shipping_page import ShippingPage, ShippingModuleWindow
from shipping_ports import ShippingPorts


def record(store, **values):
    return store.save(Shipment(customer='합성 거래처', shipping_company='jiwoo',
        request_date='2026-11-10', items=[Item('합성 품목', '12', '박스', '규격', '비고')], **values))


def test_standalone_page_and_frame_do_not_need_ocr_window(qapp, tmp_path):
    store = ShippingStore(tmp_path / 'synthetic.db')
    saved = record(store)
    window = ShippingModuleWindow(store, settings_path=tmp_path / 'settings.ini')
    try:
        assert not isinstance(window.page, QMainWindow)
        window.page.workspace.day.setDate(QDate(2026, 11, 10))
        assert [r['id'] for r in window.page.workspace.rows] == [saved.id]
        assert window.page.workspace.inquiry_navigation.parent() is not None
        window.show()
        qapp.processEvents()
        assert window.close()
        # A page borrows the shared repository; closing it cannot close other modules' data.
        assert store.get(saved.id).customer == '합성 거래처'
    finally:
        window.deleteLater()
        store.close()


def test_checklist_and_edit_survive_page_recreation_without_business_data(qapp, tmp_path):
    path = tmp_path / 'synthetic.db'
    store = ShippingStore(path)
    saved = record(store)
    page = ShippingPage(store, settings_path=tmp_path / 'settings.ini')
    try:
        page.workspace.day.setDate(QDate(2026, 11, 10))
        page.workspace.on_task_change(saved.id, saved.tasks[0].id, 'done')
        changed = store.get(saved.id)
        assert changed.tasks[0].completed_at and changed.tasks[0].state == 'done'
        changed.memo = '직접 수정'
        changed.items[0].note = '보존 비고'
        changed = store.save(changed)
        before = asdict(changed)
    finally:
        page.deleteLater()
        store.close()
    reopened = ShippingStore(path)
    again = ShippingPage(reopened, settings_path=tmp_path / 'settings.ini')
    try:
        assert asdict(reopened.get(saved.id)) == before
    finally:
        again.deleteLater()
        reopened.close()


def test_navigation_and_clipboard_are_explicit_ports(qapp, tmp_path):
    store = ShippingStore(tmp_path / 'synthetic.db')
    saved = record(store)
    events = []
    page = ShippingPage(store, settings_path=tmp_path / 'settings.ini',
                        ports=ShippingPorts(reveal=lambda: events.append('reveal')))
    try:
        page.workspace.show_inquiry('all')
        assert events == ['reveal'] and page.workspace.mode == 'search'
        page.show_page(0)
        assert page.workspace.mode == 'day' and events == ['reveal', 'reveal']
        copied = []
        page.copy_status.connect(copied.append)
        page.copy_text('원문 그대로 1O')
        assert page.copy_pending_generation is None
        assert copied and copied[-1].startswith('✓ 복사했습니다')
        assert qapp.clipboard().text() == '원문 그대로 1O'
        data = qapp.clipboard().mimeData()
        assert bytes(data.data('application/x-qt-windows-mime;value="CanUploadToCloudClipboard"')) == b'\x00'*4
        assert store.get(saved.id).version == saved.version
    finally:
        qapp.clipboard().clear()
        page.deleteLater()
        store.close()


def test_delegated_clipboard_pending_state_keeps_jl_receipt_alive(qapp,tmp_path):
    from PySide6.QtCore import QObject,Signal
    from jl_ui import CopyReceipt
    class ClipboardOwner(QObject):
        copy_status=Signal(str)
        copy_generation=0
        copy_pending_generation=None
        def copy_text(self,text):
            self.copy_generation+=1;self.copy_pending_generation=self.copy_generation
    owner=ClipboardOwner();store=ShippingStore(tmp_path/'synthetic.db')
    page=ShippingPage(store,settings_path=tmp_path/'settings.ini',ports=ShippingPorts(clipboard=owner))
    results=[];body='합성 제이엘 요청문'
    try:
        receipt=CopyReceipt(page,body,results.append,page);receipt.start()
        assert page.copy_pending_generation==owner.copy_generation
        receipt.timer.timeout.emit()
        assert results==[]
        qapp.clipboard().setText(body);owner.copy_pending_generation=None
        owner.copy_status.emit('✓ 복사했습니다')
        assert results==[True] and page.copy_pending_generation is None
        page.copy_text('다음 합성 복사');page.prepare_native_copy()
        assert owner.copy_pending_generation is None and page.copy_generation==owner.copy_generation
        assert not store.list()
    finally:
        qapp.clipboard().clear();page.deleteLater();store.close();owner.deleteLater()


def test_open_editor_state_blocks_page_leave(qapp, tmp_path):
    store = ShippingStore(tmp_path / 'synthetic.db')
    page = ShippingPage(store, settings_path=tmp_path / 'settings.ini')
    editor = QDialog(page)
    try:
        assert page.may_leave()
        page.workspace.editor = editor
        assert not page.may_leave()
        page.workspace.editor = None
        assert page.may_leave()
    finally:
        editor.deleteLater()
        page.deleteLater()
        store.close()


def test_recognized_packet_registers_without_loading_ocr_window(qapp, tmp_path, monkeypatch):
    from PIL import Image
    from io import BytesIO
    from uuid import uuid4
    import hashlib
    from core import Word
    from request_document import PageEvidence, SourceEvidence, RequestPacket
    import request_review
    data = BytesIO()
    Image.new('RGB', (1600, 1200), 'white').save(data, format='PNG')
    data = data.getvalue()
    words = []
    for line, text in enumerate(('출고요청', '거래처: 합성 상사', '요청일: 2026-11-10',
                                  '하차일: 2026-11-11', '품목: 합성품목 수량: 12 단위: 박스')):
        x = 20
        for order, token in enumerate(text.split()):
            width = len(token)*12
            words.append(Word(token, ((x, 20+line*40), (x+width, 20+line*40),
                (x+width, 45+line*40), (x, 45+line*40)), line, order, .97))
            x += width+12
    evidence = PageEvidence(0, 1600, 1200, 0, data, tuple(words), tuple(words))
    source = SourceEvidence(uuid4().hex, 'synthetic.png', 'image/png', data,
                            hashlib.sha256(data).hexdigest(), (evidence,))
    packet = RequestPacket((source,), {'engine': 'synthetic test', 'offline': True,
                                       'year_reference_date': '2026-11-10'})
    class Recognition(QDialog):
        def __init__(self, inputs, parent):
            super().__init__(parent)
            self.packet, self.message = packet, ''
        def exec(self):
            return QDialog.DialogCode.Accepted
    monkeypatch.setattr(request_review, 'RecognitionDialog', Recognition)
    store = ShippingStore(tmp_path / 'synthetic.db')
    page = ShippingPage(store, settings_path=tmp_path / 'settings.ini')
    page.choose_companies = lambda records: tuple('jiwoo' for _ in records)
    def fail_review(dialog):
        raise AssertionError('Automatic registration unexpectedly fell back to manual review')
    page.run_request_review = fail_review
    try:
        page.import_requests(())
        rows = store.list()
        assert len(rows) == 1
        saved = store.get(rows[0]['id'])
        assert saved.customer == '합성 상사' and saved.unloading_date == '2026-11-11'
        assert saved.items[0].name == '합성품목' and saved.items[0].quantity == '12'
        assert store.request_evidence(saved.id)['packet'] == packet
        assert store.pending_intake_count() == 1
        assert page.workspace.selected_id == saved.id
    finally:
        page.deleteLater()
        store.close()
