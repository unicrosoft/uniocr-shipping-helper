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
    ('12S4','1254'),('123B','1238'),('Z234','2234'),('S12Z','5122'),
    ('12S456B8','12545688'),('123412Z','1234122'),('SBZ1','5821'),
    ('1,23S.48','1,235.48'),('  12S4\n\tZ234  ','  1254\n\t2234  '),
    ('010-12S4-56B8','010-1254-5688'),('0Z-12S-56B8','02-125-5688'),
    ('0S1 - 123 - Z678','051 - 123 - 2678'),('010  12S4\t56B8','010  1254\t5688'),
    ('12가3SB6','12가3586'),('B23허45Z1','823허4521'),('12 가 34S6','12 가 3456')])
def test_uppercase_s_b_z_only_inside_numeric_context(raw,expected):
    assert propose_numeric_correction(raw).corrected==raw
    result=propose_numeric_correction(raw,True)
    assert result.original==raw and result.corrected==expected
    assert result.changes==sum(a!=b for a,b in zip(raw,expected))
    assert '근거' in result.reason


@pytest.mark.parametrize('raw',[
    'SBZI','SSSS','BBBB','ZZZZ','S','B','Z','1S','1B','1Z','1234S','12341B',
    'LOCAL123','AB12S4','MODEL-Z123','BUS123','SIZE123',
    'O2B','o2B','12S4 A1','12S4 S','12S4.1Z','1,23S.4B','099-12S4-56B8','0B0-1234-56S8',
    '00가12S4','012가34B6','12한34Z6','서울12가34S6'])
def test_insufficient_and_mixed_codes_still_preserve_original(raw):
    result=propose_numeric_correction(raw,True)
    assert result.original==result.corrected==raw and result.changes==0


def test_new_mapping_gui_copy_is_separate_and_original_shortcuts_remain(qapp,samples):
    window=MainWindow()
    window.show()
    try:
        window.start(str(samples/'sample.png'),0)
        pump(qapp,lambda:not window.busy)
        engine=window.worker.ocr
        words=[Word('S12B',((100,100),(300,100),(300,160),(100,160)),0,0,.92)]
        window.view.replace_words(words)
        window.view.select([0])
        image=window.view.scene().items()[-1].pixmap().toImage()
        window.set_numeric_compare_mode(True)
        window.start_region((80,80,320,180))
        assert window.numeric_original.toPlainText()=='S12B'
        assert window.numeric_corrected.toPlainText()=='5128'
        QTest.mouseClick(window.numeric_copy_corrected,Qt.MouseButton.LeftButton)
        pump(qapp,lambda:qapp.clipboard().text()=='5128')
        QTest.keyClick(window.numeric_dialog,Qt.Key.Key_C,Qt.KeyboardModifier.ControlModifier)
        pump(qapp,lambda:qapp.clipboard().text()=='S12B')
        window.numeric_dialog.reject()
        qapp.processEvents()
        window.copy_text('sentinel')
        pump(qapp,lambda:qapp.clipboard().text()=='sentinel')
        point=window.view.mapFromScene(window.view.polygons[0].boundingRect().center())
        QTest.mouseDClick(window.view.viewport(),Qt.MouseButton.LeftButton,pos=point)
        pump(qapp,lambda:qapp.clipboard().text()=='S12B')
        window.copy_text('sentinel')
        pump(qapp,lambda:qapp.clipboard().text()=='sentinel')
        QTest.keyClick(window.view,Qt.Key.Key_C,Qt.KeyboardModifier.ControlModifier)
        pump(qapp,lambda:qapp.clipboard().text()=='S12B')
        assert window.view.words==words and window.view.selected=={0}
        assert window.worker.ocr is engine
        assert window.view.scene().items()[-1].pixmap().toImage()==image
    finally:
        if window.numeric_dialog is not None:
            window.numeric_dialog.reject()
        window.clear_clipboard()
        window.close()
        pump(qapp,lambda:not window.thread.isRunning())
