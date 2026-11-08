import sys
from pathlib import Path
import threading
import pytest
from PIL import Image
from PySide6.QtCore import Qt,QMimeData,QUrl
from PySide6.QtGui import QImage,QColor,QPixmap,QKeySequence
from PySide6.QtTest import QTest
sys.path.insert(0,str(Path(__file__).parents[1]))
from clipboard_image import image_from_clipboard,ClipboardImageError
from app import MainWindow
from core import Word
from test_app import qapp,pump,samples


class Clipboard:
    def __init__(self,image=None,mime=None):
        self.value=image
        self.mime=mime if mime is not None else QMimeData()
        if image is not None:
            self.mime.setImageData(image)
    def mimeData(self):
        return self.mime
    def image(self):
        return self.value


@pytest.mark.parametrize('format',[
    QImage.Format.Format_RGB888,QImage.Format.Format_ARGB32,
    QImage.Format.Format_ARGB32_Premultiplied,QImage.Format.Format_RGBA8888,
    QImage.Format.Format_RGB32,QImage.Format.Format_Grayscale8])
def test_formats_pixels_stride_dpi_and_snapshot_ownership(format):
    image=QImage(3,2,format)
    image.fill(QColor('white'))
    image.setPixelColor(2,1,QColor('black'))
    image.setDevicePixelRatio(2)
    result=image_from_clipboard(Clipboard(image))
    assert result.mode=='RGB' and result.size==(3,2)
    assert result.getpixel((0,0))==(255,255,255) and result.getpixel((2,1))==(0,0,0)
    image.fill(QColor('red'))
    assert result.getpixel((2,1))==(0,0,0)


@pytest.mark.parametrize('alpha,expected',[(0,255),(128,127),(255,0)])
def test_transparency_white_composition_without_changing_source(alpha,expected):
    image=QImage(2,1,QImage.Format.Format_RGBA8888)
    image.fill(QColor(0,0,0,alpha))
    result=image_from_clipboard(Clipboard(image))
    assert result.getpixel((0,0))==(expected,expected,expected)
    assert image.pixelColor(0,0).alpha()==alpha


@pytest.mark.parametrize('kind',['empty','text','url','invalid-image'])
def test_non_image_and_null_data_are_rejected(kind):
    mime=QMimeData()
    if kind=='text':
        mime.setText('clipboard content must not be opened or logged')
    elif kind=='url':
        mime.setUrls([QUrl.fromLocalFile('C:/not-opened/private.png')])
    image=QImage() if kind=='invalid-image' else None
    with pytest.raises(ClipboardImageError):
        image_from_clipboard(Clipboard(image,mime))


def test_native_pixmap_clipboard_import(qapp):
    image=QImage(101,37,QImage.Format.Format_RGB888)
    image.fill(QColor('white'))
    image.setPixelColor(100,36,QColor('red'))
    qapp.clipboard().setPixmap(QPixmap.fromImage(image))
    qapp.processEvents()
    try:
        result=image_from_clipboard(qapp.clipboard())
        assert result.size==(101,37) and result.getpixel((100,36))==(255,0,0)
        assert qapp.clipboard().mimeData().hasImage()
    finally:
        qapp.clipboard().clear()


def close(window,qapp):
    window.request_exit()
    pump(qapp,lambda:not window.thread.isRunning())


def press_paste(window,qapp,image):
    qapp.clipboard().setImage(image)
    qapp.processEvents()
    window.view.setFocus()
    QTest.keyClick(window.view,Qt.Key.Key_V,Qt.KeyboardModifier.ControlModifier)
    qapp.processEvents()


def state(window):
    return (window.path,window.current_page,window.page_count,tuple(window.view.words),
            set(window.view.selected),window.view.transform(),window.rotation,
            dict(window.page_rotations),window.region_undo,window.worker.document,window.worker.source_image)


