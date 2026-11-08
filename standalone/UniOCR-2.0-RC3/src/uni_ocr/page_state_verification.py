"""Generated-document QA for PDF page and file restoration in RAM."""
import hashlib
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from core import Word
from region import RegionResult
from session_state import FileViewState
from document_list import path_key


def page_state_checks(window,application,wait,check,root):
    pdf,png=root/'scanned.pdf',root/'sample.png'
    before=hashlib.sha256(pdf.read_bytes()).digest()
    window.start(str(pdf),0)
    wait(lambda:not window.busy)
    window.documents.add_paths([str(png)])
    view=window.view
    document=window.worker.document
    engine=window.worker.ocr
    class Count:
        calls=0
        def recognize(self,image,enhance=False):
            self.calls+=1
            return engine.recognize(image,enhance=enhance)
    counter=Count();window.worker.ocr=counter
    render=document.render
    rendered=[]
    def record(index):
        rendered.append(index)
        return render(index)
    document.render=record
    def go(index):
        window.go(index)
        wait(lambda:not window.busy and window.current_page==index)
    def choose(path):
        listing=window.documents.list
        item=window.documents.items[path_key(str(path))]
        listing.scrollToItem(item)
        QTest.mouseClick(listing.viewport(),Qt.MouseButton.LeftButton,pos=listing.visualItemRect(item).center())
        wait(lambda:not window.busy and window.path==str(path))
    def state():
        saved=FileViewState.capture(window)
        return (saved.words,set(saved.selected),saved.transform,saved.horizontal,saved.vertical,
                saved.rotation,saved.enhanced,saved.undo,saved.orientations,
                window.worker.source_image,window.worker.page_image)
    try:
        indices=[i for i,w in enumerate(view.words) if w.text in {'Hello','world','123'}]
        view.select(indices);view.zoom(2)
        view.horizontalScrollBar().setValue(70);view.verticalScrollBar().setValue(30)
        application.processEvents();first=state()
        go(1)
        check(counter.calls==1 and rendered==[1],'first PDF page visit renders and recognizes only that page')
        check(not view.selected and not window.preview.toPlainText(),'unvisited page starts with its own empty selection')
        window.rotate_current();wait(lambda:not window.busy)
        baseline=tuple(view.words)
        word=Word('12s4',((10,10),(110,10),(110,60),(10,60)),0,0,.95)
        window.region_loaded(RegionResult((0,0,120,70),(word,),frozenset(range(len(baseline)))))
        window.region_dialog.accept();application.processEvents()
        view.zoom(1.7);view.verticalScrollBar().setValue(70)
        application.processEvents();second=state()
        calls=counter.calls
        go(0)
        check(counter.calls==calls and rendered==[1],'returning to PDF page performs neither render nor OCR')
        check(state()==first,'PDF first-page OCR zoom scroll selection and orientation restore exactly')
        check(window.current_page==0 and window.page_spin.value()==1 and window.rotation_label.text()=='0°','restored page controls show first page and original rotation')
        check(window.page_rotations=={0:0,1:1},'per-page restore does not roll back another page rotation metadata')
        QTest.keyClick(view,Qt.Key.Key_C,Qt.KeyboardModifier.ControlModifier)
        wait(lambda:application.clipboard().text()=='Hello world 123')
        check(view.selected_text()=='Hello world 123','restored multiword selection retains original Ctrl+C copy')
        hello=next(i for i,w in enumerate(view.words) if w.text=='Hello')
        QTest.mouseDClick(view.viewport(),Qt.MouseButton.LeftButton,pos=view.mapFromScene(view.polygons[hello].boundingRect().center()))
        wait(lambda:application.clipboard().text()=='Hello')
        check('복사했습니다' in window.status.text(),'restored page word double-click copies original with notice')
        window.grab().save(str(root/'page-restored.png'))
        go(1)
        check(state()==second and window.rotation==1 and window.undo_button.isEnabled(),'second page restores its independent rotation region result undo and view')
        window.set_numeric_compare_mode(True);window.start_region((0,0,120,70))
        check(window.numeric_original.toPlainText()=='12s4' and window.numeric_corrected.toPlainText()=='1254','page restoration preserves numeric original and separate correction candidate')
        QTest.mouseClick(window.numeric_copy_corrected,Qt.MouseButton.LeftButton)
        wait(lambda:application.clipboard().text()=='1254')
        QTest.keyClick(window.numeric_dialog,Qt.Key.Key_C,Qt.KeyboardModifier.ControlModifier)
        wait(lambda:application.clipboard().text()=='12s4')
        check(view.words[0].text=='12s4','copying numeric candidate never changes restored page raw OCR')
        window.numeric_dialog.reject();application.processEvents()
        QTest.mouseClick(window.undo_button,Qt.MouseButton.LeftButton)
        check(tuple(view.words)==baseline,'restored region undo still applies to the correct page')
        go(0);go(1)
        check(tuple(view.words)==baseline and not window.undo_button.isEnabled(),'repeated page switches retain latest edits instead of an older snapshot')
        choose(png);calls=counter.calls
        choose(pdf)
        check(window.current_page==1 and window.rotation==1,'file round trip restores last PDF page and its rotation')
        go(0)
        check(counter.calls==calls and view.selected_text()=='Hello','file round trip also retains the other PDF page cache and latest selection')
        calls=counter.calls
        QTest.mouseClick(window.retry,Qt.MouseButton.LeftButton)
        wait(lambda:not window.busy)
        check(counter.calls==calls+1 and any(w.text=='Hello' for w in view.words),'explicit retry re-recognizes the current page')
        go(1)
        check(counter.calls==calls+1 and tuple(view.words)==baseline,'retry does not invalidate another page result')
        current=state()
        window.documents.clear()
        wait(lambda:not window.worker.pages and not window.worker.sessions)
        check(not window.page_states and not window.file_states and state()==current,'list clear releases page caches while preserving current page work')
        check(hashlib.sha256(pdf.read_bytes()).digest()==before,'PDF page caching and cleanup never modify the source PDF')
    finally:
        window.worker.ocr=engine
        document.render=render
