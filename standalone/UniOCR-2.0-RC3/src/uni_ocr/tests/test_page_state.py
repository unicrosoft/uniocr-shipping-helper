import hashlib
import threading
import pytest
from PIL import Image
from PySide6.QtCore import Qt
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest
from app import MainWindow, Worker, OCRJob
from core import Word, DocumentError
from document_list import path_key
from session_state import FileViewState
from test_app import qapp, pump, samples
from test_clipboard_image import close
from test_document_list import choose
from test_session_state import FakeDocument, CountingOCR, loaded, open_cached


def frame(window):
    saved=FileViewState.capture(window)
    return (window.current_page,window.page_count,saved.words,set(saved.selected),saved.transform,
            saved.horizontal,saved.vertical,saved.rotation,saved.enhanced,saved.undo,saved.orientations,
            window.worker.document,window.worker.source_image,window.worker.page_image)


def go(window,qapp,index):
    window.go(index)
    pump(qapp,lambda:not window.busy and window.current_page==index)


def controlled(window,text,zoom=1.3):
    window.view.replace_words([Word(text,((10,10),(120,10),(120,70),(10,70)),0,0,.95)])
    window.view.select([0])
    window.view.zoom(zoom)
    window.view.horizontalScrollBar().setValue(60)
    window.view.verticalScrollBar().setValue(25)


def test_worker_page_round_trip_uses_owned_pixels_without_read_or_ocr(qapp,monkeypatch,tmp_path):
    import app
    monkeypatch.setattr(app,'Document',FakeDocument)
    w=Worker(); w.ocr=CountingOCR()
    w.process(OCRJob(str(tmp_path/'a.pdf'),0))
    doc=w.document; image=w.page_image; raw=w.source_image
    w.process(OCRJob(None,1))
    assert w.pages[0].page_image is image and doc.closed==0
    w.process(OCRJob(None,0,cached_words=(),restore_page=True))
    assert w.page_image is image and w.source_image is raw and w.document is doc
    assert doc.renders==2 and w.ocr.calls==2 and set(w.pages)=={1}
    doc.close()


@pytest.mark.parametrize('fail',['cancel','conversion','missing','null'])
def test_worker_page_restore_failure_keeps_current_and_target(qapp,monkeypatch,tmp_path,fail):
    import app
    monkeypatch.setattr(app,'Document',FakeDocument)
    w=Worker(); w.ocr=CountingOCR()
    w.process(OCRJob(str(tmp_path/'a.pdf'),0)); w.process(OCRJob(None,1))
    current=(w.document,w.page_image,w.source_image,w.page_index)
    target=w.pages[0]
    if fail=='cancel':
        w.cancelled.set()
    elif fail=='conversion':
        def failed(*args,**kwargs): raise MemoryError('controlled conversion failure')
        monkeypatch.setattr(Image.Image,'tobytes',failed)
    elif fail=='null':
        class NullImage:
            Format=QImage.Format
            def __init__(self,*args): pass
            def copy(self): return QImage()
        monkeypatch.setattr(app,'QImage',NullImage)
    errors=[]; w.failed.connect(errors.append)
    w.process(OCRJob(None,3 if fail=='missing' else 0,cached_words=(),restore_page=True))
    assert errors and (w.document,w.page_image,w.source_image,w.page_index)==current
    assert w.pages[0] is target and w.document.closed==0
    w.document.close()


@pytest.mark.parametrize('mode',['plain','rotated','enhanced'])
def test_each_page_restores_ocr_zoom_scroll_selection_rotation_and_history(qapp,samples,monkeypatch,mode):
    window=MainWindow();window.show()
    path=samples/'scanned.pdf';digest=hashlib.sha256(path.read_bytes()).digest()
    try:
        loaded(window,qapp,path)
        if mode=='rotated':
            window.rotate_current();pump(qapp,lambda:not window.busy)
        elif mode=='enhanced':
            window.start(None,0,enhance=True);pump(qapp,lambda:not window.busy)
        controlled(window,'12s4',2.1)
        qapp.processEvents(); first=frame(window)
        go(window,qapp,1)
        assert not window.view.selected and not window.preview.toPlainText()
        window.rotate_current();pump(qapp,lambda:not window.busy)
        controlled(window,'123l',2.4)
        qapp.processEvents(); second=frame(window)
        rotations=dict(window.page_rotations)
        def forbidden(*args,**kwargs):raise AssertionError('warm page triggered recognition or render')
        monkeypatch.setattr(window.worker.ocr,'recognize',forbidden)
        monkeypatch.setattr(window.worker.document,'render',forbidden)
        for _ in range(2):
            go(window,qapp,0)
            assert frame(window)==first and window.page_rotations==rotations
            window.copy_selection();pump(qapp,lambda:qapp.clipboard().text()=='12s4')
            go(window,qapp,1)
            assert frame(window)==second and window.page_rotations==rotations
            QTest.keyClick(window.view,Qt.Key.Key_C,Qt.KeyboardModifier.ControlModifier)
            pump(qapp,lambda:qapp.clipboard().text()=='123l')
        assert hashlib.sha256(path.read_bytes()).digest()==digest
    finally:
        close(window,qapp);qapp.clipboard().clear()


