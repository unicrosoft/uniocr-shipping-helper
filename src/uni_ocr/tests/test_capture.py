import ctypes
from pathlib import Path
import sys
import pytest
from PIL import Image
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
sys.path.insert(0,str(Path(__file__).parents[1]))
from screen_capture import (Monitor,bounding_box,selection_box,native_to_local,
    crop_selection,MemoryDocument,WindowsCapture,GlobalCaptureHotkey,CaptureSession)
from core import DocumentError,Word
from app import MainWindow,Worker,OCRJob
from test_app import qapp,pump,samples


@pytest.mark.parametrize('box,expected',[
    ((-1900,20,-1700,120),(200,100)),((1800,100,2100,300),(300,200)),
    ((-100,-100,200,100),(300,200)),((0,0,1,1),(1,1))])
def test_native_pixel_crops_negative_origin_and_monitor_seams(box,expected):
    bounds=(-1920,-1080,3840,2160)
    image=Image.new('RGB',(5760,3240),'white')
    image.putpixel((box[0]-bounds[0],box[1]-bounds[1]),(3,127,219))
    crop=crop_selection(image,bounds,box)
    assert crop.size==expected and crop.getpixel((0,0))==(3,127,219)


@pytest.mark.parametrize('scale',[1,1.25,1.5,1.75,2])
def test_overlay_dpi_changes_never_change_native_crop(scale):
    monitor=Monitor('test',(-1920,0,0,1080))
    box=(-1820,50,-1420,250)
    rect=native_to_local(box,monitor,1920/scale,1080/scale)
    assert rect.getRect()==pytest.approx((100/scale,50/scale,400/scale,200/scale))
    assert crop_selection(Image.new('RGB',(1920,1080)),monitor.bounds,box).size==(400,200)


def test_mixed_dpi_virtual_desktop_mapping():
    monitors=[Monitor('left',(-1920,0,0,1080)),Monitor('right',(0,-200,3840,1960))]
    assert bounding_box(monitors)==(-1920,-200,3840,1960)
    box=(-100,50,200,250)
    left=native_to_local(box,monitors[0],1920,1080)
    right=native_to_local(box,monitors[1],2560,1440)
    assert left.getRect()==(1820,50,300,200)
    assert right.getRect()==pytest.approx((-100/1.5,250/1.5,200,200/1.5))


@pytest.mark.parametrize('start,end,expected',[
    ((100,100),(0,0),(0,0,100,100)),((5,5),(5,5),None),
    ((-100,-100),(50,50),(0,0,50,50)),((300,300),(400,400),None)])
def test_selection_reverse_empty_and_clip(start,end,expected):
    assert selection_box(start,end,(0,0,200,200))==expected


def test_invalid_capture_is_rejected():
    with pytest.raises(DocumentError):
        bounding_box([])
    with pytest.raises(DocumentError):
        crop_selection(Image.new('RGB',(10,10)),(0,0,10,10),(-1,0,5,5))
    with pytest.raises(DocumentError):
        MemoryDocument(None)


def test_memory_document_preserves_full_resolution_and_no_files(tmp_path):
    image=Image.new('RGB',(4500,80),'white')
    image.putpixel((4499,79),(1,2,3))
    document=MemoryDocument(image)
    assert document.render(0).size==(4500,80)
    assert document.render(0).getpixel((4499,79))==(1,2,3)
    with pytest.raises(DocumentError):
        document.render(1)
    assert list(tmp_path.iterdir())==[]
    document.close()
    with pytest.raises(DocumentError):
        document.render(0)


@pytest.mark.parametrize('failure',['recognition','cancelled','invalid'])
def test_worker_capture_failure_keeps_previous_document(qapp,failure):
    worker=Worker()
    previous=MemoryDocument(Image.new('RGB',(30,20),'red'))
    worker.document=previous
    worker.page_image=worker.source_image=previous.image
    worker.page_index=0
    class FailingOCR:
        def recognize(self,image,enhance=False):
            if failure=='cancelled':
                worker.cancelled.set()
                return []
            raise RuntimeError('controlled failure')
    worker.ocr=FailingOCR()
    messages=[]
    worker.failed.connect(messages.append)
    worker.process(OCRJob(None,0,image=object() if failure=='invalid' else Image.new('RGB',(40,25),'blue')))
    assert messages and worker.document is previous
    assert worker.page_image is previous.image and worker.source_image is previous.image
    assert previous.render(0).getpixel((0,0))==(255,0,0)


