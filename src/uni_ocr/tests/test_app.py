import hashlib
from pathlib import Path
import socket
import subprocess
import sys
import time

import pytest
from PIL import Image, ImageDraw, ImageFont, ImageFilter
from PySide6.QtCore import Qt, QPoint
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

sys.path.insert(0, str(Path(__file__).parents[1]))
from core import Document, DocumentError, LocalOCR, Word, selection_text
from app import MainWindow, PageView
from smoke import create_fixtures


@pytest.fixture(scope='session')
def samples(tmp_path_factory):
    path = tmp_path_factory.mktemp('generated-documents')
    create_fixtures(path)
    return path


@pytest.fixture(scope='session')
def qapp():
    return QApplication.instance() or QApplication([])


@pytest.fixture(scope='session')
def ocr():
    return LocalOCR()


def pump(qapp, predicate, timeout=15):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        qapp.processEvents()
        if predicate():
            return
        time.sleep(0.02)
    raise AssertionError('Timed out waiting for UI operation')


@pytest.mark.parametrize('name,count', [('sample.png',1), ('sample.jpg',1), ('scanned.pdf',2)])
def test_read_only_documents(samples, name, count):
    source = samples / name
    before = hashlib.sha256(source.read_bytes()).digest()
    document = Document(source)
    try:
        assert document.count == count
        for index in range(count):
            image = document.render(index)
            assert image.mode == 'RGB'
            assert max(image.size) <= 4000
        with pytest.raises(DocumentError):
            document.render(count)
    finally:
        document.close()
    assert before == hashlib.sha256(source.read_bytes()).digest()


@pytest.mark.parametrize('name', ['broken.png', 'broken.pdf', 'missing.png', 'unsupported.txt'])
def test_bad_documents(samples, name):
    with pytest.raises(DocumentError):
        Document(samples / name)


@pytest.mark.parametrize('name', ['sample.png', 'sample.jpg', 'scanned.pdf'])
def test_actual_korean_english_ocr(samples, ocr, name):
    document = Document(samples / name)
    try:
        words = ocr.recognize(document.render(0))
        texts = [w.text for w in words]
        assert all(token in texts for token in ['한국어', '영어', '문서', '복사', 'Hello', 'world', '123'])
        assert all(len(w.polygon) == 4 for w in words)
    finally:
        document.close()


def test_pdf_second_page_and_blank(samples, ocr):
    document = Document(samples / 'scanned.pdf')
    try:
        texts = [w.text for w in ocr.recognize(document.render(1))]
        assert all(token in texts for token in ['두', '번째', '페이지', 'Second', 'page', 'offline'])
    finally:
        document.close()
    blank = Document(samples / 'blank.png')
    try:
        assert ocr.recognize(blank.render(0)) == []
    finally:
        blank.close()


def test_missing_model_fails_closed(tmp_path):
    with pytest.raises(DocumentError, match='자동 다운로드'):
        LocalOCR(tmp_path)


def test_network_denied_in_subprocess():
    code = "from core import install_offline_guard;import socket;install_offline_guard();socket.create_connection(('example.com',443))"
    result = subprocess.run([sys.executable, '-c', code], cwd=Path(__file__).parents[1], capture_output=True)
    assert result.returncode != 0
    assert b'PermissionError' in result.stderr


def test_selection_reading_order():
    poly = ((0,0),(10,0),(10,10),(0,10))
    assert selection_text([Word('둘째',poly,1,0), Word('world',poly,0,1), Word('Hello',poly,0,0)]) == 'Hello world\n둘째'
    assert selection_text([]) == ''


