import time
import pytest
from PIL import Image
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
from app import MainWindow
from clipboard_output import capture_qimage
from clipboard_image import image_from_clipboard
from capture_verification import fixture_image
from session_state import FileViewState
from test_app import qapp, pump, samples
from test_clipboard_image import close
from test_session_state import loaded


def settle(qapp,seconds=.22):
    end=time.monotonic()+seconds
    while time.monotonic()<end:qapp.processEvents();time.sleep(.01)


def assert_protected(mime):
    for name in ['CanUploadToCloudClipboard','CanIncludeInClipboardHistory']:
        assert bytes(mime.data(f'application/x-qt-windows-mime;value="{name}"'))==b'\0\0\0\0'
    assert bytes(mime.data('application/x-qt-windows-mime;value="ExcludeClipboardContentFromMonitorProcessing"'))==b'\x01'
    assert not mime.hasHtml() and not mime.hasUrls()


def test_successful_capture_copies_owned_native_pixels_and_keeps_ocr_paste_and_text_copy(qapp,monkeypatch):
    window=MainWindow();window.show()
    image=fixture_image((901,401));pixels=image.tobytes()
    try:
        def no_save(*args,**kwargs):raise AssertionError('capture attempted image serialization')
        monkeypatch.setattr(Image.Image,'save',no_save)
        window.capture_window_state=window.windowState()
        window.capture_completed(image,'')
        pump(qapp,lambda:not window.busy)
        copied=image_from_clipboard(qapp.clipboard())
        assert copied.size==(901,401) and copied.tobytes()==pixels
        assert window.worker.source_image.tobytes()==pixels
        assert '캡처 이미지 복사 완료' in window.status.text()
        assert_protected(qapp.clipboard().mimeData())
        image.putpixel((0,0),(1,2,3))
        assert image_from_clipboard(qapp.clipboard()).tobytes()==pixels
        engine=window.worker.ocr
        window.paste_image();pump(qapp,lambda:not window.busy)
        assert window.path=='클립보드 이미지 (메모리)' and window.worker.ocr is engine
        assert window.worker.source_image.tobytes()==pixels and qapp.clipboard().mimeData().hasImage()
        hello=next(i for i,w in enumerate(window.view.words) if w.text=='Hello')
        point=window.view.mapFromScene(window.view.polygons[hello].boundingRect().center())
        QTest.mouseDClick(window.view.viewport(),Qt.MouseButton.LeftButton,pos=point)
        pump(qapp,lambda:qapp.clipboard().text()=='Hello')
        assert not qapp.clipboard().mimeData().hasImage()
        assert_protected(qapp.clipboard().mimeData())
        window.view.select([i for i,w in enumerate(window.view.words) if w.text in ['Hello','world']])
        QTest.keyClick(window.view,Qt.Key.Key_C,Qt.KeyboardModifier.ControlModifier)
        pump(qapp,lambda:qapp.clipboard().text()=='Hello world')
        assert not window.capture_copy_suffix()
    finally:close(window,qapp);qapp.clipboard().clear()


@pytest.mark.parametrize('size',[(1,1),(101,37),(720,220)])
def test_odd_size_rgb_capture_owns_pixels_without_dpi_scaling(qapp,size):
    image=Image.new('RGB',size,(7,55,149));image.putpixel((size[0]-1,size[1]-1),(225,11,13))
    value=capture_qimage(image)
    image.putpixel((size[0]-1,size[1]-1),(0,0,0))
    assert (value.width(),value.height())==size and value.devicePixelRatio()==1
    assert value.pixelColor(size[0]-1,size[1]-1).getRgb()[:3]==(225,11,13)


def test_cancelled_capture_preserves_clipboard_image_and_document(qapp,samples):
    window=MainWindow();window.show()
    try:
        loaded(window,qapp,samples/'sample.png');settle(qapp,.04)
        before=FileViewState.capture(window)
        image=QImage(17,9,QImage.Format.Format_RGB888);image.fill(Qt.GlobalColor.red)
        qapp.clipboard().setImage(image);settle(qapp,.02)
        generation=window.copy_generation
        window.capture_window_state=window.windowState()
        window.capture_completed(None,'캡처 취소')
        assert FileViewState.capture(window)==before and window.copy_generation==generation
        assert qapp.clipboard().image().convertToFormat(QImage.Format.Format_RGB888)==image
    finally:close(window,qapp);qapp.clipboard().clear()


class BusyClipboard:
    def __init__(self,failures=0,raises=False):
        self.failures=failures;self.raises=raises;self.calls=0;self.data=None
    def setMimeData(self,data):
        self.calls+=1
        if data.hasImage() and self.calls<=self.failures:
            if self.raises:raise RuntimeError('controlled busy clipboard')
            return
        self.data=data
    def image(self):return QImage(self.data.imageData()) if self.data is not None and self.data.hasImage() else QImage()
    def text(self):return self.data.text() if self.data is not None else ''
    def clear(self):self.data=None


def test_transient_image_clipboard_failure_retries_without_rerecognizing(qapp,monkeypatch):
    clipboard=BusyClipboard(2)
    monkeypatch.setattr(QApplication,'clipboard',staticmethod(lambda:clipboard))
    window=MainWindow()
    try:
        window.copy_capture_image(Image.new('RGB',(101,37),'blue'))
        pump(qapp,lambda:clipboard.data is not None)
        assert clipboard.calls==3 and clipboard.data.hasImage()
        assert '복사 완료' in window.capture_clipboard_note and window.worker.ocr is None
        assert_protected(clipboard.data)
    finally:close(window,qapp)


