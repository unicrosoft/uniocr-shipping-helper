import hashlib
import threading
from pathlib import Path
import pytest
from PIL import Image
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from app import MainWindow, Worker, OCRJob
from core import Word, DocumentError
from document_list import path_key
from test_app import qapp, pump, samples
from test_clipboard_image import close, state
from test_document_list import choose


class FakeDocument:
    count = 2
    def __init__(self, path):
        self.path = path
        self.closed = 0
        self.renders = 0
    def render(self, index):
        self.renders += 1
        return Image.new('RGB', (80,60), 'white')
    def close(self):
        self.closed += 1


class CountingOCR:
    def __init__(self):
        self.calls = 0
    def recognize(self, image, enhance=False):
        self.calls += 1
        return [Word('12s4', ((5,5),(60,5),(60,30),(5,30)),0,0,.95)]


def test_worker_restores_resources_without_render_or_recognition_and_forgets_once(qapp, monkeypatch, tmp_path):
    import app
    monkeypatch.setattr(app, 'Document', FakeDocument)
    worker = Worker()
    worker.ocr = CountingOCR()
    a,b = str(tmp_path/'a.pdf'),str(tmp_path/'b.png')
    worker.process(OCRJob(a,1))
    original = worker.document
    worker.process(OCRJob(b,0,keep_current=True))
    other = worker.document
    assert original.closed == 0 and original.renders == 1
    results=[]
    worker.done.connect(results.append)
    words=(Word('원본', ((1,1),(40,1),(40,25),(1,25)),0,0,.9),)
    worker.process(OCRJob(a,1,cached_words=words,restore_file=True,keep_current=True))
    assert worker.document is original and worker.page_index == 1
    assert results[-1][1] == list(words) and worker.ocr.calls == 2 and original.renders == 1
    worker.forget_documents([b])
    worker.forget_documents([b])
    assert other.closed == 1 and original.closed == 0
    original.close()


@pytest.mark.parametrize('fail', ['cancel', 'missing-cache', 'conversion', 'null-image'])
def test_worker_restore_failure_keeps_current_and_cached_documents(qapp, monkeypatch, tmp_path, fail):
    import app
    monkeypatch.setattr(app, 'Document', FakeDocument)
    worker=Worker()
    worker.ocr=CountingOCR()
    a,b=str(tmp_path/'a.pdf'),str(tmp_path/'b.png')
    worker.process(OCRJob(a,1))
    original=worker.document
    worker.process(OCRJob(b,0,keep_current=True))
    current=worker.document
    if fail=='cancel':
        worker.cancelled.set()
    elif fail=='conversion':
        def failed(*args,**kwargs):
            raise MemoryError('controlled memory conversion failure')
        monkeypatch.setattr(Image.Image,'tobytes',failed)
    elif fail=='null-image':
        from PySide6.QtGui import QImage
        class NullImage:
            Format=QImage.Format
            def __init__(self,*args):
                pass
            def copy(self):
                return QImage()
        monkeypatch.setattr(app,'QImage',NullImage)
    errors=[]
    worker.failed.connect(errors.append)
    path=str(tmp_path/'missing.pdf') if fail=='missing-cache' else a
    worker.process(OCRJob(path,1,cached_words=(),restore_file=True,keep_current=True))
    assert errors and worker.document is current and current.closed==original.closed==0
    assert path_key(a) in worker.sessions
    worker.forget_documents([a])
    current.close()


def loaded(window, qapp, path, index=0):
    window.start(str(path),index)
    pump(qapp,lambda:not window.busy and window.path==str(path))


def open_cached(window,qapp,path):
    choose(window,path)
    pump(qapp,lambda:not window.busy and window.path==str(path))