def test_repeated_memory_capture_rotation_retry_then_file(qapp,samples):
    window=MainWindow()
    window.show()
    try:
        window.start(str(samples/'scanned.pdf'),1)
        pump(qapp,lambda:not window.busy)
        engine=window.worker.ocr
        for color,size in [('white',(4300,100)),('black',(180,120))]:
            window.start(None,0,image=Image.new('RGB',size,color))
            pump(qapp,lambda:not window.busy)
            assert window.page_count==1 and window.current_page==0 and window.rotation==0
            assert window.worker.source_image.size==size and window.worker.ocr is engine
            assert window.view.sceneRect().width()==size[0]
        window.rotate_current()
        pump(qapp,lambda:not window.busy)
        assert window.worker.page_image.size==(120,180)
        window.start(None,0,enhance=True)
        pump(qapp,lambda:not window.busy)
        assert window.rotation==1 and window.worker.page_image.size==(120,180)
        window.start(str(samples/'scanned.pdf'),0)
        pump(qapp,lambda:not window.busy)
        assert window.page_count==2 and window.rotation==0 and window.worker.ocr is engine
    finally:
        window.close()
        pump(qapp,lambda:not window.thread.isRunning())


def test_snapshot_failure_and_pending_cancel_restore_state(qapp,samples,monkeypatch):
    import app
    window=MainWindow()
    window.show()
    try:
        window.start(str(samples/'sample.png'),0)
        pump(qapp,lambda:not window.busy)
        window.view.select([0])
        window.view.zoom(1.2)
        window.set_numeric_compare_mode(True)
        original=(window.worker.document,tuple(window.view.words),set(window.view.selected),window.view.transform())
        class FailingBackend(WindowsCapture):
            def snapshot(self,bounds):
                raise OSError('controlled API failure')
        monkeypatch.setattr(app,'CaptureSession',lambda parent:CaptureSession(parent,FailingBackend()))
        for immediate in [True,False]:
            window.begin_capture()
            if immediate:
                window.capture_session.finish(None,'취소')
            pump(qapp,lambda:window.capture_session is None)
            assert window.isVisible() and window.numeric_compare_mode
            assert original==(window.worker.document,tuple(window.view.words),set(window.view.selected),window.view.transform())
            QTest.qWait(220)
            assert window.capture_session is None
    finally:
        window.close()
        pump(qapp,lambda:not window.thread.isRunning())


def test_busy_and_dialog_guards_and_close_pending(qapp,samples):
    window=MainWindow()
    window.show()
    try:
        window.start(str(samples/'sample.png'),0)
        window.begin_capture()
        assert window.capture_session is None
        pump(qapp,lambda:not window.busy)
        window.view.replace_words([Word('12s4',((10,10),(100,10),(100,60),(10,60)),0,0,.95)])
        window.set_numeric_compare_mode(True)
        window.start_region((0,0,110,70))
        window.begin_capture()
        assert window.capture_session is None
        window.numeric_dialog.reject()
        qapp.processEvents()
        window.begin_capture()
        session=window.capture_session
        window.begin_capture()
        assert window.capture_session is session
        window.close()
        pump(qapp,lambda:not window.thread.isRunning())
        assert not window.capture_hotkey.registered and session.finished
    finally:
        if window.thread.isRunning():
            window.close()
            pump(qapp,lambda:not window.thread.isRunning())


def test_hotkey_conflict_is_visible_and_cleanup_allows_registration(qapp):
    first=MainWindow()
    second=MainWindow()
    try:
        assert first.capture_hotkey.registered
        assert not second.capture_hotkey.registered
        assert '등록하지 못했습니다' in second.status.text()
        assert second.capture_button.isEnabled()
        first.close()
        pump(qapp,lambda:not first.thread.isRunning())
        retry=GlobalCaptureHotkey(lambda:None)
        assert retry.registered
        retry.close()
    finally:
        first.close()
        second.close()
        pump(qapp,lambda:not second.thread.isRunning())