def test_region_apply_undo_and_numeric_comparison_survive_page_round_trip(qapp,samples):
    from region import RegionResult
    window=MainWindow();window.show()
    try:
        loaded(window,qapp,samples/'scanned.pdf')
        baseline=tuple(window.view.words)
        word=Word('12s4',((10,10),(110,10),(110,60),(10,60)),0,0,.95)
        window.region_loaded(RegionResult((0,0,120,70),(word,),frozenset(range(len(baseline)))))
        window.region_dialog.accept();qapp.processEvents()
        first=frame(window)
        go(window,qapp,1);go(window,qapp,0)
        assert frame(window)==first and window.undo_button.isEnabled()
        window.set_numeric_compare_mode(True);window.start_region((0,0,120,70))
        assert window.numeric_original.toPlainText()=='12s4' and window.numeric_corrected.toPlainText()=='1254'
        QTest.mouseClick(window.numeric_copy_corrected,Qt.MouseButton.LeftButton)
        pump(qapp,lambda:qapp.clipboard().text()=='1254')
        QTest.keyClick(window.numeric_dialog,Qt.Key.Key_C,Qt.KeyboardModifier.ControlModifier)
        pump(qapp,lambda:qapp.clipboard().text()=='12s4')
        window.numeric_dialog.reject();qapp.processEvents()
        window.undo_region()
        assert tuple(window.view.words)==baseline
        go(window,qapp,1);go(window,qapp,0)
        assert tuple(window.view.words)==baseline and not window.undo_button.isEnabled()
    finally:
        close(window,qapp);qapp.clipboard().clear()


def test_file_switches_keep_page_maps_separate_for_same_page_numbers(qapp,samples,tmp_path,monkeypatch):
    window=MainWindow();window.show()
    a=samples/'scanned.pdf';b=tmp_path/'other.pdf';b.write_bytes(a.read_bytes())
    try:
        loaded(window,qapp,a);controlled(window,'A0');qapp.processEvents();a0=frame(window)
        go(window,qapp,1);controlled(window,'A1',1.7);qapp.processEvents();a1=frame(window)
        loaded(window,qapp,b);controlled(window,'B0',1.9);qapp.processEvents();b0=frame(window)
        go(window,qapp,1);controlled(window,'B1',2.2);qapp.processEvents();b1=frame(window)
        def forbidden(*args,**kwargs):raise AssertionError('cached transition reran OCR')
        monkeypatch.setattr(window.worker.ocr,'recognize',forbidden)
        open_cached(window,qapp,a);assert frame(window)==a1
        go(window,qapp,0);assert frame(window)==a0
        go(window,qapp,1);assert frame(window)==a1
        open_cached(window,qapp,b);assert frame(window)==b1
        go(window,qapp,0);assert frame(window)==b0
    finally:
        close(window,qapp)