@pytest.mark.parametrize('newer',['text','clear','close'])
def test_old_image_retry_never_overwrites_new_text_clear_or_exit(qapp,monkeypatch,newer):
    clipboard=BusyClipboard(10)
    monkeypatch.setattr(QApplication,'clipboard',staticmethod(lambda:clipboard))
    window=MainWindow()
    try:
        window.copy_capture_image(Image.new('RGB',(51,19),'blue'))
        assert clipboard.calls==1
        if newer=='text':window.copy_text('new OCR original')
        elif newer=='clear':window.clear_clipboard()
        else:close(window,qapp)
        settle(qapp)
        assert clipboard.calls==(2 if newer=='text' else 1)
        assert clipboard.text()==('new OCR original' if newer=='text' else '')
        if newer!='close':assert not window.capture_copy_suffix()
    finally:
        if window.thread.isRunning():close(window,qapp)


@pytest.mark.parametrize('raises',[False,True])
def test_image_copy_failure_does_not_abort_capture_ocr_and_notice_survives_loaded(qapp,monkeypatch,raises):
    clipboard=BusyClipboard(10,raises)
    monkeypatch.setattr(QApplication,'clipboard',staticmethod(lambda:clipboard))
    window=MainWindow();window.show()
    try:
        window.capture_window_state=window.windowState()
        window.capture_completed(fixture_image((900,400)),'')
        pump(qapp,lambda:not window.busy and clipboard.calls==4)
        assert 'Hello' in [w.text for w in window.view.words]
        assert '캡처 이미지 복사에 실패' in window.status.text() and '복사 완료' not in window.status.text()
        assert clipboard.data is None
    finally:close(window,qapp)


def test_ocr_failure_keeps_previous_document_but_capture_image_still_copies(qapp,samples):
    window=MainWindow();window.show()
    try:
        loaded(window,qapp,samples/'sample.png');previous=FileViewState.capture(window)
        class FailingOCR:
            def recognize(self,*args,**kwargs):raise RuntimeError('controlled OCR failure')
        window.worker.ocr=FailingOCR()
        image=fixture_image((501,251))
        window.capture_window_state=window.windowState();window.capture_completed(image,'')
        pump(qapp,lambda:not window.busy)
        assert FileViewState.capture(window)==previous
        assert image_from_clipboard(qapp.clipboard()).tobytes()==image.tobytes()
        assert '처리하지 못했습니다' in window.status.text() and '캡처 이미지 복사 완료' in window.status.text()
    finally:close(window,qapp);qapp.clipboard().clear()


def test_capture_copy_conversion_failure_preserves_old_clipboard_and_ocr(qapp,monkeypatch):
    import app
    window=MainWindow();window.show()
    try:
        def fail(*args):raise MemoryError('controlled conversion failure')
        monkeypatch.setattr(app,'capture_qimage',fail)
        qapp.clipboard().setText('existing synthetic text')
        window.capture_window_state=window.windowState();window.capture_completed(fixture_image((900,400)),'')
        pump(qapp,lambda:not window.busy)
        assert qapp.clipboard().text()=='existing synthetic text'
        assert 'Hello' in [w.text for w in window.view.words] and '캡처 이미지 복사에 실패' in window.status.text()
    finally:close(window,qapp);qapp.clipboard().clear()


def test_capture_image_exposes_standard_windows_bitmap_format(qapp):
    import ctypes
    import struct
    user=ctypes.WinDLL('user32',use_last_error=True)
    kernel=ctypes.WinDLL('kernel32',use_last_error=True)
    user.IsClipboardFormatAvailable.argtypes=[ctypes.c_uint]
    user.IsClipboardFormatAvailable.restype=ctypes.c_int
    window=MainWindow()
    try:
        window.copy_capture_image(Image.new('RGB',(101,37),(17,89,163)))
        pump(qapp,lambda:qapp.clipboard().mimeData().hasImage())
        # CF_BITMAP / CF_DIB / CF_DIBV5 are native formats consumed by other
        # Windows applications; checking Qt's own MIME alone is insufficient.
        assert any(user.IsClipboardFormatAvailable(value) for value in (2,8,17))
        user.OpenClipboard.argtypes=[ctypes.c_void_p];user.OpenClipboard.restype=ctypes.c_int
        user.GetClipboardData.argtypes=[ctypes.c_uint];user.GetClipboardData.restype=ctypes.c_void_p
        user.CloseClipboard.restype=ctypes.c_int
        kernel.GlobalLock.argtypes=[ctypes.c_void_p];kernel.GlobalLock.restype=ctypes.c_void_p
        kernel.GlobalUnlock.argtypes=[ctypes.c_void_p]
        # Native formats may already be published while the Windows clipboard
        # is temporarily unavailable to a second reader. Keep the payload
        # assertions below, but acquire the shared resource with a bounded wait.
        pump(qapp,lambda:bool(user.OpenClipboard(None)))
        try:
            native=next(fmt for fmt in (8,17) if user.IsClipboardFormatAvailable(fmt))
            handle=user.GetClipboardData(native)
            assert handle
            pointer=kernel.GlobalLock(handle)
            assert pointer
            try:
                header,width,height=struct.unpack('<Iii',ctypes.string_at(pointer,12))
                assert header in (40,108,124) and width==101 and abs(height)==37
            finally:kernel.GlobalUnlock(handle)
        finally:user.CloseClipboard()
    finally:close(window,qapp);qapp.clipboard().clear()