def test_real_window_flow(qapp, samples, tmp_path):
    window = MainWindow()
    window.show()
    try:
        window.start(str(samples / 'scanned.pdf'), 0)
        assert not window.open_button.isEnabled()
        pump(qapp, lambda: not window.busy)
        assert window.page_count == 2
        assert window.next.isEnabled()
        view = window.view
        hello = next(i for i,w in enumerate(view.words) if w.text == 'Hello')
        pos = view.mapFromScene(view.polygons[hello].boundingRect().center())
        QTest.mouseDClick(view.viewport(), Qt.MouseButton.LeftButton, pos=pos)
        qapp.processEvents()
        pump(qapp, lambda: qapp.clipboard().text() == 'Hello')
        assert qapp.clipboard().text() == 'Hello'
        import ctypes
        for name in ['CanUploadToCloudClipboard', 'CanIncludeInClipboardHistory', 'ExcludeClipboardContentFromMonitorProcessing']:
            format_id = ctypes.windll.user32.RegisterClipboardFormatW(name)
            assert ctypes.windll.user32.IsClipboardFormatAvailable(format_id)
        assert '복사했습니다' in window.status.text()
        indices = [i for i,w in enumerate(view.words) if w.text in {'Hello','world','123'}]
        bounds = view.polygons[indices[0]].boundingRect().united(view.polygons[indices[-1]].boundingRect()).adjusted(-4,-4,4,4)
        start, end = view.mapFromScene(bounds.topLeft()), view.mapFromScene(bounds.bottomRight())
        QTest.mousePress(view.viewport(), Qt.MouseButton.LeftButton, pos=start)
        QTest.mouseMove(view.viewport(), end, delay=30)
        QTest.mouseRelease(view.viewport(), Qt.MouseButton.LeftButton, pos=end)
        assert view.selected_text() == 'Hello world 123'
        previous_copy=window.copy_generation
        copy_context=(window.isActiveWindow(),view.hasFocus(),type(qapp.focusWidget()).__name__)
        QTest.keyClick(view, Qt.Key.Key_C, Qt.KeyboardModifier.ControlModifier)
        qapp.processEvents()
        # The existing Windows writer can retry asynchronously. Observe its terminal result,
        # as the double-click check above already does, without relaxing the payload assertion.
        try:
            pump(qapp, lambda: window.copy_generation>previous_copy and
                 ('복사했습니다' in window.status.text() or '복사에 실패' in window.status.text()))
        except AssertionError as exc:
            raise AssertionError(f'Copy context={copy_context}, generation={previous_copy}->{window.copy_generation}, status={window.status.text()}') from exc
        assert qapp.clipboard().text() == 'Hello world 123'
        assert '복사했습니다' in window.status.text()
        before = view.transform().m11()
        view.zoom(1.2)
        assert view.transform().m11() > before
        pos = view.mapFromScene(view.polygons[hello].boundingRect().center())
        QTest.mouseDClick(view.viewport(), Qt.MouseButton.LeftButton, pos=pos)
        pump(qapp, lambda: qapp.clipboard().text() == 'Hello')
        assert qapp.clipboard().text() == 'Hello'
        window.grab().save(str(tmp_path / 'window.png'))
        QTest.mouseClick(window.next, Qt.MouseButton.LeftButton)
        pump(qapp, lambda: not window.busy)
        assert window.current_page == 1
        assert not view.selected
        assert 'Second' in [w.text for w in view.words]
        QTest.mouseClick(window.previous, Qt.MouseButton.LeftButton)
        pump(qapp, lambda: not window.busy)
        assert window.current_page == 0
        old_words = view.words
        window.start(str(samples / 'broken.pdf'), 0)
        pump(qapp, lambda: not window.busy)
        assert view.words is old_words
        assert window.page_count == 2
        assert '열지 못했습니다' in window.status.text()
        window.start(str(samples / 'sample.png'), 0)
        window.cancel_job()
        pump(qapp, lambda: not window.busy)
        assert window.page_count == 2
        assert '취소' in window.status.text()
        window.clear_clipboard()
        assert qapp.clipboard().text() == ''
    finally:
        window.close()
        pump(qapp, lambda: not window.thread.isRunning())


def test_transparency(samples, tmp_path):
    path = tmp_path / 'transparent.png'
    Image.new('RGBA', (20,20),(0,0,0,0)).save(path)
    document = Document(path)
    try:
        assert document.render(0).getpixel((0,0)) == (255,255,255)
    finally:
        document.close()


def test_close_during_recognition(qapp, samples):
    window = MainWindow()
    window.start(str(samples / 'sample.png'), 0)
    window.close()
    pump(qapp, lambda: not window.thread.isRunning())


