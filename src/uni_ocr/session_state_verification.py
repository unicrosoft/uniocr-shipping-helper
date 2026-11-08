"""Opt-in verification of file-scoped RAM restoration using generated pages."""
import hashlib
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from core import Word
from document_list import path_key


def session_state_checks(window, application, wait, check, root):
    panel,view=window.documents,window.view
    a,b=root/'scanned.pdf',root/'sample.png'
    original_hashes={p:hashlib.sha256(p.read_bytes()).digest() for p in [a,b]}
    panel.add_paths([str(a),str(b)])
    window.start(str(a),1)
    wait(lambda:not window.busy)
    view.select([0,1])
    view.zoom(2)
    view.horizontalScrollBar().setValue(70)
    view.verticalScrollBar().setValue(30)
    document=window.worker.document
    words=tuple(view.words)
    selected=set(view.selected)
    transform=view.transform()
    bars=(view.horizontalScrollBar().value(),view.verticalScrollBar().value())
    source=window.worker.source_image
    page_image=window.worker.page_image
    engine=window.worker.ocr
    class Count:
        calls=0
        def recognize(self,image,enhance=False):
            self.calls+=1
            return engine.recognize(image,enhance=enhance)
    counter=Count()
    window.worker.ocr=counter
    def choose(path):
        item=panel.items[path_key(str(path))]
        panel.list.scrollToItem(item)
        QTest.mouseClick(panel.list.viewport(),Qt.MouseButton.LeftButton,pos=panel.list.visualItemRect(item).center())
        wait(lambda:not window.busy and window.path==str(path))
    try:
        choose(b)
        check(path_key(str(a)) in window.worker.sessions and document.pdf is not None,'leaving a file retains its existing document and last-page pixels in memory')
        check(path_key(str(a)) in window.file_states,'leaving a file records its last OCR and GUI state in memory')
        calls=counter.calls
        choose(a)
        check(counter.calls==calls,'returning to queued PDF restores without another OCR call')
        check(window.current_page==1 and window.page_spin.value()==2 and window.page_count==2,'returning to PDF restores last page and page controls')
        check(tuple(view.words)==words and set(view.selected)==selected,'returning to PDF restores OCR text and selected words')
        check(view.transform()==transform and bars==(view.horizontalScrollBar().value(),view.verticalScrollBar().value()),'returning to PDF restores zoom and scroll position')
        check(window.worker.document is document and window.worker.source_image is source and window.worker.page_image is page_image,'restoration keeps the exact matching document and image pixels')
        check(window.preview.toPlainText()==view.selected_text() and window.copy_button.isEnabled(),'restored selection updates preview and copy controls')
        check('메모리 결과 복원' in window.status.text(),'file restoration is identified in the user status')
        window.copy_selection()
        wait(lambda:application.clipboard().text()==view.selected_text())
        check(application.clipboard().text()==view.selected_text(),'restored selection copies original OCR text')
        # A second round trip must save the most recent selection and zoom.
        view.select([0])
        view.zoom(1.2)
        transform=view.transform()
        choose(b)
        choose(a)
        check(view.selected=={0} and view.transform()==transform,'repeated switches keep the latest changes rather than the first snapshot')
        window.grab().save(str(root/'session-restored.png'))
        # Exercise numerical comparison on a controlled original word after restore.
        view.replace_words([Word('12s4',((10,10),(90,10),(90,60),(10,60)),0,0,.95)])
        view.select([0])
        choose(b)
        choose(a)
        window.set_numeric_compare_mode(True)
        window.start_region((0,0,100,70))
        check(window.numeric_original.toPlainText()=='12s4' and window.numeric_corrected.toPlainText()=='1254','restored OCR retains numeric original and separate correction candidate')
        QTest.mouseClick(window.numeric_copy_corrected,Qt.MouseButton.LeftButton)
        wait(lambda:application.clipboard().text()=='1254')
        QTest.keyClick(window.numeric_dialog,Qt.Key.Key_C,Qt.KeyboardModifier.ControlModifier)
        wait(lambda:application.clipboard().text()=='12s4')
        check(view.words[0].text=='12s4','numeric candidate copy and Ctrl+C do not mutate restored original words')
        window.numeric_dialog.reject()
        application.processEvents()
        # Explicit reopen follows the existing fresh-file path.
        calls=counter.calls
        window.start(str(a),0)
        wait(lambda:not window.busy)
        check(counter.calls==calls+1 and window.current_page==0 and any(w.text=='Hello' for w in view.words),'explicit file open refreshes instead of reusing old OCR')
        choose(b)
        cached=window.worker.sessions[path_key(str(a))].document
        panel.list.setCurrentItem(panel.items[path_key(str(a))])
        QTest.mouseClick(panel.remove_button,Qt.MouseButton.LeftButton)
        wait(lambda:path_key(str(a)) not in window.worker.sessions and cached.pdf is None)
        check(path_key(str(a)) not in window.file_states,'removing list entry clears its inactive OCR and view cache')
        current=(window.path,window.worker.document,tuple(view.words),set(view.selected),view.transform())
        QTest.mouseClick(panel.clear_button,Qt.MouseButton.LeftButton)
        wait(lambda:not window.worker.sessions)
        check(not window.file_states and current==(window.path,window.worker.document,tuple(view.words),set(view.selected),view.transform()),'clearing session cache keeps currently displayed work intact')
        check(all(hashlib.sha256(p.read_bytes()).digest()==h for p,h in original_hashes.items()),'in-memory restoration and cleanup leave original PDF and image files byte-identical')
    finally:
        window.worker.ocr=engine
