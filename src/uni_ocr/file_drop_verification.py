"""Opt-in file-drop regression using synthetic documents and Qt event delivery."""
import hashlib
import shutil
from PySide6.QtCore import Qt, QMimeData, QUrl, QPointF
from PySide6.QtGui import QDragEnterEvent, QDragMoveEvent, QDropEvent, QDragLeaveEvent
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
from core import Word


def send_document_drop(target, paths):
    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(str(path)) for path in paths])
    point = QPointF(10, 10)
    args = (point, Qt.DropAction.CopyAction | Qt.DropAction.MoveAction, mime,
            Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
    enter, move, drop = QDragEnterEvent(*args), QDragMoveEvent(*args), QDropEvent(*args)
    for event in (enter, move, drop):
        QApplication.sendEvent(target, event)
    return enter, move, drop


def file_drop_checks(window, application, wait, check, root):
    window.reopen_window()
    application.processEvents()
    named = root / '한글 문서 #1.PNG'
    shutil.copyfile(root / 'sample.png', named)
    files = [named, root / 'sample.jpg', root / 'scanned.pdf']
    before = {p: hashlib.sha256(p.read_bytes()).digest() for p in files}
    engine = window.worker.ocr
    for path, target in zip(files, [window.view.viewport(), window.preview.viewport(), window.open_button]):
        events = send_document_drop(target, [path])
        check(all(e.isAccepted() for e in events) and events[-1].dropAction() == Qt.DropAction.CopyAction,
              path.suffix + ' drop propagates from child surface with read-only copy action')
        wait(lambda: not window.busy and window.path == str(path))
        check(all(t in [w.text for w in window.view.words] for t in ['한국어','Hello','world','123']),
              path.suffix + ' drop invokes Korean English OCR')
    check(window.page_count == 2 and window.current_page == 0, 'dropped multipage PDF starts on page one')
    window.go(1)
    wait(lambda: not window.busy)
    check(any(w.text == 'Second' for w in window.view.words), 'dropped PDF supports page navigation')
    window.go(0)
    wait(lambda: not window.busy)
    view = window.view
    hello = next(i for i,w in enumerate(view.words) if w.text == 'Hello')
    QTest.mouseDClick(view.viewport(), Qt.MouseButton.LeftButton,
                     pos=view.mapFromScene(view.polygons[hello].boundingRect().center()))
    wait(lambda: application.clipboard().text() == 'Hello')
    check('복사했습니다' in window.status.text(), 'dropped document double-click copies original with notice')
    indices = [i for i,w in enumerate(view.words) if w.text in {'Hello','world','123'}]
    rect = view.polygons[indices[0]].boundingRect().united(view.polygons[indices[-1]].boundingRect()).adjusted(-3,-3,3,3)
    QTest.mousePress(view.viewport(), Qt.MouseButton.LeftButton, pos=view.mapFromScene(rect.topLeft()))
    QTest.mouseMove(view.viewport(), view.mapFromScene(rect.bottomRight()), delay=30)
    QTest.mouseRelease(view.viewport(), Qt.MouseButton.LeftButton, pos=view.mapFromScene(rect.bottomRight()))
    QTest.keyClick(view, Qt.Key.Key_C, Qt.KeyboardModifier.ControlModifier)
    wait(lambda: application.clipboard().text() == 'Hello world 123')
    check(view.selected_text() == 'Hello world 123', 'dropped document supports drag selection and original Ctrl+C')
    window.grab().save(str(root / 'file-drop.png'))
    view.replace_words([Word('12s4', ((10,10),(100,10),(100,60),(10,60)), 0, 0, .95)])
    view.select([0])
    window.set_numeric_compare_mode(True)
    window.start_region((0,0,110,70))
    check(window.numeric_original.toPlainText() == '12s4' and window.numeric_corrected.toPlainText() == '1254',
          'dropped file numeric comparison preserves original and candidate')
    QTest.mouseClick(window.numeric_copy_corrected, Qt.MouseButton.LeftButton)
    wait(lambda: application.clipboard().text() == '1254')
    QTest.keyClick(window.numeric_dialog, Qt.Key.Key_C, Qt.KeyboardModifier.ControlModifier)
    wait(lambda: application.clipboard().text() == '12s4')
    check(view.words[0].text == '12s4', 'dropped file candidate copy and Ctrl+C keep raw OCR untouched')
    events = send_document_drop(view.viewport(), [named])
    check(not events[0].isAccepted() and window.numeric_dialog is not None, 'file drop cannot replace numeric comparison in progress')
    window.numeric_dialog.reject()
    application.processEvents()
    view.zoom(1.2)
    state = (window.path, window.current_page, window.worker.document, tuple(view.words), set(view.selected), view.transform())
    events = send_document_drop(view.viewport(), [files[0], root / 'unsupported.txt'])
    check(not events[0].isAccepted(), 'mixed unsupported file drop is rejected without partially changing the list')
    broken = root / 'drop-broken.pdf'
    broken.write_bytes(b'controlled invalid PDF')
    check(send_document_drop(view.viewport(), [broken])[-1].isAccepted(), 'supported extension enters existing document validation')
    wait(lambda: not window.busy)
    check(state == (window.path, window.current_page, window.worker.document, tuple(view.words), set(view.selected), view.transform()),
          'failed file drop keeps prior PDF page OCR selection zoom and document')
    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(str(named))])
    enter = QDragEnterEvent(QPointF(10,10), Qt.DropAction.CopyAction, mime, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
    QApplication.sendEvent(view.viewport(), enter)
    QApplication.sendEvent(view.viewport(), QDragLeaveEvent())
    check(not window.busy and window.path == state[0], 'leaving drag without drop does not open a document')
    check(window.worker.ocr is engine, 'file drop reuses existing OCR engine without new models')
    check(all(hashlib.sha256(p.read_bytes()).digest() == digest for p,digest in before.items()),
          'all dropped source documents remain byte-identical')
