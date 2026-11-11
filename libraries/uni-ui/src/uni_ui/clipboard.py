"""Owned, memory-only clipboard payloads with the existing Windows opt-outs."""
from PySide6.QtCore import QMimeData
from PySide6.QtGui import QImage


def protected_mime():
    data=QMimeData()
    for name in ['CanUploadToCloudClipboard','CanIncludeInClipboardHistory']:
        data.setData(f'application/x-qt-windows-mime;value="{name}"',b'\x00\x00\x00\x00')
    data.setData('application/x-qt-windows-mime;value="ExcludeClipboardContentFromMonitorProcessing"',b'\x01')
    return data


def capture_qimage(image):
    rgb=image.convert('RGB')
    result=QImage(rgb.tobytes(),rgb.width,rgb.height,rgb.width*3,QImage.Format.Format_RGB888).copy()
    if result.isNull():raise MemoryError('Cannot prepare capture clipboard pixels')
    result.setDevicePixelRatio(1)
    return result

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication


class TextClipboardMixin:
    """Existing bounded writer; the consuming controller supplies state and UI feedback."""
    def prepare_native_copy(self):
        # A newer input-field Copy supersedes pending OCR/capture writes, even if native copy succeeds.
        self.copy_generation+=1
        self.copy_pending_generation=None

    def copy_text(self, text):
        if not text:
            return
        self.copy_generation += 1
        self.copy_pending_generation=self.copy_generation
        self._write_clipboard(text, self.copy_generation, 0)

    def _write_clipboard(self, text, generation, attempt):
        if generation != self.copy_generation or self.closing:
            if getattr(self,'copy_pending_generation',None)==generation:self.copy_pending_generation=None
            return
        retry=False
        try:
            clipboard = QApplication.clipboard()
            data = protected_mime()
            data.setText(text)
            clipboard.setMimeData(data)
            if clipboard.text() == text:
                self.copy_pending_generation=None
                self.status.setText(f'✓ 복사했습니다 ({len(text)}자)')
                self.copy_status.emit(self.status.text())
            elif attempt < 3:
                # Native Windows calls can outlast a consumer's wall-clock timeout.
                # Keep ownership until this existing bounded retry sequence finishes.
                self.status.setText('클립보드에 복사하고 있습니다…')
                QTimer.singleShot(40, lambda: self._write_clipboard(text, generation, attempt + 1))
                retry=True
                return
            else:
                self.copy_pending_generation=None
                self.status.setText('클립보드 복사에 실패했습니다. 다시 시도해 주세요.')
                self.copy_status.emit(self.status.text())
            self.toast_timer.start(2500)
        finally:
            if not retry and getattr(self,'copy_pending_generation',None)==generation:
                self.copy_pending_generation=None