@pytest.mark.parametrize('failure',['cancel','memory','render'])
def test_failed_or_cancelled_page_navigation_keeps_current_and_saved_page(qapp,samples,monkeypatch,failure):
    window=MainWindow();window.show();started=threading.Event();release=threading.Event()
    try:
        loaded(window,qapp,samples/'scanned.pdf');controlled(window,'12s4');qapp.processEvents();first=frame(window)
        if failure=='render':
            def fail(*args,**kwargs):raise DocumentError('controlled render failure')
            original=window.worker.document.render
            monkeypatch.setattr(window.worker.document,'render',fail)
            window.go(1);pump(qapp,lambda:not window.busy)
            assert frame(window)==first and window.page_spin.value()==1
            monkeypatch.setattr(window.worker.document,'render',original)
            go(window,qapp,1)
        else:
            go(window,qapp,1)
        current=frame(window)
        target=window.worker.pages[0]
        original_bytes=Image.Image.tobytes
        if failure!='render':
            def controlled_bytes(image,*args,**kwargs):
                if image is target.page_image:
                    if failure=='memory':raise MemoryError('controlled conversion failure')
                    started.set();release.wait(10)
                return original_bytes(image,*args,**kwargs)
            monkeypatch.setattr(Image.Image,'tobytes',controlled_bytes)
            window.go(0)
            if failure=='cancel':
                pump(qapp,started.is_set);window.cancel_job();release.set()
            pump(qapp,lambda:not window.busy)
            assert frame(window)==current and window.page_spin.value()==2
            assert window.worker.pages[0] is target
            monkeypatch.setattr(Image.Image,'tobytes',original_bytes)
        go(window,qapp,0);assert frame(window)==first
    finally:
        release.set();close(window,qapp)


def test_capture_memory_failure_restores_spin_value_and_leaves_current_page(qapp,samples,monkeypatch):
    window=MainWindow();window.show()
    try:
        loaded(window,qapp,samples/'scanned.pdf');original=frame(window)
        def fail(*args,**kwargs):raise MemoryError('controlled view snapshot failure')
        monkeypatch.setattr(FileViewState,'capture',fail)
        window.page_spin.setValue(2);qapp.processEvents()
        assert not window.busy and window.current_page==0 and window.page_spin.value()==1
        monkeypatch.undo()
        assert frame(window)==original and not window.worker.pages
    finally:
        close(window,qapp)


def test_retry_updates_only_current_page_and_fresh_open_invalidates_old_pages(qapp,samples):
    window=MainWindow();window.show()
    try:
        path=samples/'scanned.pdf'
        loaded(window,qapp,path);controlled(window,'old page zero')
        go(window,qapp,1);controlled(window,'keep page one');qapp.processEvents();second=frame(window)
        go(window,qapp,0)
        window.start(None,0);pump(qapp,lambda:not window.busy)
        assert any(w.text=='Hello' for w in window.view.words)
        first=frame(window)
        go(window,qapp,1);assert frame(window)==second
        go(window,qapp,0);assert frame(window)==first
        loaded(window,qapp,path)
        assert not window.page_states and not window.worker.pages and window.page_rotations=={0:0}
        go(window,qapp,1)
        assert window.view.selected_text()!='keep page one' and any(w.text=='Second' for w in window.view.words)
    finally:
        close(window,qapp)


def test_unvisited_blank_page_is_lazy_and_restores_empty_results(qapp,samples,tmp_path,monkeypatch):
    path=tmp_path/'three.pdf'
    with Image.open(samples/'sample.png') as first:
        first.convert('RGB').save(path,save_all=True,append_images=[first.convert('RGB'),Image.new('RGB',(800,600),'white')],resolution=144)
    window=MainWindow();window.show()
    try:
        loaded(window,qapp,path)
        calls=[];original=window.worker.document.render
        def record(index):calls.append(index);return original(index)
        monkeypatch.setattr(window.worker.document,'render',record)
        go(window,qapp,1);go(window,qapp,0)
        assert calls==[1] and window.page_count==3
        go(window,qapp,2);assert not window.view.words
        assert calls==[1,2]
        empty=frame(window)
        go(window,qapp,0);go(window,qapp,2)
        assert frame(window)==empty and calls==[1,2]
    finally:
        close(window,qapp)


@pytest.mark.parametrize('action',['remove','clear','exit'])
def test_page_resources_are_released_with_list_cleanup_or_exit(qapp,samples,action):
    window=MainWindow();window.show()
    try:
        loaded(window,qapp,samples/'scanned.pdf');go(window,qapp,1)
        original=frame(window)
        assert window.worker.pages and window.page_states
        if action=='exit':
            close(window,qapp)
            assert not window.worker.pages and not window.page_states
            return
        if action=='remove':window.documents.remove_selected()
        else:window.documents.clear()
        pump(qapp,lambda:not window.worker.pages)
        assert not window.page_states and frame(window)==original
    finally:
        if window.thread.isRunning():close(window,qapp)
