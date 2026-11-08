"""Session file-list UI verification on synthetic documents only."""
import hashlib
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from core import Word
from document_list import path_key
from file_drop_verification import send_document_drop


def document_list_checks(window, application, wait, check, root):
    panel = window.documents
    view = window.view
    files = [root / 'sample.png', root / 'sample.jpg', root / 'scanned.pdf']
    before = {p:hashlib.sha256(p.read_bytes()).digest() for p in files}
    panel.clear()
    application.processEvents()
    state = (window.path, window.current_page, window.worker.document, tuple(view.words), set(view.selected), view.transform())
    engine = window.worker.ocr
    events = send_document_drop(view.viewport(), files)
    application.processEvents()
    check(all(e.isAccepted() for e in events), 'multi-file drag enter move and drop are accepted as copy')
    check(panel.paths() == [str(p) for p in files], 'PDF and images populate a session list in received order')
    check(not window.busy and state == (window.path, window.current_page, window.worker.document, tuple(view.words), set(view.selected), view.transform()),
          'adding multiple files keeps current document OCR selection zoom and page')
    send_document_drop(panel.list.viewport(), files)
    application.processEvents()
    check(len(panel.items) == 3 and not window.busy, 'dropping onto file list appends without duplicates or automatic OCR')

    def choose(path, keyboard=False):
        item = panel.items[path_key(str(path))]
        panel.list.scrollToItem(item)
        if keyboard:
            panel.list.setCurrentItem(item)
            panel.list.setFocus()
            QTest.keyClick(panel.list, Qt.Key.Key_Return)
        else:
            QTest.mouseClick(panel.list.viewport(), Qt.MouseButton.LeftButton,
                             pos=panel.list.visualItemRect(item).center())

    choose(files[0])
    wait(lambda: not window.busy and window.path == str(files[0]))
    check(any(w.text == '한국어' for w in view.words) and any(w.text == 'Hello' for w in view.words),
          'clicking queued PNG invokes Korean English OCR')
    check(panel.items[path_key(str(files[0]))].font().bold(), 'current open file is marked in the list')
    hello = next(i for i,w in enumerate(view.words) if w.text == 'Hello')
    QTest.mouseDClick(view.viewport(), Qt.MouseButton.LeftButton,
                     pos=view.mapFromScene(view.polygons[hello].boundingRect().center()))
    wait(lambda: application.clipboard().text() == 'Hello')
    check('복사했습니다' in window.status.text(), 'queued image retains double-click original copy and notice')
    indices = [i for i,w in enumerate(view.words) if w.text in {'Hello','world','123'}]
    rect = view.polygons[indices[0]].boundingRect().united(view.polygons[indices[-1]].boundingRect()).adjusted(-3,-3,3,3)
    QTest.mousePress(view.viewport(), Qt.MouseButton.LeftButton, pos=view.mapFromScene(rect.topLeft()))
    QTest.mouseMove(view.viewport(), view.mapFromScene(rect.bottomRight()), delay=30)
    QTest.mouseRelease(view.viewport(), Qt.MouseButton.LeftButton, pos=view.mapFromScene(rect.bottomRight()))
    panel.list.setFocus()
    QTest.keyClick(panel.list, Qt.Key.Key_C, Qt.KeyboardModifier.ControlModifier)
    wait(lambda: application.clipboard().text() == 'Hello world 123')
    check(view.selected_text() == 'Hello world 123', 'file-list focus retains selected OCR text Ctrl+C copy')
    window.grab().save(str(root / 'document-list.png'))
    view.replace_words([Word('12s4', ((10,10),(100,10),(100,60),(10,60)),0,0,.95)])
    window.set_numeric_compare_mode(True)
    window.start_region((0,0,110,70))
    check(window.numeric_original.toPlainText() == '12s4' and window.numeric_corrected.toPlainText() == '1254',
          'queued file retains numeric original-versus-candidate comparison')
    check(not panel.isEnabled(), 'file list is disabled while numeric comparison is open')
    QTest.mouseClick(window.numeric_copy_corrected, Qt.MouseButton.LeftButton)
    wait(lambda: application.clipboard().text() == '1254')
    QTest.keyClick(window.numeric_dialog, Qt.Key.Key_C, Qt.KeyboardModifier.ControlModifier)
    wait(lambda: application.clipboard().text() == '12s4')
    check(view.words[0].text == '12s4', 'numeric candidate copy and original Ctrl+C never mutate queued OCR text')
    window.numeric_dialog.reject()
    application.processEvents()
    choose(files[1], keyboard=True)
    wait(lambda: not window.busy and window.path == str(files[1]))
    check(any(w.text == 'Hello' for w in view.words), 'Enter opens queued JPEG with existing OCR engine')
    choose(files[2])
    wait(lambda: not window.busy and window.path == str(files[2]))
    check(window.current_page == 0 and window.page_count == 2, 'queued PDF opens at first page with page count')
    window.go(1)
    wait(lambda: not window.busy)
    check(any(w.text == 'Second' for w in view.words), 'queued PDF page navigation retains ordinary OCR flow')
    view.select([0])
    view.zoom(1.2)
    state = (window.path, window.current_page, window.worker.document, tuple(view.words), set(view.selected), view.transform())
    choose(files[2])
    application.processEvents()
    check(not window.busy and state == (window.path, window.current_page, window.worker.document, tuple(view.words), set(view.selected), view.transform()),
          'clicking already-open file preserves PDF page OCR selection and zoom')
    broken = root / 'drop-broken.pdf'
    send_document_drop(view.viewport(), [broken, files[0]])
    application.processEvents()
    choose(broken)
    wait(lambda: not window.busy)
    check(state == (window.path, window.current_page, window.worker.document, tuple(view.words), set(view.selected), view.transform()),
          'failed queued file leaves previous PDF page and complete OCR work intact')
    check(path_key(str(broken)) in panel.items and panel.isEnabled(), 'failed entry remains available to retry or remove')
    panel.list.setCurrentItem(panel.items[path_key(str(broken))])
    QTest.mouseClick(panel.remove_button, Qt.MouseButton.LeftButton)
    application.processEvents()
    check(path_key(str(broken)) not in panel.items and len(panel.items) == 3, 'remove deletes only selected list entry without opening its neighbour')
    QTest.mouseClick(panel.clear_button, Qt.MouseButton.LeftButton)
    application.processEvents()
    check(not panel.items and not panel.isVisible(), 'clear empties and hides only the file list')
    check(state == (window.path, window.current_page, window.worker.document, tuple(view.words), set(view.selected), view.transform()),
          'clearing the list keeps current document OCR selection zoom and page')
    check(window.worker.ocr is engine, 'list selection reuses existing local OCR engine')
    check(all(hashlib.sha256(p.read_bytes()).digest() == h for p,h in before.items()), 'list add open remove and clear preserve all source file hashes')
