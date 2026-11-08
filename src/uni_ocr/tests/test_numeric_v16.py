import sys
from pathlib import Path
import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
sys.path.insert(0,str(Path(__file__).parents[1]))
from numeric_correction import propose_numeric_correction
from core import Word
from app import MainWindow
from test_app import qapp,pump,samples


@pytest.mark.parametrize('original,expected',[
    ('12I4','1214'),('123l','1231'),('L234','1234'),('O1OI','0101'),
    ('12I456l8','12145618'),('1I23I45L','11231451'),('123412I','1234121'),
    ('1234III1','12341111'),('1,23I.45','1,231.45'),
    ('  12I4\n\tL234  ','  1214\n\t1234  '),
    ('010-12I4-5678','010-1214-5678'),('O1O-123l-5678','010-1231-5678'),
    ('02-12I-5678','02-121-5678'),('031-123-L678','031-123-1678'),
    ('070-12I4-5678','070-1214-5678'),('010  12I4\t5678','010  1214\t5678'),
    ('010 - 12I4 - 5678','010 - 1214 - 5678'),('01012I45678','01012145678'),
    ('12가34I6','12가3416'),('I23허456l','123허4561'),('12 가 34I6','12 가 3416')])
def test_expanded_numeric_proposals_only_inside_explicit_context(original,expected):
    assert propose_numeric_correction(original).corrected==original
    result=propose_numeric_correction(original,True)
    assert result.original==original and result.corrected==expected
    assert result.changes==sum(a!=b for a,b in zip(original,expected))
    assert '근거' in result.reason


@pytest.mark.parametrize('text',[
    'LOCAL123','LOCAL12I4','AB12I4','modelL234','IIII','IIlL','I','l','L','I2',
    '1234I','12341I','12I4 I','12I4 A1','12I4 IIII',
    '099-12I4-5678','099 12I4 5678','010-12I-5678','010--12I4-5678',
    'OIO-IIII-II1I','00가12I4','012가34I6','12한34I6','서울12가34I6','12가34I',
    '1234/12I4','12I4원','１２I4'])
def test_insufficient_or_unsupported_fields_preserve_entire_original(text):
    result=propose_numeric_correction(text,True)
    assert result.original==result.corrected==text and result.changes==0


def test_block_boundary_does_not_recombine_separators_or_tail_evidence():
    assert propose_numeric_correction('12341I',True).changes==0
    assert propose_numeric_correction('123412I',True).corrected=='1234121'
    assert propose_numeric_correction('12I4 1I',True).changes==0
    assert propose_numeric_correction('12I4.1I',True).changes==0
    result=propose_numeric_correction('O1OI',True)
    assert '명시한 숫자 문맥 예외' in result.reason


def test_phone_and_vehicle_structure_take_precedence_over_short_groups():
    phone=propose_numeric_correction('02-12I-5678',True)
    assert phone.corrected=='02-121-5678' and '전화번호' in phone.reason
    plate=propose_numeric_correction('I2가3456',True)
    assert plate.corrected=='12가3456' and '차량번호' in plate.reason


def test_v16_comparison_copy_selection_original_and_engine_unchanged(qapp,samples):
    window=MainWindow()
    window.show()
    try:
        window.start(str(samples/'sample.png'),0)
        pump(qapp,lambda:not window.busy)
        engine=window.worker.ocr
        words=[Word('O1OI',((100,100),(300,100),(300,160),(100,160)),0,0,.92)]
        window.view.replace_words(words)
        window.view.select([0])
        window.set_numeric_compare_mode(True)
        window.start_region((80,80,320,180))
        assert window.numeric_original.toPlainText()=='O1OI'
        assert window.numeric_corrected.toPlainText()=='0101'
        QTest.mouseClick(window.numeric_copy_corrected,Qt.MouseButton.LeftButton)
        pump(qapp,lambda:qapp.clipboard().text()=='0101')
        QTest.keyClick(window.numeric_dialog,Qt.Key.Key_C,Qt.KeyboardModifier.ControlModifier)
        pump(qapp,lambda:qapp.clipboard().text()=='O1OI')
        window.numeric_dialog.reject()
        qapp.processEvents()
        window.copy_text('sentinel')
        pump(qapp,lambda:qapp.clipboard().text()=='sentinel')
        pos=window.view.mapFromScene(window.view.polygons[0].boundingRect().center())
        QTest.mouseDClick(window.view.viewport(),Qt.MouseButton.LeftButton,pos=pos)
        pump(qapp,lambda:qapp.clipboard().text()=='O1OI')
        window.copy_text('sentinel')
        pump(qapp,lambda:qapp.clipboard().text()=='sentinel')
        QTest.keyClick(window.view,Qt.Key.Key_C,Qt.KeyboardModifier.ControlModifier)
        pump(qapp,lambda:qapp.clipboard().text()=='O1OI')
        assert window.view.words==words and window.view.selected=={0}
        assert window.worker.ocr is engine
    finally:
        if window.numeric_dialog is not None:
            window.numeric_dialog.reject()
        window.clear_clipboard()
        window.close()
        pump(qapp,lambda:not window.thread.isRunning())