@pytest.mark.parametrize('name,index,enhance', [('sample.png',0,False),('sample.jpg',0,False),('scanned.pdf',1,False),('sample.png',0,True)])
def test_file_round_trip_restores_ocr_page_zoom_scroll_selection_without_ocr(qapp,samples,name,index,enhance,monkeypatch):
    window=MainWindow()
    window.show()
    a,b=samples/name,samples/'blank.png'
    before={p:hashlib.sha256(p.read_bytes()).digest() for p in [a,b]}
    try:
        loaded(window,qapp,a,index)
        if enhance:
            window.start(None,index,enhance=True)
            pump(qapp,lambda:not window.busy)
        window.view.select([0,1])
        window.view.zoom(2.8)
        window.view.horizontalScrollBar().setValue(90)
        window.view.verticalScrollBar().setValue(40)
        original=state(window)
        bars=(window.view.horizontalScrollBar().value(),window.view.verticalScrollBar().value())
        preview=window.preview.toPlainText()
        loaded(window,qapp,b)
        def forbidden(*args,**kwargs):
            raise AssertionError('cached file triggered OCR or render')
        monkeypatch.setattr(window.worker.ocr,'recognize',forbidden)
        cached=window.worker.sessions[path_key(str(a))]
        monkeypatch.setattr(cached.document,'render',forbidden)
        open_cached(window,qapp,a)
        assert state(window)==original
        assert window.current_enhanced==enhance
        assert (window.view.horizontalScrollBar().value(),window.view.verticalScrollBar().value())==bars
        assert window.preview.toPlainText()==preview and '메모리 결과 복원' in window.status.text()
        window.copy_selection()
        pump(qapp,lambda:qapp.clipboard().text()==preview)
        window.documents.list.setFocus()
        QTest.keyClick(window.documents.list,Qt.Key.Key_C,Qt.KeyboardModifier.ControlModifier)
        pump(qapp,lambda:qapp.clipboard().text()==preview)
        assert all(hashlib.sha256(p.read_bytes()).digest()==h for p,h in before.items())
    finally:
        close(window,qapp)
        qapp.clipboard().clear()


def test_rotation_region_result_undo_and_orientation_history_restore(qapp,samples):
    from region import RegionResult
    window=MainWindow()
    window.show()
    a,b=samples/'sample.png',samples/'blank.png'
    try:
        loaded(window,qapp,a)
        window.rotate_current()
        pump(qapp,lambda:not window.busy)
        baseline=tuple(window.view.words)
        replacement=Word('12s4',((10,10),(90,10),(90,60),(10,60)),0,0,.95)
        window.region_loaded(RegionResult((0,0,100,70),(replacement,),frozenset(range(len(baseline)))))
        window.region_dialog.accept()
        qapp.processEvents()
        window.view.select([0])
        window.view.zoom(1.5)
        original=state(window)
        orientations=dict(window.orientation_states)
        loaded(window,qapp,b)
        open_cached(window,qapp,a)
        assert state(window)==original and window.rotation==1
        assert window.orientation_states==orientations and tuple(window.region_undo)==baseline
        window.set_numeric_compare_mode(True)
        window.start_region((0,0,100,70))
        assert window.numeric_original.toPlainText()=='12s4' and window.numeric_corrected.toPlainText()=='1254'
        QTest.mouseClick(window.numeric_copy_corrected,Qt.MouseButton.LeftButton)
        pump(qapp,lambda:qapp.clipboard().text()=='1254')
        QTest.keyClick(window.numeric_dialog,Qt.Key.Key_C,Qt.KeyboardModifier.ControlModifier)
        pump(qapp,lambda:qapp.clipboard().text()=='12s4')
        window.numeric_dialog.reject()
        qapp.processEvents()
        window.undo_region()
        assert tuple(window.view.words)==baseline
        for _ in range(3):
            window.rotate_current()
            pump(qapp,lambda:not window.busy)
        assert window.rotation==0
    finally:
        close(window,qapp)
        qapp.clipboard().clear()


@pytest.mark.parametrize('failure',['broken.pdf','missing.png','cancel','memory'])
def test_failed_or_cancelled_switch_retains_both_saved_states(qapp,samples,monkeypatch,failure):
    window=MainWindow()
    window.show()
    release,started=threading.Event(),threading.Event()
    try:
        a,b=samples/'scanned.pdf',samples/'sample.png'
        loaded(window,qapp,a,1)
        window.view.select([0])
        window.view.zoom(1.7)
        original=state(window)
        loaded(window,qapp,b)
        current=state(window)
        saved=window.worker.sessions[path_key(str(a))]
        if failure in ['cancel','memory']:
            original_bytes=Image.Image.tobytes
            def controlled(image,*args,**kwargs):
                if image is saved.page_image:
                    if failure=='memory':
                        raise MemoryError('controlled restore conversion failure')
                    started.set()
                    release.wait(10)
                return original_bytes(image,*args,**kwargs)
            monkeypatch.setattr(Image.Image,'tobytes',controlled)
            choose(window,a)
            if failure=='cancel':
                pump(qapp,started.is_set)
                window.cancel_job()
                release.set()
        else:
            window.start(str(samples/failure),0)
        pump(qapp,lambda:not window.busy)
        assert state(window)==current and path_key(str(a)) in window.worker.sessions
        monkeypatch.undo()
        open_cached(window,qapp,a)
        assert state(window)==original
    finally:
        release.set()
        close(window,qapp)


