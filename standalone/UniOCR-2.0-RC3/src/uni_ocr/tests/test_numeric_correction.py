import sys
from pathlib import Path
import hashlib
import pytest
from PySide6.QtCore import Qt,QRectF
from PySide6.QtTest import QTest
from PySide6.QtGui import QImage
sys.path.insert(0,str(Path(__file__).parents[1]))
from core import Word,selection_text
from numeric_correction import propose_numeric_correction
from app import MainWindow
from test_app import qapp,pump,samples


@pytest.mark.parametrize('text,corrected',[
    ('1O03','1003'),('OO12','0012'),('1,OOO.5O','1,000.50'),
    ('-1O0.5O','-100.50'),('(25O.OO)','(250.00)'),
    ('  1O0\n\t2O0  ','  100\n\t200  '),
    ('1o03','1003'),('oo12','0012'),('1,ooo.5o','1,000.50'),
    ('-1o0.5O','-100.50'),('(25o.Oo)','(250.00)'),
    ('  1o0\n\t2O0  ','  100\n\t200  ')])
def test_explicit_numeric_context_only(text,corrected):
    assert propose_numeric_correction(text).corrected==text
    result=propose_numeric_correction(text,True)
    assert result.original==text and result.corrected==corrected
    assert result.changes==text.count('O')+text.count('o')


@pytest.mark.parametrize('text',['O','OO','ABO123','MODEL-O','o','oo','Oo','ABo123','MODEL-o','o2B','10o원','1,o0','1o..0','o/10','１２o','1o0 A1','1o0 o','10O원','1,O0','1O..0','O/10','１２O','1O0 A1','1O0 O','O2B',''])
def test_ambiguous_mixed_or_malformed_preserves_everything(text):
    result=propose_numeric_correction(text,True)
    assert result.original==result.corrected==text and result.changes==0


def synthetic_words(text):
    return [Word(text,((100,100),(300,100),(300,160),(100,160)),0,0,.92)]


def test_comparison_does_not_change_words_engine_or_original_copy(qapp,samples):
    window=MainWindow()
    window.show()
    try:
        window.start(str(samples/'sample.png'),0)
        pump(qapp,lambda:not window.busy)
        engine=window.worker.ocr
        original_image=window.view.scene().items()[-1].pixmap().toImage()
        # Controlled OCR output isolates the postprocessor from model accuracy.
        window.view.replace_words(synthetic_words('1,Oo3.5o'))
        window.view.select([0])
        words=list(window.view.words)
        view=window.view
        QTest.mouseClick(window.numeric_button,Qt.MouseButton.LeftButton)
        start,end=view.mapFromScene(80.0,80.0),view.mapFromScene(320.0,180.0)
        QTest.mousePress(view.viewport(),Qt.MouseButton.LeftButton,pos=start)
        QTest.mouseMove(view.viewport(),end,delay=25)
        QTest.mouseRelease(view.viewport(),Qt.MouseButton.LeftButton,pos=end)
        pump(qapp,lambda:window.numeric_dialog is not None)
        assert window.numeric_original.toPlainText()=='1,Oo3.5o'
        assert window.numeric_corrected.toPlainText()=='1,003.50'
        QTest.mouseClick(window.numeric_copy_corrected,Qt.MouseButton.LeftButton)
        pump(qapp,lambda:qapp.clipboard().text()=='1,003.50')
        assert '복사했습니다' in window.numeric_copy_notice.text()
        QTest.mouseClick(window.numeric_copy_original,Qt.MouseButton.LeftButton)
        pump(qapp,lambda:qapp.clipboard().text()=='1,Oo3.5o')
        QTest.mouseClick(window.numeric_copy_corrected,Qt.MouseButton.LeftButton)
        pump(qapp,lambda:qapp.clipboard().text()=='1,003.50')
        QTest.keyClick(window.numeric_dialog,Qt.Key.Key_C,Qt.KeyboardModifier.ControlModifier)
        pump(qapp,lambda:qapp.clipboard().text()=='1,Oo3.5o')
        window.numeric_dialog.reject()
        qapp.processEvents()
        assert window.view.words==words and window.view.selected=={0}
        assert window.worker.ocr is engine and not window.busy
        assert window.view.scene().items()[-1].pixmap().toImage()==original_image
        window.copy_text('sentinel')
        pump(qapp,lambda:qapp.clipboard().text()=='sentinel')
        pos=view.mapFromScene(view.polygons[0].boundingRect().center())
        QTest.mouseDClick(view.viewport(),Qt.MouseButton.LeftButton,pos=pos)
        pump(qapp,lambda:qapp.clipboard().text()=='1,Oo3.5o')
        window.copy_text('sentinel')
        pump(qapp,lambda:qapp.clipboard().text()=='sentinel')
        QTest.keyClick(view,Qt.Key.Key_C,Qt.KeyboardModifier.ControlModifier)
        pump(qapp,lambda:qapp.clipboard().text()=='1,Oo3.5o')
        assert window.preview.toPlainText()=='1,Oo3.5o'
    finally:
        if window.numeric_dialog is not None:
            window.numeric_dialog.reject()
        window.clear_clipboard()
        window.close()
        pump(qapp,lambda:not window.thread.isRunning())


def test_mixed_region_boundary_empty_and_mode_cancellation(qapp,samples):
    window=MainWindow()
    window.show()
    try:
        window.start(str(samples/'sample.png'),0)
        pump(qapp,lambda:not window.busy)
        window.view.replace_words(synthetic_words('ABO123'))
        window.set_numeric_compare_mode(True)
        window.start_region((90,90,310,170))
        assert window.numeric_dialog is not None
        assert window.numeric_original.toPlainText()==window.numeric_corrected.toPlainText()=='ABO123'
        assert not window.numeric_copy_corrected.isEnabled()
        window.numeric_dialog.reject()
        qapp.processEvents()
        for bounds in [(150,110,250,150),(500,500,600,600)]:
            window.set_numeric_compare_mode(True)
            window.start_region(bounds)
            assert window.numeric_dialog is None
            assert window.view.words[0].text=='ABO123'
        QTest.mouseClick(window.numeric_button,Qt.MouseButton.LeftButton)
        QTest.mouseClick(window.region_button,Qt.MouseButton.LeftButton)
        assert not window.numeric_compare_mode and not window.numeric_button.isChecked()
        QTest.mouseClick(window.numeric_button,Qt.MouseButton.LeftButton)
        QTest.keyClick(window.view,Qt.Key.Key_Escape)
        assert not window.numeric_button.isChecked() and not window.view.region_mode
        assert window.view.words[0].text=='ABO123'
    finally:
        if window.numeric_dialog is not None:
            window.numeric_dialog.reject()
        window.close()
        pump(qapp,lambda:not window.thread.isRunning())
