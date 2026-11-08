from pathlib import Path
import sys
from types import SimpleNamespace
import hashlib
import pytest
from PIL import Image
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
sys.path.insert(0,str(Path(__file__).parents[1]))
from core import Word, words_from_result, needs_review, rotate_page
from ocr_adapter import aligned_scores
from app import MainWindow, PageView
from test_app import qapp, ocr, samples, pump


POLY=((0,0),(10,0),(10,10),(0,10))


def test_character_scores_skip_whitespace_without_shifting():
    parts=[('A',1,POLY),('B',1,POLY),('한',1,POLY),('글',1,POLY)]
    assert aligned_scores('AB 한글',[.99,.91,.01,.52,.98],parts)==[.99,.91,.52,.98]
    assert aligned_scores('AB',[.5],parts)==[None]*4


def test_word_confidence_is_minimum_without_rewriting_text():
    parts=[('A',.99,POLY),('B',.91,POLY),('한',.52,POLY),('글',.98,POLY)]
    result=SimpleNamespace(txts=('AB 한글',),word_results=(parts,))
    words=words_from_result(result)
    assert [w.text for w in words]==['AB','한글']
    assert [w.confidence for w in words]==[.91,.52]
    assert not needs_review(words[0])
    assert needs_review(words[1])
    assert needs_review(Word('unknown',POLY,0,0))


@pytest.mark.parametrize('score',[None,float('nan'),-1,1.1])
def test_invalid_confidence_is_unknown(score):
    word=words_from_result(SimpleNamespace(txts=('A',),word_results=([('A',score,POLY)],)))[0]
    assert word.confidence is None and needs_review(word)


def test_uncertain_marks_toggle_without_changing_selection(qapp):
    view=PageView()
    image=Image.new('RGB',(100,100),'white')
    from PySide6.QtGui import QImage
    qimage=QImage(image.tobytes(),100,100,300,QImage.Format.Format_RGB888).copy()
    words=[Word('high',POLY,0,0,.95),Word('low',((20,0),(30,0),(30,10),(20,10)),0,1,.5)]
    view.set_page(qimage,words)
    assert len(view.review_marks)==1
    assert '정답 확률' in view.review_marks[0].toolTip()
    view.select([1])
    view.set_uncertain_visible(False)
    assert not view.review_marks and view.selected_text()=='low'
    view.set_uncertain_visible(True)
    assert len(view.review_marks)==1 and view.selected_text()=='low'


def test_actual_confidence_available_and_rotation_pixels(ocr,samples):
    from core import Document
    doc=Document(samples/'sample.png')
    try:
        image=doc.render(0)
        words=ocr.recognize(image)
        assert words and all(w.confidence is not None and 0<=w.confidence<=1 for w in words)
        turned=rotate_page(image,1)
        assert turned.size==(image.height,image.width)
        assert rotate_page(turned,3).tobytes()==image.tobytes()
        recovered=ocr.recognize(rotate_page(rotate_page(image,3),1))
        assert 'Hello' in [w.text for w in recovered]
    finally:
        doc.close()


def test_rotate_sideways_copy_region_and_four_turn_state(qapp,ocr,samples,tmp_path):
    source=Image.open(samples/'sample.png')
    path=tmp_path/'sideways.png'
    rotate_page(source,3).save(path)
    digest=hashlib.sha256(path.read_bytes()).hexdigest()
    window=MainWindow()
    window.show()
    try:
        assert not window.rotate_button.isEnabled()
        window.start(str(path),0)
        pump(qapp,lambda:not window.busy)
        QTest.mouseClick(window.rotate_button,Qt.MouseButton.LeftButton)
        assert not window.rotate_button.isEnabled()
        pump(qapp,lambda:not window.busy)
        assert window.rotation==1 and window.rotation_label.text()=='90°'
        assert window.view.sceneRect().width()==1400
        assert 'Hello' in [w.text for w in window.view.words]
        i=next(i for i,w in enumerate(window.view.words) if w.text=='Hello')
        window.view.zoom(1.2)
        point=window.view.mapFromScene(window.view.polygons[i].boundingRect().center())
        QTest.mouseDClick(window.view.viewport(),Qt.MouseButton.LeftButton,pos=point)
        pump(qapp,lambda:qapp.clipboard().text()=='Hello')
        assert window.preview.toPlainText()=='Hello'
        window.start_region((70,200,470,290))
        pump(qapp,lambda:window.region_dialog is not None)
        window.region_dialog.accept()
        qapp.processEvents()
        saved=list(window.view.words)
        undo=list(window.region_undo)
        selected=set(window.view.selected)
        for _ in range(4):
            QTest.mouseClick(window.rotate_button,Qt.MouseButton.LeftButton)
            pump(qapp,lambda:not window.busy)
        assert window.rotation==1 and window.view.words==saved
        assert window.region_undo==undo and window.view.selected==selected
        QTest.mouseClick(window.undo_button,Qt.MouseButton.LeftButton)
        assert window.view.words==undo
        assert hashlib.sha256(path.read_bytes()).hexdigest()==digest
    finally:
        if window.region_dialog is not None:
            window.region_dialog.reject()
        window.clear_clipboard()
        window.close()
        pump(qapp,lambda:not window.thread.isRunning())


def test_pdf_page_rotation_memory_reopen_and_failed_rotation(qapp,samples,monkeypatch):
    window=MainWindow()
    window.show()
    try:
        window.start(str(samples/'scanned.pdf'),0)
        pump(qapp,lambda:not window.busy)
        window.rotate_current()
        pump(qapp,lambda:not window.busy)
        assert window.rotation==1
        window.go(1)
        pump(qapp,lambda:not window.busy)
        assert window.rotation==0
        window.go(0)
        pump(qapp,lambda:not window.busy)
        assert window.rotation==1
        old_words=window.view.words
        old_image=window.view.scene().items()[-1].pixmap().toImage()
        def fail(*args,**kwargs):
            raise RuntimeError('simulated OCR failure')
        monkeypatch.setattr(window.worker.ocr,'recognize',fail)
        window.rotate_current()
        pump(qapp,lambda:not window.busy)
        assert window.rotation==1 and window.view.words is old_words
        assert window.view.scene().items()[-1].pixmap().toImage()==old_image
        monkeypatch.undo()
        window.start(str(samples/'scanned.pdf'),0)
        pump(qapp,lambda:not window.busy)
        assert window.rotation==0 and window.page_rotations=={0:0}
    finally:
        window.close()
        pump(qapp,lambda:not window.thread.isRunning())