def test_real_paste_ocr_original_copy_numeric_compare_and_no_file_save(qapp,samples,tmp_path,monkeypatch):
    window=MainWindow()
    window.show()
    image=QImage(str(samples/'sample.png'))
    try:
        # Reject attempts to serialize an imported image; the workflow must use memory.
        def forbidden_save(*args,**kwargs):
            raise AssertionError('clipboard image attempted file serialization')
        monkeypatch.setattr(Image.Image,'save',forbidden_save)
        press_paste(window,qapp,image)
        pump(qapp,lambda:not window.busy and window.path=='클립보드 이미지 (메모리)')
        assert window.worker.source_image.size==(image.width(),image.height())
        assert window.file_label.text()=='클립보드 이미지 (메모리)' and window.page_count==1
        assert all(token in [w.text for w in window.view.words] for token in ['한국어','영어','Hello','world','123'])
        assert window.view.sceneRect().width()==image.width()
        assert qapp.clipboard().mimeData().hasImage()
        hello=next(i for i,w in enumerate(window.view.words) if w.text=='Hello')
        point=window.view.mapFromScene(window.view.polygons[hello].boundingRect().center())
        QTest.mouseDClick(window.view.viewport(),Qt.MouseButton.LeftButton,pos=point)
        pump(qapp,lambda:qapp.clipboard().text()=='Hello')
        window.copy_text('sentinel')
        pump(qapp,lambda:qapp.clipboard().text()=='sentinel')
        QTest.keyClick(window.view,Qt.Key.Key_C,Qt.KeyboardModifier.ControlModifier)
        pump(qapp,lambda:qapp.clipboard().text()=='Hello')
        window.view.replace_words([Word('12s4',((10,10),(100,10),(100,60),(10,60)),0,0,.95)])
        window.set_numeric_compare_mode(True)
        window.start_region((0,0,110,70))
        assert window.numeric_original.toPlainText()=='12s4' and window.numeric_corrected.toPlainText()=='1254'
        QTest.mouseClick(window.numeric_copy_corrected,Qt.MouseButton.LeftButton)
        pump(qapp,lambda:qapp.clipboard().text()=='1254')
        QTest.keyClick(window.numeric_dialog,Qt.Key.Key_C,Qt.KeyboardModifier.ControlModifier)
        pump(qapp,lambda:qapp.clipboard().text()=='12s4')
        assert window.view.words[0].text=='12s4'
    finally:
        close(window,qapp)
        qapp.clipboard().clear()


@pytest.mark.parametrize('kind',['empty','text','url','invalid-image'])
def test_native_no_image_preserves_document_selection_zoom(qapp,samples,kind):
    window=MainWindow()
    window.show()
    try:
        window.start(str(samples/'scanned.pdf'),1)
        pump(qapp,lambda:not window.busy)
        window.view.select([0])
        window.view.zoom(1.2)
        original=state(window)
        mime=QMimeData()
        if kind=='text':
            mime.setText('synthetic text only')
        elif kind=='url':
            mime.setUrls([QUrl.fromLocalFile(str(samples/'sample.png'))])
        elif kind=='invalid-image':
            mime.setImageData(QImage())
        qapp.clipboard().setMimeData(mime)
        qapp.processEvents()
        window.view.setFocus()
        QTest.keyClick(window.view,Qt.Key.Key_V,Qt.KeyboardModifier.ControlModifier)
        qapp.processEvents()
        assert state(window)==original and not window.busy
        assert '이미지' in window.status.text()
        if kind=='text':
            assert qapp.clipboard().text()=='synthetic text only'
    finally:
        close(window,qapp)
        qapp.clipboard().clear()