def test_actual_capture_monitors_seam_foreign_global_hotkey(qapp,samples,tmp_path):
    from capture_verification import capture_checks
    window=MainWindow()
    window.show()
    try:
        window.start(str(samples/'sample.png'),0)
        pump(qapp,lambda:not window.busy)
        checks=[]
        def check(value,name):
            assert value,name
            checks.append(name)
        metadata=capture_checks(window,qapp,lambda predicate:pump(qapp,predicate,timeout=20),check,tmp_path)
        assert len(checks)>=15 and metadata['monitors']
    finally:
        window.clear_clipboard()
        window.close()
        pump(qapp,lambda:not window.thread.isRunning())

def test_capture_ocr_failure_preserves_visible_document_and_recovery(qapp,samples):
    window=MainWindow()
    window.show()
    try:
        window.start(str(samples/'scanned.pdf'),1)
        pump(qapp,lambda:not window.busy)
        window.view.select([0])
        window.view.zoom(1.2)
        previous=(window.path,window.current_page,window.page_count,tuple(window.view.words),
                  set(window.view.selected),window.view.transform(),window.rotation,window.worker.document,
                  window.worker.source_image)
        engine=window.worker.ocr
        class FailingOCR:
            def recognize(self,image,enhance=False):
                raise RuntimeError('controlled capture recognition failure')
        window.worker.ocr=FailingOCR()
        window.start(None,0,image=Image.new('RGB',(100,80),'white'))
        pump(qapp,lambda:not window.busy)
        assert previous==(window.path,window.current_page,window.page_count,tuple(window.view.words),
                          set(window.view.selected),window.view.transform(),window.rotation,window.worker.document,
                          window.worker.source_image)
        assert '원본은 변경되지 않았습니다' in window.status.text()
        window.worker.ocr=engine
        window.start(None,1)
        pump(qapp,lambda:not window.busy)
        assert any(w.text=='Second' for w in window.view.words)
    finally:
        window.close()
        pump(qapp,lambda:not window.thread.isRunning())

def test_first_capture_from_empty_window_and_minimized_restore(qapp):
    from capture_verification import fixture_image
    window=MainWindow()
    window.show()
    try:
        assert window.path is None and window.capture_button.isEnabled()
        window.showMinimized()
        qapp.processEvents()
        window.begin_capture()
        assert window.capture_session is not None
        window.capture_session.finish(None,'취소')
        assert window.isVisible() and not window.isMinimized()
        assert window.path is None and not window.view.words and window.page_count==0
        window.start(None,0,image=fixture_image((900,400)))
        pump(qapp,lambda:not window.busy)
        assert window.page_count==1 and window.current_page==0 and window.rotation==0
        assert window.worker.source_image.size==(900,400)
        assert all(word in [w.text for w in window.view.words] for word in ['한국어','화면','캡처','Hello','world','123'])
        assert window.retry.isEnabled() and window.numeric_button.isEnabled()
    finally:
        window.close()
        pump(qapp,lambda:not window.thread.isRunning())


@pytest.mark.parametrize('factor',[1,2])
def test_native_screen_identity_matches_windows_at_each_qt_scale(factor):
    import os,json,subprocess
    source=str(Path(__file__).parents[1])
    code="""import json,sys
sys.path.insert(0,sys.argv[1])
from PySide6.QtGui import QGuiApplication
from screen_capture import WindowsCapture
app=QGuiApplication([]);backend=WindowsCapture()
expected=sorted(m.name for m in backend.monitors())
actual=sorted(backend.screen_name(s) for s in app.screens())
print(json.dumps({'expected':expected,'actual':actual}))
raise SystemExit(0 if actual==expected else 1)
"""
    env=dict(os.environ,QT_SCALE_FACTOR=str(factor))
    result=subprocess.run([sys.executable,'-c',code,source],capture_output=True,text=True,env=env,timeout=20)
    assert result.returncode==0,result.stdout+'\n'+result.stderr
    record=json.loads(result.stdout);assert record['expected']==record['actual']
