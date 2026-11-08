"""Region adoption is explicit; first OCR and existing copy behavior survive."""
from dataclasses import replace
import hashlib
import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from app import MainWindow
from core import Word, selection_text
from region import RegionResult, box
from region_comparison import region_text
from session_state import FileViewState
from test_app import qapp, pump, samples
from test_clipboard_image import close
from test_session_state import loaded, open_cached


def proposal(window, text='O0-I1-lL–123'):
    # Controlled candidates test adoption/copy, not recognition accuracy.
    old = window.view.words[0]
    return RegionResult(box(old), (replace(old, text=text),), frozenset({0}))


@pytest.mark.parametrize('cancel', ['button', 'escape', 'close', 'enter'])
def test_compare_does_not_mutate_and_all_cancel_paths_keep_state(qapp, samples, cancel):
    window=MainWindow();window.show()
    try:
        loaded(window,qapp,samples/'sample.png')
        original=tuple(window.view.words)
        window.view.select([0]);window.view.zoom(1.5)
        window.navigate_review(1)
        # Let the zoom-induced scrollbars settle before taking the snapshot.
        for _ in range(3):qapp.processEvents()
        saved=FileViewState.capture(window)
        qapp.clipboard().setText('synthetic sentinel')
        window.region_loaded(proposal(window))
        qapp.processEvents()
        dialog=window.region_dialog
        assert dialog.before_editor.toPlainText()==original[0].text
        assert dialog.original_editor.toPlainText()==original[0].text
        assert dialog.candidate_editor.toPlainText()=='O0-I1-lL–123'
        assert qapp.clipboard().text()=='synthetic sentinel'
        assert FileViewState.capture(window)==saved
        if cancel=='button':QTest.mouseClick(dialog.cancel_button,Qt.MouseButton.LeftButton)
        elif cancel=='escape':QTest.keyClick(dialog,Qt.Key.Key_Escape)
        elif cancel=='close':dialog.close()
        else:QTest.keyClick(dialog.cancel_button,Qt.Key.Key_Return)
        qapp.processEvents()
        assert window.region_dialog is None and FileViewState.capture(window)==saved
        assert qapp.clipboard().text()=='synthetic sentinel'
    finally:
        close(window,qapp);qapp.clipboard().clear()


def test_adopt_only_region_preserve_first_ocr_copy_candidates_and_undo(qapp,samples):
    window=MainWindow();window.show()
    path=samples/'sample.png';digest=hashlib.sha256(path.read_bytes()).digest()
    try:
        loaded(window,qapp,path)
        original=tuple(window.view.words)
        source_pixels=window.worker.source_image.tobytes()
        result=proposal(window)
        window.region_loaded(result);qapp.processEvents()
        dialog=window.region_dialog
        QTest.mouseClick(dialog.copy_candidate,Qt.MouseButton.LeftButton)
        pump(qapp,lambda:qapp.clipboard().text()==result.words[0].text)
        assert tuple(window.view.words)==original
        QTest.keyClick(dialog.candidate_editor,Qt.Key.Key_C,Qt.KeyboardModifier.ControlModifier)
        pump(qapp,lambda:qapp.clipboard().text()==dialog.before_text)
        QTest.mouseClick(dialog.apply_button,Qt.MouseButton.LeftButton);qapp.processEvents()
        assert window.original_words==original
        assert set((w.text,w.polygon) for w in original[1:]).issubset((w.text,w.polygon) for w in window.view.words)
        assert tuple(window.region_undo)==original
        assert window.preview.toPlainText()==result.words[0].text
        QTest.keyClick(window.view,Qt.Key.Key_C,Qt.KeyboardModifier.ControlModifier)
        pump(qapp,lambda:qapp.clipboard().text()==result.words[0].text)
        index=next(i for i,w in enumerate(window.view.words) if w.text==result.words[0].text)
        QTest.mouseDClick(window.view.viewport(),Qt.MouseButton.LeftButton,
                         pos=window.view.mapFromScene(window.view.polygons[index].boundingRect().center()))
        pump(qapp,lambda:qapp.clipboard().text()==result.words[0].text)
        adopted=tuple(window.view.words)
        # A second adoption must never replace the preserved first OCR.
        index=next(i for i,w in enumerate(adopted) if w.text==result.words[0].text)
        second=RegionResult(result.bounds,(replace(result.words[0],text='second'),),frozenset({index}))
        window.region_loaded(second);qapp.processEvents()
        dialog=window.region_dialog
        assert dialog.before_text==result.words[0].text and dialog.original_text==original[0].text
        dialog.before_tabs.setCurrentIndex(1);qapp.processEvents()
        QTest.mouseClick(dialog.copy_original,Qt.MouseButton.LeftButton)
        pump(qapp,lambda:qapp.clipboard().text()==original[0].text)
        QTest.keyClick(dialog,Qt.Key.Key_C,Qt.KeyboardModifier.ControlModifier)
        pump(qapp,lambda:qapp.clipboard().text()==result.words[0].text)
        dialog.accept();qapp.processEvents()
        assert window.original_words==original
        window.undo_region()
        assert tuple(window.view.words)==adopted and window.original_words==original
        assert window.worker.source_image.tobytes()==source_pixels
        assert hashlib.sha256(path.read_bytes()).digest()==digest
    finally:
        close(window,qapp);qapp.clipboard().clear()