def test_remove_clear_and_exit_release_inactive_resources_without_closing_current(qapp,samples):
    window=MainWindow()
    window.show()
    try:
        a,b,c=samples/'scanned.pdf',samples/'sample.png',samples/'sample.jpg'
        loaded(window,qapp,a,1)
        document_a=window.worker.document
        loaded(window,qapp,b)
        document_b=window.worker.document
        loaded(window,qapp,c)
        current=state(window)
        window.documents.list.setCurrentItem(window.documents.items[path_key(str(a))])
        window.documents.remove_selected()
        pump(qapp,lambda:path_key(str(a)) not in window.worker.sessions and document_a.pdf is None)
        assert document_a.pdf is None and state(window)==current
        assert path_key(str(a)) not in window.file_states
        window.documents.clear()
        pump(qapp,lambda:not window.worker.sessions)
        assert not window.file_states and state(window)==current
        loaded(window,qapp,a)
        loaded(window,qapp,b)
        assert window.worker.sessions
    finally:
        close(window,qapp)
    assert not window.worker.sessions and not window.file_states


def test_explicit_file_open_refreshes_cached_snapshot_and_shutdown_clears_session(qapp,samples,tmp_path):
    window=MainWindow()
    window.show()
    a=tmp_path/'editable.png'
    a.write_bytes((samples/'sample.png').read_bytes())
    try:
        loaded(window,qapp,a)
        loaded(window,qapp,samples/'blank.png')
        Image.new('RGB',(80,60),'white').save(a)
        open_cached(window,qapp,a)
        assert any(w.text=='Hello' for w in window.view.words)
        loaded(window,qapp,a)  # Explicit open uses the existing fresh-file path.
        assert not window.view.words and window.worker.source_image.size==(80,60)
        loaded(window,qapp,samples/'sample.jpg')
        open_cached(window,qapp,a)
        assert not window.view.words
    finally:
        close(window,qapp)
    restarted=MainWindow()
    try:
        assert not restarted.file_states and not restarted.worker.sessions and restarted.path is None
    finally:
        close(restarted,qapp)


def test_resized_window_restores_zoom_and_reading_location(qapp,samples):
    window=MainWindow()
    window.show()
    try:
        a,b=samples/'sample.png',samples/'blank.png'
        loaded(window,qapp,a)
        window.view.zoom(3)
        window.view.centerOn(650,300)
        zoom=window.view.transform().m11()
        center=window.view.mapToScene(window.view.viewport().rect().center())
        loaded(window,qapp,b)
        window.resize(800,620)
        qapp.processEvents()
        open_cached(window,qapp,a)
        restored=window.view.mapToScene(window.view.viewport().rect().center())
        assert window.view.transform().m11()==zoom
        assert abs(center.x()-restored.x())<2 and abs(center.y()-restored.y())<2
    finally:
        close(window,qapp)


def test_worker_explicit_reopen_closes_superseded_copy_once(qapp,monkeypatch,tmp_path):
    import app
    monkeypatch.setattr(app,'Document',FakeDocument)
    worker=Worker()
    worker.ocr=CountingOCR()
    a,b=str(tmp_path/'a.pdf'),str(tmp_path/'b.png')
    worker.process(OCRJob(a,0))
    first=worker.document
    worker.process(OCRJob(a,1,keep_current=True))
    second=worker.document
    assert first.closed==1 and second.closed==0 and not worker.sessions
    worker.process(OCRJob(b,0,keep_current=True))
    worker.process(OCRJob(a,0,keep_current=True))
    assert second.closed==1
    worker.forget_documents(list(worker.sessions))
    worker.document.close()


@pytest.mark.parametrize('kind',['clipboard','capture'])
def test_memory_image_input_preserves_queued_file_work_for_return(qapp,samples,kind):
    from test_clipboard_image import press_paste
    from PySide6.QtGui import QImage
    window=MainWindow()
    window.show()
    try:
        a=samples/'scanned.pdf'
        loaded(window,qapp,a,1)
        window.view.select([0,1])
        window.view.zoom(1.7)
        original=state(window)
        if kind=='clipboard':
            press_paste(window,qapp,QImage(str(samples/'sample.png')))
        else:
            window.start(None,0,image=Image.new('RGB',(80,60),'white'))
        pump(qapp,lambda:not window.busy)
        open_cached(window,qapp,a)
        assert state(window)==original
    finally:
        close(window,qapp)
        qapp.clipboard().clear()
