import hashlib
import sys
from pathlib import Path
from PIL import Image
import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
sys.path.insert(0,str(Path(__file__).parents[1]))
from core import Word, DocumentError, selection_text
from region import RegionResult, recognize_region, merge_region
from app import MainWindow
from test_app import qapp, ocr, samples, pump, faint_image


def word(text,x,y=30,line=0,order=0):
    return Word(text,((x,y),(x+40,y),(x+40,y+20),(x,y+20)),line,order)


def test_region_expands_whole_words_and_maps_coordinates():
    class FakeOCR:
        def recognize(self,image,enhance=False):
            assert enhance
            assert image.size==(56,36)
            return [word('new',8,8)]
    existing=[word('old',100,100),word('outside',300,100)]
    result=recognize_region(Image.new('RGB',(500,300)),existing,(110,105,130,115),FakeOCR())
    assert result.bounds==(100,100,140,120)
    assert result.removed=={0}
    assert result.words[0].polygon==existing[0].polygon


@pytest.mark.parametrize('bounds',[(0,0,3,3),(600,600,700,700),(0,0,float('nan'),10)])
def test_invalid_region(bounds):
    with pytest.raises(DocumentError):
        recognize_region(Image.new('RGB',(100,100)),[],bounds,None)


def test_region_merge_preserves_outside_and_reading_order():
    existing=[word('left',10),word('old',70,order=1),word('right',140,order=2),word('next',10,80,1)]
    result=RegionResult((70,30,110,50),(word('new',70),),frozenset({1}))
    merged=merge_region(existing,result)
    assert selection_text(merged)=='left new right\nnext'
    assert [(w.text,w.polygon) for w in merged if w.text!='new']==[(w.text,w.polygon) for w in existing if w.text!='old']
    assert merge_region(existing,RegionResult(result.bounds,(),result.removed))==existing


def test_actual_crop_recovers_small_text_in_large_page(ocr):
    image=Image.new('RGB',(3200,2400),'white')
    image.paste(faint_image(),(300,250))
    original=image.tobytes()
    result=recognize_region(image,[],(300,250,1200,470),ocr)
    hello=next(w for w in result.words if w.text=='Hello')
    assert all(320<x<390 and 380<y<420 for x,y in hello.polygon)
    assert image.tobytes()==original


def drag_region(window,bounds):
    view=window.view
    QTest.mouseClick(window.region_button,Qt.MouseButton.LeftButton)
    start=view.mapFromScene(bounds[0],bounds[1])
    end=view.mapFromScene(bounds[2],bounds[3])
    QTest.mousePress(view.viewport(),Qt.MouseButton.LeftButton,pos=start)
    QTest.mouseMove(view.viewport(),end,delay=25)
    QTest.mouseRelease(view.viewport(),Qt.MouseButton.LeftButton,pos=end)


def test_preview_region_review_apply_undo_and_cancel(qapp,tmp_path):
    image=Image.new('RGB',(3200,2400),'white')
    image.paste(faint_image(),(300,250))
    path=tmp_path/'region.png'
    image.save(path)
    digest=hashlib.sha256(path.read_bytes()).hexdigest()
    window=MainWindow()
    window.show()
    try:
        assert not window.region_button.isEnabled()
        window.start(str(path),0)
        pump(qapp,lambda:not window.busy)
        baseline=list(window.view.words)
        original_preview=window.view.scene().items()[-1].pixmap().toImage()
        QTest.mouseClick(window.region_button,Qt.MouseButton.LeftButton)
        QTest.keyClick(window.view,Qt.Key.Key_Escape)
        assert not window.region_button.isChecked()
        assert window.view.words==baseline
        drag_region(window,(290,240,1210,480))
        pump(qapp,lambda:window.region_dialog is not None)
        assert window.view.words==baseline
        assert not window.region_button.isChecked()
        window.region_dialog.reject()
        qapp.processEvents()
        assert window.view.words==baseline
        drag_region(window,(290,240,1210,480))
        pump(qapp,lambda:window.region_dialog is not None)
        window.region_dialog.accept()
        qapp.processEvents()
        assert 'Hello' in [w.text for w in window.view.words]
        assert 'Hello' in window.preview.toPlainText()
        assert window.preview.toPlainText()==window.view.selected_text()
        assert original_preview==window.view.scene().items()[-1].pixmap().toImage()
        i=next(i for i,w in enumerate(window.view.words) if w.text=='Hello')
        window.view.zoom(1.2)
        pos=window.view.mapFromScene(window.view.polygons[i].boundingRect().center())
        QTest.mouseDClick(window.view.viewport(),Qt.MouseButton.LeftButton,pos=pos)
        pump(qapp,lambda:qapp.clipboard().text()=='Hello')
        assert window.preview.toPlainText()=='Hello'
        QTest.mouseClick(window.undo_button,Qt.MouseButton.LeftButton)
        assert window.view.words==baseline
        assert not window.preview.toPlainText()
        assert not window.undo_button.isEnabled()
        window.start_region((0,0,200,150))
        pump(qapp,lambda:not window.busy)
        assert window.region_dialog is None
        assert window.view.words==baseline
        assert '기존 결과는 유지' in window.status.text()
        window.start_region((290,240,1210,480))
        window.cancel_job()
        pump(qapp,lambda:not window.busy)
        assert window.view.words==baseline
        assert window.region_dialog is None
        assert hashlib.sha256(path.read_bytes()).hexdigest()==digest
    finally:
        if window.region_dialog is not None:
            window.region_dialog.reject()
        window.clear_clipboard()
        window.close()
        pump(qapp,lambda:not window.thread.isRunning())


def test_preview_clears_on_page_and_file_transition(qapp,samples):
    window=MainWindow()
    window.show()
    try:
        window.start(str(samples/'scanned.pdf'),0)
        pump(qapp,lambda:not window.busy)
        index=next(i for i,w in enumerate(window.view.words) if w.text=='Hello')
        window.view.select([index])
        assert window.preview.toPlainText()=='Hello'
        window.go(1)
        pump(qapp,lambda:not window.busy)
        assert not window.preview.toPlainText()
        window.view.select([0])
        window.start(str(samples/'blank.png'),0)
        pump(qapp,lambda:not window.busy)
        assert not window.preview.toPlainText()
    finally:
        window.close()
        pump(qapp,lambda:not window.thread.isRunning())