@pytest.mark.parametrize('fail',['read','ocr','cancel'])
def test_paste_failure_and_cancellation_keep_original_work(qapp,samples,monkeypatch,fail):
    window=MainWindow()
    window.show()
    released=threading.Event()
    started=threading.Event()
    try:
        window.start(str(samples/'scanned.pdf'),1)
        pump(qapp,lambda:not window.busy)
        window.view.select([0])
        window.view.zoom(1.2)
        original=state(window)
        if fail=='read':
            import app
            def failed_read(clipboard):
                raise MemoryError('controlled conversion failure')
            monkeypatch.setattr(app,'image_from_clipboard',failed_read)
        else:
            class Failed:
                def recognize(self,image,enhance=False):
                    if fail=='cancel':
                        started.set()
                        released.wait(10)
                        return []
                    raise RuntimeError('controlled OCR failure')
            window.worker.ocr=Failed()
        press_paste(window,qapp,QImage(str(samples/'sample.png')))
        if fail=='cancel':
            pump(qapp,started.is_set)
            window.cancel_job()
            released.set()
        pump(qapp,lambda:not window.busy)
        assert state(window)==original
    finally:
        released.set()
        close(window,qapp)
        qapp.clipboard().clear()


def test_snapshot_survives_clipboard_change_while_ocr_busy(qapp):
    window=MainWindow()
    window.show()
    released=threading.Event()
    started=threading.Event()
    observed=[]
    class Paused:
        def recognize(self,image,enhance=False):
            observed.append(image.copy())
            started.set()
            released.wait(10)
            return []
    window.worker.ocr=Paused()
    try:
        original=QImage(103,51,QImage.Format.Format_RGB888)
        original.fill(QColor('red'))
        press_paste(window,qapp,original)
        pump(qapp,started.is_set)
        qapp.clipboard().setText('clipboard changed after paste')
        window.paste_image()
        assert len(observed)==1 and window.busy
        released.set()
        pump(qapp,lambda:not window.busy)
        assert window.worker.source_image.size==(103,51)
        assert window.worker.source_image.getpixel((0,0))==(255,0,0)
        assert qapp.clipboard().text()=='clipboard changed after paste'
    finally:
        released.set()
        close(window,qapp)
        qapp.clipboard().clear()


def test_modal_paste_is_not_document_import_and_global_binding_is_reserved(qapp,samples):
    window=MainWindow()
    window.show()
    try:
        window.start(str(samples/'sample.png'),0)
        pump(qapp,lambda:not window.busy)
        original=state(window)
        qapp.clipboard().setImage(QImage(50,50,QImage.Format.Format_RGB888))
        window.open_settings()
        window.shortcut_editor.setFocus()
        QTest.keyClick(window.shortcut_editor,Qt.Key.Key_V,Qt.KeyboardModifier.ControlModifier)
        assert window.shortcut_editor.keySequence().toString(QKeySequence.SequenceFormat.PortableText)=='Ctrl+V'
        window.paste_image()
        assert state(window)==original
        QTest.mouseClick(window.shortcut_save_button,Qt.MouseButton.LeftButton)
        assert window.settings_dialog is not None and '기존 기능' in window.shortcut_notice.text()
    finally:
        close(window,qapp)
        qapp.clipboard().clear()


def test_repeated_paste_rotation_retry_and_file_return(qapp,samples):
    window=MainWindow()
    window.show()
    try:
        for color,size in [('white',(4201,80)),('black',(177,89))]:
            image=QImage(*size,QImage.Format.Format_RGB888)
            image.fill(QColor(color))
            press_paste(window,qapp,image)
            pump(qapp,lambda:not window.busy and window.path is not None)
            assert window.worker.source_image.size==size and window.rotation==0
        window.rotate_current()
        pump(qapp,lambda:not window.busy)
        assert window.worker.page_image.size==(89,177)
        window.start(None,0)
        pump(qapp,lambda:not window.busy)
        assert window.rotation==1
        window.start(str(samples/'scanned.pdf'),0)
        pump(qapp,lambda:not window.busy)
        assert window.page_count==2 and window.rotation==0
    finally:
        close(window,qapp)
        qapp.clipboard().clear()
