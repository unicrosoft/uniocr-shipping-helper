"""Frozen display-difference checks with explicitly controlled OCR text."""
from dataclasses import replace
from PySide6.QtCore import Qt, QPoint, QRect
from PySide6.QtTest import QTest
from region import RegionResult, box
from region_comparison import COLORS
from session_state import FileViewState


def difference_checks(window,application,wait,check,root,settle):
    engine=window.worker.ocr
    word=window.view.words[0]
    before='번호 O1 · 금액 12,300원\n누락 단어\n같은 줄\n코드 AB0'
    after='번호 01 · 금액 12,300원\n같은 줄\n추가 단어\n코드 AB0'
    preserved='처음 OCR O0 I1 · 보존본'
    # Controlled strings distinguish the three mark types. No accuracy claim.
    window.view.replace_words([replace(word,text=before)])
    window.original_words=(replace(word,text=preserved),)
    window.view.select([0]);settle()
    saved=FileViewState.capture(window)
    result=RegionResult(box(word),(replace(word,text=after),),frozenset({0}))
    application.clipboard().setText('synthetic difference sentinel')
    window.region_loaded(result);settle()
    dialog=window.region_dialog
    difference=dialog.comparisons[before]
    check(difference.changed>0 and difference.added>0 and difference.missing>0,'difference fixture displays changed added and missing graphemes')
    check(dialog.before_editor.toPlainText()==before and dialog.candidate_editor.toPlainText()==after,'color display leaves text unchanged')
    left=dialog.before_editor.extraSelections();right=dialog.candidate_editor.extraSelections()
    check(any(s.format.background().color().name()==COLORS['missing'][0] and s.format.fontStrikeOut() for s in left),
          'missing text is pink with strikeout in prior result')
    check(any(s.format.background().color().name()==COLORS['added'][0] for s in right),'added text is green in candidate')
    check(all(any(s.format.background().color().name()==COLORS['changed'][0] and s.format.fontUnderline() for s in side)
              for side in (left,right)),'replacement is yellow and underlined on both sides')
    check(not dialog.before_editor.document().isModified() and not dialog.candidate_editor.document().isModified(),
          'highlighting changes no document content or undo history')
    check(application.clipboard().text()=='synthetic difference sentinel','highlight display does not copy automatically')
    available=window.screen().availableGeometry()
    for width,name in [(600,'narrow'),(760,'wide')]:
        dialog.resize(min(width,available.width()-24),min(540,available.height()-40));settle()
        for widget in [dialog.legend,dialog.difference_summary,dialog.apply_button,dialog.cancel_button]:
            check(dialog.rect().contains(QRect(widget.mapTo(dialog,QPoint()),widget.size())),
                  f'difference {name} keeps legend summary and decision buttons visible: {widget.metaObject().className()}')
        check(dialog.before_editor.viewport().height()>=35 and dialog.candidate_editor.viewport().height()>=35,
              f'difference {name} leaves both text panes usable')
        dialog.grab().save(str(root/f'difference-{name}.png'))
    QTest.mouseClick(dialog.copy_candidate,Qt.MouseButton.LeftButton)
    wait(lambda:application.clipboard().text()==after)
    check(not application.clipboard().mimeData().hasHtml(),'candidate copy contains raw text without color markup')
    key='application/x-qt-windows-mime;value="CanUploadToCloudClipboard"'
    check(bytes(application.clipboard().mimeData().data(key))==b'\0\0\0\0','color copy retains clipboard cloud opt-out')
    dialog.before_tabs.setCurrentIndex(1);settle()
    check('처음 OCR' in dialog.difference_summary.text() and bool(dialog.original_editor.extraSelections()),
          'preserved tab highlights against its own original text')
    QTest.mouseClick(dialog.copy_original,Qt.MouseButton.LeftButton)
    wait(lambda:application.clipboard().text()==preserved)
    check(window.original_words==saved.original_words,'preserved color copy does not rewrite first OCR')
    QTest.keyClick(dialog.candidate_editor,Qt.Key.Key_C,Qt.KeyboardModifier.ControlModifier)
    wait(lambda:application.clipboard().text()==before)
    check(window.view.words[0].text==before,'dialog Ctrl+C remains prior-result copy even on preserved tab')
    dialog.before_tabs.setCurrentIndex(0);settle()
    check(len(dialog.comparisons)==2 and dialog.comparisons[before] is difference,'tab switch reuses comparison without OCR or reparsing')
    QTest.keyClick(dialog,Qt.Key.Key_Escape);settle()
    check(FileViewState.capture(window)==saved,'color comparison Escape preserves entire view and original')
    window.region_loaded(result);settle()
    QTest.mouseClick(window.region_dialog.apply_button,Qt.MouseButton.LeftButton);settle()
    check(window.view.words[0].text==after and window.original_words==saved.original_words,'color candidate explicit apply keeps original separately')
    QTest.keyClick(window.view,Qt.Key.Key_C,Qt.KeyboardModifier.ControlModifier)
    wait(lambda:application.clipboard().text()==after)
    check(window.preview.toPlainText()==after,'adopted Ctrl+C and preview contain no display markers')
    window.undo_region();settle()
    check(window.view.words[0].text==before and window.original_words==saved.original_words,'undo after color comparison restores raw prior result')
    check(window.worker.ocr is engine,'difference display reuses existing OCR engine')
