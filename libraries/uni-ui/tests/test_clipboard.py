from PySide6.QtCore import QTimer, Signal
from PySide6.QtWidgets import QWidget, QLabel
from uni_ui.clipboard import TextClipboardMixin, protected_mime


class Writer(TextClipboardMixin, QWidget):
    copy_status = Signal(str)

    def __init__(self):
        super().__init__()
        self.copy_generation = 0
        self.closing = False
        self.status = QLabel(self)
        self.toast_timer = QTimer(self)
        self.toast_timer.setSingleShot(True)


def test_shared_writer_preserves_history_cloud_opt_outs_and_copy_receipt(qapp):
    writer = Writer()
    try:
        receipts = []
        writer.copy_status.connect(receipts.append)
        writer.copy_text('원문 1O')
        assert qapp.clipboard().text() == '원문 1O' and writer.copy_generation == 1
        assert receipts[-1].startswith('✓ 복사했습니다')
        data = qapp.clipboard().mimeData()
        for name in ('CanUploadToCloudClipboard', 'CanIncludeInClipboardHistory'):
            assert bytes(data.data('application/x-qt-windows-mime;value="'+name+'"')) == b'\x00'*4
    finally:
        qapp.clipboard().clear()
        writer.deleteLater()


def test_superseded_or_closing_write_does_not_overwrite_clipboard(qapp):
    writer = Writer()
    try:
        writer.copy_text('첫 복사')
        generation = writer.copy_generation
        writer.prepare_native_copy()
        qapp.clipboard().setText('새로운 직접 복사')
        writer._write_clipboard('지연된 이전 복사', generation, 1)
        assert qapp.clipboard().text() == '새로운 직접 복사'
        writer.closing = True
        writer.copy_text('종료 중 복사')
        assert qapp.clipboard().text() == '새로운 직접 복사'
    finally:
        qapp.clipboard().clear()
        writer.deleteLater()