def test_clipboard_retry_and_new_copy_wins(qapp, monkeypatch):
    class TemporarilyBusyClipboard:
        def __init__(self):
            self.value = ''
            self.calls = 0
        def setMimeData(self, data):
            self.calls += 1
            if self.calls > 1:
                self.value = data.text()
        def text(self):
            return self.value
        def clear(self):
            self.value = ''
    clipboard = TemporarilyBusyClipboard()
    monkeypatch.setattr(QApplication, 'clipboard', staticmethod(lambda: clipboard))
    window = MainWindow()
    try:
        window.copy_text('retry')
        pump(qapp, lambda: clipboard.text() == 'retry')
        assert clipboard.calls == 2
        clipboard.calls = 0
        clipboard.value = ''
        window.copy_text('old')
        window.copy_text('new')
        time.sleep(0.08)
        qapp.processEvents()
        assert clipboard.text() == 'new'
        assert clipboard.calls == 2
    finally:
        window.close()
        pump(qapp, lambda: not window.thread.isRunning())


def test_clear_clipboard_cancels_pending_retry(qapp, monkeypatch):
    class BusyClipboard:
        calls = 0
        def setMimeData(self, data):
            self.calls += 1
        def text(self):
            return ''
        def clear(self):
            pass
    clipboard = BusyClipboard()
    monkeypatch.setattr(QApplication, 'clipboard', staticmethod(lambda: clipboard))
    window = MainWindow()
    try:
        window.copy_text('pending')
        window.clear_clipboard()
        time.sleep(0.08)
        qapp.processEvents()
        assert clipboard.calls == 1
        assert '비웠습니다' in window.status.text()
    finally:
        window.close()
        pump(qapp, lambda: not window.thread.isRunning())


def faint_image():
    image = Image.new('RGB', (900,220), 'white')
    draw = ImageDraw.Draw(image)
    font = ImageFont.truetype('C:/Windows/Fonts/malgun.ttf',14)
    for index,text in enumerate(['한국어 영어 문서 복사','오늘 회의는 오후 세 시입니다','Hello world invoice 12345']):
        draw.text((30,20+index*60),text,font=font,fill=(200,200,200))
    return image.filter(ImageFilter.GaussianBlur(1.0))


def test_faint_text_improves_without_changing_image(ocr):
    image = faint_image()
    original = image.tobytes()
    baseline = ocr.recognize(image)
    enhanced = ocr.recognize(image,enhance=True)
    assert 'Hello' not in [w.text for w in baseline]
    hello = next(w for w in enhanced if w.text=='Hello')
    assert all(20 < x < 90 and 130 < y < 170 for x,y in hello.polygon)
    assert image.tobytes() == original


def test_enhancement_keeps_clean_and_blank_text(samples,ocr):
    for name in ['sample.png','blank.png']:
        document = Document(samples/name)
        try:
            image = document.render(0)
            words = ocr.recognize(image,enhance=True)
            if name=='blank.png':
                assert words == []
            else:
                assert all(token in [w.text for w in words] for token in ['Hello','world','한국어','영어','문서','복사'])
        finally:
            document.close()


def test_enhance_button_copy_and_return_to_default(qapp,tmp_path):
    path = tmp_path/'faint.png'
    faint_image().save(path)
    original_hash = hashlib.sha256(path.read_bytes()).hexdigest()
    window = MainWindow()
    window.show()
    try:
        assert not window.enhance_button.isEnabled()
        window.start(str(path),0)
        pump(qapp,lambda:not window.busy)
        initial_words=window.view.words
        original_preview=window.view.scene().items()[-1].pixmap().toImage()
        QTest.mouseClick(window.enhance_button,Qt.MouseButton.LeftButton)
        assert not window.enhance_button.isEnabled()
        pump(qapp,lambda:not window.busy)
        assert '흐린 글자 보정' in window.status.text()
        assert original_preview == window.view.scene().items()[-1].pixmap().toImage()
        index=next(i for i,w in enumerate(window.view.words) if w.text=='Hello')
        point=window.view.mapFromScene(window.view.polygons[index].boundingRect().center())
        QTest.mouseDClick(window.view.viewport(),Qt.MouseButton.LeftButton,pos=point)
        pump(qapp,lambda:qapp.clipboard().text()=='Hello')
        QTest.mouseClick(window.retry,Qt.MouseButton.LeftButton)
        pump(qapp,lambda:not window.busy)
        assert window.view.words == initial_words
        assert '흐린 글자 보정' not in window.status.text()
        assert hashlib.sha256(path.read_bytes()).hexdigest()==original_hash
    finally:
        window.clear_clipboard()
        window.close()
        pump(qapp,lambda:not window.thread.isRunning())
