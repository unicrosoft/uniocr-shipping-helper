"""Synthetic native partial-copy QA, available only through its explicit CLI flag."""
import faulthandler,hashlib,json,time
from pathlib import Path
from PySide6.QtCore import Qt,QTimer,QPoint
from PySide6.QtGui import QTextCursor,QContextMenuEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication,QMenu


def run(destination):
    from app import MainWindow
    from hotkey_settings import HotkeySettings
    from startup_verification import isolated_startup
    from smoke import create_fixtures
    root=Path(destination).resolve();root.mkdir(parents=True,exist_ok=False)
    trace=(root/'stacks.log').open('w')
    faulthandler.dump_traceback_later(40,exit=True,file=trace)
    def stage(name):(root/'stage.json').write_text(json.dumps({'stage':name,'synthetic_only':True}),encoding='utf-8')
    stage('create application')
    app=QApplication.instance() or QApplication([])
    stage('create window')
    window=MainWindow(HotkeySettings(root/'settings.ini'),enable_tray=False,startup_manager=isolated_startup())
    report={'passed':False,'synthetic_only':True,'checks':[]}
    def check(value,label):
        if not value:raise AssertionError(label)
        report['checks'].append(label)
        stage(label)
    def wait(predicate):
        deadline=time.monotonic()+90
        while time.monotonic()<deadline:
            app.processEvents()
            if predicate():return
            time.sleep(.01)
        raise TimeoutError('Synthetic preview QA timed out')
    def protected():
        mime=app.clipboard().mimeData()
        return all(bytes(mime.data(f'application/x-qt-windows-mime;value="{n}"'))==b'\0\0\0\0'
                   for n in ('CanUploadToCloudClipboard','CanIncludeInClipboardHistory')) and bytes(mime.data('application/x-qt-windows-mime;value="ExcludeClipboardContentFromMonitorProcessing"'))==b'\x01' and not mime.hasHtml()
    def seed():
        window.copy_text('synthetic prior clipboard');wait(lambda:app.clipboard().text()=='synthetic prior clipboard')
    def drag(start,end):
        editor=window.preview
        # Independent routes start without a prior range; otherwise QTest can
        # enter a native text drag loop instead of beginning a new selection.
        editor.setFocus()
        cursor=editor.textCursor();cursor.clearSelection();editor.setTextCursor(cursor)
        def point(n):
            cursor=QTextCursor(editor.document());cursor.setPosition(n)
            return editor.cursorRect(cursor).center()
        QTest.mousePress(editor.viewport(),Qt.MouseButton.LeftButton,pos=point(start))
        QTest.mouseMove(editor.viewport(),point(end),delay=40)
        QTest.mouseRelease(editor.viewport(),Qt.MouseButton.LeftButton,pos=point(end))
    try:
        create_fixtures(root/'fixtures');path=root/'fixtures/scanned.pdf';initial=hashlib.sha256(path.read_bytes()).hexdigest()
        stage('show window')
        window.show();window.raise_();window.activateWindow()
        stage('start synthetic OCR')
        window.start(str(path),0);wait(lambda:not window.busy)
        check('2.0 RC3' in window.windowTitle(),'standalone RC3 opens the existing OCR window')
        check(window.page_count==2 and any(w.text=='world' for w in window.view.words),'existing offline OCR recognizes a generated multi-page PDF')
        window.view.select(range(len(window.view.words)))
        before=tuple(window.view.words);full=window.view.selected_text();offset=full.index('world')
        check(window.preview.toPlainText()==full,'preview contains the selected unchanged OCR text')
        for route,word,part in (('keyboard','world','orl'),('button','Hello','ell'),('menu','123','12')):
            start=full.index(word)+word.index(part)
            seed();stage(route+': start new character selection');drag(start,start+len(part))
            check(window.preview.textCursor().selectedText()==part,route+': mouse drag selects characters inside one OCR word')
            if route=='keyboard':QTest.keyClick(window.preview,Qt.Key.Key_C,Qt.KeyboardModifier.ControlModifier)
            elif route=='button':QTest.mouseClick(window.copy_button,Qt.MouseButton.LeftButton)
            else:
                chosen=[]
                def choose():
                    menu=QApplication.activePopupWidget()
                    if isinstance(menu,QMenu):
                        action=next(a for a in menu.actions() if a.text()=='복사')
                        chosen.append(True);menu.setActiveAction(action);QTest.keyClick(menu,Qt.Key.Key_Return)
                timer=QTimer();timer.setSingleShot(True);timer.timeout.connect(choose);timer.start(80)
                point=window.preview.cursorRect().center()
                try:QApplication.sendEvent(window.preview.viewport(),QContextMenuEvent(QContextMenuEvent.Reason.Mouse,point,window.preview.viewport().mapToGlobal(point)))
                finally:timer.stop()
                check(bool(chosen),'native context menu copy action is reachable')
            wait(lambda:app.clipboard().text()==part)
            check(protected(),route+': partial copy uses the existing history/cloud opt-outs and plain text')
        check(tuple(window.view.words)==before and window.preview.toPlainText()==full,'partial copy never edits the OCR or preview contents')
        window.resize(720,500);app.processEvents();window.grab().save(str(root/'preview-720.png'))
        window.resize(1120,820);app.processEvents();window.grab().save(str(root/'preview-1120.png'))
        window.preview.setFocus();QTest.keyClick(window.preview,Qt.Key.Key_Delete)
        check(window.preview.isReadOnly() and window.preview.toPlainText()==full,'preview remains read-only')
        seed();window.view.setFocus();QTest.keyClick(window.view,Qt.Key.Key_C,Qt.KeyboardModifier.ControlModifier)
        wait(lambda:app.clipboard().text()==full)
        check(protected(),'image Ctrl+C still copies the full selected original text')
        seed();index=next(i for i,w in enumerate(window.view.words) if w.text=='world')
        point=window.view.mapFromScene(window.view.polygons[index].boundingRect().center())
        QTest.mouseDClick(window.view.viewport(),Qt.MouseButton.LeftButton,pos=point)
        wait(lambda:app.clipboard().text()=='world')
        check(protected(),'image double-click still copies the whole original OCR word')
        check(not window.preview.textCursor().hasSelection(),'a new image selection clears the old preview range')
        window.start(str(path),1);wait(lambda:not window.busy)
        check(not window.preview.toPlainText(),'page changes clear old preview text and its range')
        check(hashlib.sha256(path.read_bytes()).hexdigest()==initial,'original synthetic PDF bytes remain unchanged')
        report['screen_ratio']=window.devicePixelRatioF();report['passed']=True
    except Exception as exc:report['error']=str(exc)
    finally:
        window.request_exit();wait(lambda:not window.thread.isRunning());app.processEvents()
        faulthandler.cancel_dump_traceback_later();trace.close()
        (root/'preview-copy-verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    return 0 if report['passed'] else 1
