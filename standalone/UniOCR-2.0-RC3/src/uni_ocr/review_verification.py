"""Generated-document review-navigation checks for the frozen DPI verifier."""
import hashlib
from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtTest import QTest
from core import Word
from session_state import FileViewState


def review_checks(window, application, wait, check, root, settle):
    window.start(str(root/'scanned.pdf'),0)
    wait(lambda:not window.busy)
    check({'Hello','world','한국어'}.issubset(w.text for w in window.view.words),
          'P2 starts from actual Korean English OCR')
    engine=window.worker.ocr
    digest=hashlib.sha256((root/'scanned.pdf').read_bytes()).hexdigest()
    original=tuple(window.view.words)
    candidates={next(i for i,w in enumerate(original) if w.text==text) for text in ['Hello','world']}
    controlled=tuple(Word(w.text,w.polygon,w.line,w.order,.4 if i in candidates else .99)
                     for i,w in enumerate(original))
    # Scores are controlled so the UI test is stable; raw text and coordinates
    # come from local OCR. This is not a recognition-accuracy measurement.
    window.view.replace_words(controlled)
    safe=next(i for i,w in enumerate(controlled) if w.text=='한국어')
    window.view.select([safe])
    window.resize(600,420)
    settle()
    view=window.view
    view.zoom(1.7)
    transform=view.transform()
    application.clipboard().setText('synthetic review sentinel')
    for button in (window.review_previous,window.review_next):
        button.setFocus(Qt.FocusReason.TabFocusReason)
        settle()
        rect=QRect(button.mapTo(window.tool_panel.viewport(),QPoint()),button.size())
        check(window.tool_panel.viewport().rect().contains(rect),'P2 compact Tab reveals '+button.text())
    window.tool_panel.ensureWidgetVisible(window.review_next)
    QTest.mouseClick(window.review_next,Qt.MouseButton.LeftButton)
    settle()
    check(view.review_position==0 and window.review_position_label.text()=='1 / 2','P2 next starts at first review word')
    check(not window.review_previous.isEnabled() and window.review_next.isEnabled(),'P2 first boundary disables previous')
    first=view.review_indices[0]
    check(view.viewport().rect().contains(view.mapFromScene(view.polygons[first].boundingRect().center())),
          'P2 first review word is visible after status layout settles')
    check(view.review_highlight.polygon()==view.polygons[first] and view.review_highlight.pen().isCosmetic(),
          'P2 active highlight matches original word geometry')
    check(view.selected=={safe} and window.preview.toPlainText()=='한국어','P2 navigation keeps copy selection')
    check(application.clipboard().text()=='synthetic review sentinel','P2 navigation does not write clipboard')
    check(view.transform()==transform and tuple(view.words)==controlled,'P2 navigation preserves zoom text scores and geometry')
    QTest.mouseClick(window.review_next,Qt.MouseButton.LeftButton)
    settle()
    check(view.review_position==1 and not window.review_next.isEnabled(),'P2 last boundary stops without wrapping')
    check(view.viewport().rect().contains(view.mapFromScene(view.polygons[view.review_indices[1]].boundingRect().center())),
          'P2 next review word is visible')
    QTest.mouseClick(window.review_previous,Qt.MouseButton.LeftButton)
    settle()
    check(view.review_position==0,'P2 previous returns within current page')
    marker=view.review_highlight
    window.review_toggle.setChecked(False)
    check(not view.review_marks and view.review_highlight is marker,'P2 explicit review highlight survives passive marks toggle')
    window.review_toggle.setChecked(True)
    QTest.keyClick(window,Qt.Key.Key_C,Qt.KeyboardModifier.ControlModifier)
    wait(lambda:application.clipboard().text()=='한국어')
    check(view.selected=={safe},'P2 Ctrl+C still copies prior original selection')
    QTest.mouseDClick(view.viewport(),Qt.MouseButton.LeftButton,
                     pos=view.mapFromScene(view.polygons[first].boundingRect().center()))
    wait(lambda:application.clipboard().text()==controlled[first].text)
    check(tuple(view.words)==controlled and view.selected=={first},'P2 double click copies highlighted original word')
    snapshot=FileViewState.capture(window)
    window.grab().save(str(root/'review-navigation.png'))
    window.go(1)
    check(not window.review_next.isEnabled() and not window.review_previous.isEnabled(),'P2 navigation disabled during page OCR')
    wait(lambda:not window.busy)
    check(view.review_position is None,'P2 unvisited page has no stale review position')
    window.go(0)
    wait(lambda:not window.busy)
    restored=FileViewState.capture(window)
    check(restored.review_position==snapshot.review_position and view.review_highlight.polygon()==view.polygons[first],
          'P2 PDF page restores review position and highlight')
    check(restored.transform==snapshot.transform and restored.selected==snapshot.selected
          and (restored.horizontal,restored.vertical)==(snapshot.horizontal,snapshot.vertical),
          'P2 review restore preserves saved zoom scroll and copy selection')
    window.start(str(root/'sample.png'),0)
    wait(lambda:not window.busy)
    window.open_list_file(str(root/'scanned.pdf'))
    wait(lambda:not window.busy)
    check(window.path==str(root/'scanned.pdf') and view.review_position==snapshot.review_position,
          'P2 file round trip restores review position')
    check(window.worker.ocr is engine and hashlib.sha256((root/'scanned.pdf').read_bytes()).hexdigest()==digest,
          'P2 reuses OCR engine and leaves source document unchanged')
