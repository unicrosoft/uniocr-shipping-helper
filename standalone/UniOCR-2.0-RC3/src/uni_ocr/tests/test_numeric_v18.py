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


@pytest.mark.parametrize('raw,expected',[
    ('12s4','1254'),('123b','1238'),('z234','2234'),('s12z','5122'),
    ('12s456b8','12545688'),('123412z','1234122'),('sbz1','5821'),
    ('1,23s.48','1,235.48'),('  12s4\n\tz234  ','  1254\n\t2234  '),
    ('010-12s4-56b8','010-1254-5688'),('0z-12s-56b8','02-125-5688'),
    ('0s1 - 123 - z678','051 - 123 - 2678'),('010  12s4\t56b8','010  1254\t5688'),
    ('12가3sb6','12가3586'),('b23허45z1','823허4521'),('12 가 34s6','12 가 3456'),
    ('S1bZ','5182')])
def test_lowercase_s_b_z_only_inside_numeric_context(raw,expected):
    assert propose_numeric_correction(raw).corrected==raw
    result=propose_numeric_correction(raw,True)
    assert result.original==raw and result.corrected==expected
    assert result.changes==sum(a!=b for a,b in zip(raw,expected))


@pytest.mark.parametrize('raw',[
    'sbzI','ssss','bbbb','zzzz','s','b','z','1s','1b','1z','1234s','12341b',
    'LOCAL123','Ab12s4','model-z123','bus123','size123','12s4 A1','12s4 s',
    '12s4.1z','1,23s.4b','099-12s4-56b8','0b0-1234-56s8',
    '00가12s4','012가34b6','12한34z6','서울12가34s6'])
def test_lowercase_insufficient_evidence_preserves_original(raw):
    result=propose_numeric_correction(raw,True)
    assert result.original==result.corrected==raw and result.changes==0


@pytest.mark.parametrize('raw,expected',[('s12b','5128'),('z234','2234'),('S1bZ','5182')])
def test_lowercase_comparison_original_shortcuts_and_engine_preserved(qapp,samples,raw,expected):
    window=MainWindow()
    window.show()
    try:
        window.start(str(samples/'sample.png'),0)
        pump(qapp,lambda:not window.busy)
        engine=window.worker.ocr
        words=[Word(raw,((100,100),(300,100),(300,160),(100,160)),0,0,.92)]
        window.view.replace_words(words)
        window.view.select([0])
        image=window.view.scene().items()[-1].pixmap().toImage()
        window.set_numeric_compare_mode(True)
        window.start_region((80,80,320,180))
        assert window.numeric_original.toPlainText()==raw
        assert window.numeric_corrected.toPlainText()==expected
        QTest.mouseClick(window.numeric_copy_corrected,Qt.MouseButton.LeftButton)
        pump(qapp,lambda:qapp.clipboard().text()==expected)
        QTest.keyClick(window.numeric_dialog,Qt.Key.Key_C,Qt.KeyboardModifier.ControlModifier)
        pump(qapp,lambda:qapp.clipboard().text()==raw)
        window.numeric_dialog.reject()
        qapp.processEvents()
        for use_double_click in [True,False]:
            window.copy_text('sentinel')
            pump(qapp,lambda:qapp.clipboard().text()=='sentinel')
            if use_double_click:
                point=window.view.mapFromScene(window.view.polygons[0].boundingRect().center())
                QTest.mouseDClick(window.view.viewport(),Qt.MouseButton.LeftButton,pos=point)
            else:
                QTest.keyClick(window.view,Qt.Key.Key_C,Qt.KeyboardModifier.ControlModifier)
            pump(qapp,lambda:qapp.clipboard().text()==raw)
        assert window.view.words==words and window.view.selected=={0}
        assert window.worker.ocr is engine
        assert window.view.scene().items()[-1].pixmap().toImage()==image
    finally:
        if window.numeric_dialog is not None:
            window.numeric_dialog.reject()
        window.clear_clipboard()
        window.close()
        pump(qapp,lambda:not window.thread.isRunning())