def test_originals_follow_page_file_and_rotation_snapshots(qapp,samples):
    window=MainWindow();window.show()
    try:
        loaded(window,qapp,samples/'scanned.pdf')
        first=window.original_words
        window.region_loaded(proposal(window,'selected first'));window.region_dialog.accept();qapp.processEvents()
        adopted=tuple(window.view.words)
        window.rotate_current();pump(qapp,lambda:not window.busy)
        rotated=window.original_words
        assert rotated!=first
        window.region_loaded(proposal(window,'selected rotated'));window.region_dialog.accept();qapp.processEvents()
        for _ in range(3):
            window.rotate_current();pump(qapp,lambda:not window.busy)
        assert window.original_words==first and tuple(window.view.words)==adopted
        window.go(1);pump(qapp,lambda:not window.busy)
        second=window.original_words
        assert second!=first
        window.go(0);pump(qapp,lambda:not window.busy)
        assert window.original_words==first and tuple(window.view.words)==adopted
        loaded(window,qapp,samples/'sample.png')
        assert window.original_words==tuple(window.view.words)
        open_cached(window,qapp,samples/'scanned.pdf')
        assert window.original_words==first and tuple(window.view.words)==adopted
        window.rotate_current();pump(qapp,lambda:not window.busy)
        assert window.original_words==rotated
        assert 'selected rotated' in [w.text for w in window.view.words]
        # Explicit whole-page retry starts a new OCR baseline for that view.
        window.start(None,window.current_page);pump(qapp,lambda:not window.busy)
        assert window.original_words==tuple(window.view.words) and not window.orientation_originals
    finally:close(window,qapp)


@pytest.mark.parametrize('empty', ['before', 'candidate'])
def test_empty_before_is_comparable_empty_candidate_preserves_page(qapp,samples,empty):
    window=MainWindow();window.show()
    try:
        loaded(window,qapp,samples/'blank.png')
        assert window.original_words==()
        candidate=Word('new',((10,10),(100,10),(100,40),(10,40)),0,0)
        words=(candidate,) if empty=='before' else ()
        window.region_loaded(RegionResult((0,0,120,60),words,frozenset()))
        if empty=='before':
            dialog=window.region_dialog
            assert dialog.before_text==dialog.original_text==''
            assert not dialog.copy_before.isEnabled() and not dialog.copy_original.isEnabled()
            assert dialog.copy_candidate.isEnabled()
            dialog.accept();qapp.processEvents()
            assert window.original_words==() and window.view.words==[candidate]
        else:
            assert window.region_dialog is None and not window.view.words
    finally:close(window,qapp)


def test_failed_and_cancelled_recognition_preserve_originals(qapp,samples):
    window=MainWindow();window.show()
    try:
        loaded(window,qapp,samples/'sample.png')
        saved=FileViewState.capture(window)
        window.start(str(samples/'missing.png'),0);pump(qapp,lambda:not window.busy)
        assert FileViewState.capture(window)==saved
        window.worker.cancelled.set()
        window.region_loaded(proposal(window))
        assert window.region_dialog is None and FileViewState.capture(window)==saved
    finally:close(window,qapp)


def test_original_region_uses_geometry_and_preserves_case_and_punctuation():
    words=[Word('outside',((0,0),(20,0),(20,10),(0,10)),0,0),
           Word('O0lI–1,200',((40,0),(80,0),(80,10),(40,10)),0,1)]
    assert region_text(words,(50,0,70,10))=='O0lI–1,200'
    assert region_text(words,(100,100,120,120))==''
