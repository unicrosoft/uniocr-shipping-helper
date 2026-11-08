"""Opt-in frozen GUI checks; all inputs are generated, not user documents."""
from dataclasses import replace
import hashlib
from PySide6.QtCore import Qt, QPoint, QRect
from PySide6.QtTest import QTest
from core import selection_text
from region import RegionResult, box
from region_comparison import region_text
from session_state import FileViewState


def comparison_checks(window, application, wait, check, root, settle):
    path=root/'scanned.pdf'
    digest=hashlib.sha256(path.read_bytes()).hexdigest()
    window.start(str(path),0);wait(lambda:not window.busy);settle()
    original=window.original_words
    window.view.select([0]);window.view.zoom(1.2);settle()
    snapshot=FileViewState.capture(window)
    engine=window.worker.ocr
    bounds=box(window.view.words[0])
    application.clipboard().setText('synthetic comparison sentinel')
    window.start_region(bounds)
    wait(lambda:window.region_dialog is not None);settle()
    dialog=window.region_dialog
    check(dialog.before_text==region_text(original,bounds),'comparison shows actual prior OCR')
    check(dialog.original_text==region_text(original,bounds),'comparison shows preserved first OCR')
    check(bool(dialog.candidate_text),'comparison shows actual local region OCR candidate')
    check(FileViewState.capture(window)==snapshot,'comparison opens without changing page zoom scroll selection or original')
    check(application.clipboard().text()=='synthetic comparison sentinel','comparison opens without copying')
    available=window.screen().availableGeometry()
    check(dialog.width()<=available.width() and dialog.height()<=available.height()-20,'comparison fits scaled screen')
    for width in [600,760]:
        dialog.resize(min(width,available.width()-24),min(540,available.height()-40));settle()
        for widget in [dialog.apply_button,dialog.cancel_button,dialog.copy_before,dialog.copy_candidate,
                       dialog.before_editor,dialog.candidate_editor]:
            check(dialog.rect().contains(QRect(widget.mapTo(dialog,QPoint()),widget.size())),
                  f'comparison width {width} keeps {widget.accessibleName() or widget.text()} inside dialog')
        check(dialog.splitter.orientation()==(Qt.Orientation.Horizontal if dialog.width()>=700 else Qt.Orientation.Vertical),
              f'comparison width {width} adapts pane orientation')
    dialog.grab().save(str(root/'region-comparison.png'))
    QTest.mouseClick(dialog.copy_candidate,Qt.MouseButton.LeftButton)
    wait(lambda:application.clipboard().text()==dialog.candidate_text)
    check(tuple(window.view.words)==snapshot.words,'candidate copy does not apply it')
    QTest.keyClick(dialog.candidate_editor,Qt.Key.Key_C,Qt.KeyboardModifier.ControlModifier)
    wait(lambda:application.clipboard().text()==dialog.before_text)
    check(tuple(window.view.words)==snapshot.words,'dialog Ctrl+C copies prior raw OCR')
    QTest.keyClick(dialog,Qt.Key.Key_Escape);settle()
    check(window.region_dialog is None and FileViewState.capture(window)==snapshot,'Escape preserves complete prior view state')
    window.start_region(bounds);wait(lambda:window.region_dialog is not None);settle()
    dialog=window.region_dialog
    candidate=dialog.candidate_text
    QTest.mouseClick(dialog.apply_button,Qt.MouseButton.LeftButton);settle()
    check(window.preview.toPlainText()==candidate and window.original_words==original,'explicit apply selects candidate and preserves first OCR')
    adopted=tuple(window.view.words)
    index=min(window.view.selected)
    adopted_word=window.view.words[index]
    # Deliberately different raw text tests preservation after repeated adoption.
    # This controlled candidate is NOT an accuracy or quality measurement.
    result=RegionResult(box(adopted_word),(replace(adopted_word,text='O0-I1-lL–123'),),frozenset({index}))
    window.region_loaded(result);settle()
    dialog=window.region_dialog
    check(dialog.before_text==adopted_word.text and dialog.original_text==region_text(original,result.bounds),
          'repeated comparison separates current OCR from preserved first OCR')
    dialog.before_tabs.setCurrentIndex(1);settle()
    QTest.mouseClick(dialog.copy_original,Qt.MouseButton.LeftButton)
    wait(lambda:application.clipboard().text()==dialog.original_text)
    check(tuple(window.view.words)==adopted,'first OCR can be copied separately without applying')
    QTest.mouseClick(dialog.apply_button,Qt.MouseButton.LeftButton);settle()
    QTest.keyClick(window.view,Qt.Key.Key_C,Qt.KeyboardModifier.ControlModifier)
    wait(lambda:application.clipboard().text()=='O0-I1-lL–123')
    check(window.original_words==original,'adopted Ctrl+C keeps OCR case and punctuation without rewriting first OCR')
    point=window.view.mapFromScene(window.view.polygons[min(window.view.selected)].boundingRect().center())
    QTest.mouseDClick(window.view.viewport(),Qt.MouseButton.LeftButton,pos=point)
    wait(lambda:application.clipboard().text()=='O0-I1-lL–123')
    check(window.preview.toPlainText()=='O0-I1-lL–123','adopted double click preserves raw OCR copy')
    current=tuple(window.view.words)
    window.go(1);wait(lambda:not window.busy)
    window.go(0);wait(lambda:not window.busy);settle()
    check(window.original_words==original and tuple(window.view.words)==current,'page round trip preserves adopted and first OCR separately')
    window.start(str(root/'sample.png'),0);wait(lambda:not window.busy)
    window.open_list_file(str(path));wait(lambda:not window.busy);settle()
    check(window.original_words==original and tuple(window.view.words)==current,'file round trip preserves adopted and first OCR separately')
    window.undo_region();settle()
    check(tuple(window.view.words)==adopted and window.original_words==original,'undo restores prior adoption while first OCR stays unchanged')
    check(window.worker.ocr is engine and hashlib.sha256(path.read_bytes()).hexdigest()==digest,
          'comparison reuses engine and preserves original document file')
