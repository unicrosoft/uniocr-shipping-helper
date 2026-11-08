"""Display marks must never become OCR text, copied markup, or corrections."""
from dataclasses import replace
import pytest
from PySide6.QtGui import QImage
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from app import MainWindow
from core import Word
from region import RegionResult
from region_comparison import highlight, COLORS
from text_difference import compare_texts, graphemes
from test_app import qapp, pump
from test_clipboard_image import close


@pytest.mark.parametrize('before,after,counts',[
    ('','',(0,0,0)),('same','same',(0,0,0)),
    ('','추가',(0,2,0)),('누락','',(0,0,2)),
    ('12O원','120원',(1,0,0)),('AB','XYZ',(2,1,0)),('XYZ','AB',(2,0,1)),
    ('앞뒤','앞추가뒤',(0,2,0)),('앞누락뒤','앞뒤',(0,0,2)),
    ('가','가',(1,0,0)),('é','á',(1,0,0)),
    ('A😀B','A😃B',(1,0,0)),('A👩‍💻B','AB',(0,0,1)),
    ('001100','001I00',(1,0,0)),('a b','a  b',(0,1,0)),
    ('a\nb','ab',(0,0,1)),('a\r\nb','a\nb',(1,0,0)),
    ('a\tb','a b',(1,0,0)),('<tag>&O','<tag>&0',(1,0,0)),
])
def test_character_counts_and_unchanged_raw_values(before,after,counts):
    source=(before,after)
    result=compare_texts(before,after)
    assert (result.changed,result.added,result.missing)==counts
    assert (before,after)==source
    for text,marks in [(before,result.before),(after,result.after)]:
        _,positions=graphemes(text)
        assert all(m.start in positions and m.end in positions and m.start<m.end for m in marks)
        assert all(a.end<=b.start for a,b in zip(marks,marks[1:]))


def test_utf16_positions_do_not_split_emoji_or_combining_graphemes(qapp):
    from PySide6.QtWidgets import QPlainTextEdit
    before='😀 é 👩‍💻 O\r\n끝'
    after='😀 é 👩‍💻 0\r\n끝'
    result=compare_texts(before,after)
    editor=QPlainTextEdit(before)
    highlight(editor,result.before)
    marks=editor.extraSelections()
    assert len(marks)==1 and marks[0].cursor.selectedText()=='O'
    assert editor.toPlainText()==before.replace('\r\n','\n')
    assert not editor.document().isModified()


def test_long_repeated_input_keeps_edges_and_returns_bounded_marks():
    before=('O0123456789 '*700)
    after=''.join('X' if i%300==150 else c for i,c in enumerate(before))
    result=compare_texts(before,after)
    assert result.changed==sum(a!=b for a,b in zip(before,after))
    assert result.added==result.missing==0
    assert result.before[0].start==150
    assert result.before[-1].end==after.rfind('X')+1
    assert before.startswith('O0123456789 ') and len(after)==len(before)


def controlled_window(qapp):
    window=MainWindow();window.show()
    text='alphaX beta OYgamma'
    word=Word(text,((20,20),(500,20),(500,70),(20,70)),0,0,.8)
    image=QImage(900,500,QImage.Format.Format_RGB888);image.fill(Qt.GlobalColor.white)
    window.view.set_page(image,[word])
    window.original_words=(replace(word,text='original O0 <tag> &'),)
    result=RegionResult((20,20,500,70),(replace(word,text='alpha beta 0gammaZ'),),frozenset({0}))
    return window,word,result


def test_colors_tab_basis_and_all_copy_paths_leave_raw_ocr_unchanged(qapp):
    window,word,result=controlled_window(qapp)
    try:
        raw=window.original_words
        window.region_loaded(result);qapp.processEvents()
        dialog=window.region_dialog
        before_marks=dialog.before_editor.extraSelections()
        after_marks=dialog.candidate_editor.extraSelections()
        assert any(s.format.fontStrikeOut() for s in before_marks)
        assert any(s.format.fontUnderline() for s in after_marks)
        assert any(s.format.background().color().name()==COLORS['added'][0] for s in after_marks)
        assert dialog.before_editor.toPlainText()==word.text
        assert dialog.candidate_editor.toPlainText()==result.words[0].text
        assert not dialog.before_editor.document().isModified()
        assert '적용 전' in dialog.difference_summary.text()
        QTest.mouseClick(dialog.copy_candidate,Qt.MouseButton.LeftButton)
        pump(qapp,lambda:qapp.clipboard().text()==result.words[0].text)
        assert not qapp.clipboard().mimeData().hasHtml()
        QTest.keyClick(dialog.candidate_editor,Qt.Key.Key_C,Qt.KeyboardModifier.ControlModifier)
        pump(qapp,lambda:qapp.clipboard().text()==word.text)
        assert window.view.words==[word] and window.original_words==raw
        dialog.before_tabs.setCurrentIndex(1);qapp.processEvents()
        assert '처음 OCR' in dialog.difference_summary.text()
        assert dialog.original_editor.extraSelections()
        QTest.mouseClick(dialog.copy_original,Qt.MouseButton.LeftButton)
        pump(qapp,lambda:qapp.clipboard().text()==raw[0].text)
        dialog.before_tabs.setCurrentIndex(0);qapp.processEvents()
        assert '적용 전' in dialog.difference_summary.text()
        assert len(dialog.comparisons)==2
        dialog.accept();qapp.processEvents()
        assert window.view.words==list(result.words) and window.original_words==raw
        window.undo_region()
        assert window.view.words==[word] and window.original_words==raw
    finally:close(window,qapp);qapp.clipboard().clear()


def test_remarking_empty_or_equal_text_clears_stale_color_without_editing(qapp):
    from PySide6.QtWidgets import QPlainTextEdit
    editor=QPlainTextEdit('a')
    highlight(editor,compare_texts('a','b').before)
    assert editor.extraSelections()
    highlight(editor,compare_texts('a','a').before)
    assert not editor.extraSelections() and editor.toPlainText()=='a'
    editor.setPlainText('')
    highlight(editor,compare_texts('','added').before)
    assert not editor.extraSelections() and editor.toPlainText()==''


def test_dialog_does_not_normalize_raw_crlf_combining_or_html_on_copy(qapp):
    window,word,result=controlled_window(qapp)
    raw='😀 é\r\n<tag>&O0'
    try:
        window.view.replace_words([replace(word,text=raw)])
        window.original_words=tuple(window.view.words)
        window.region_loaded(replace(result,words=(replace(word,text=raw+'!'),)))
        qapp.processEvents();dialog=window.region_dialog
        QTest.keyClick(dialog,Qt.Key.Key_C,Qt.KeyboardModifier.ControlModifier)
        pump(qapp,lambda:qapp.clipboard().text()==raw)
        QTest.mouseClick(dialog.copy_candidate,Qt.MouseButton.LeftButton)
        pump(qapp,lambda:qapp.clipboard().text()==raw+'!')
        assert not qapp.clipboard().mimeData().hasHtml()
        assert dialog.before_text==raw and dialog.candidate_text==raw+'!'
        dialog.reject();qapp.processEvents()
        assert window.view.words[0].text==raw and window.original_words[0].text==raw
    finally:close(window,qapp);qapp.clipboard().clear()
