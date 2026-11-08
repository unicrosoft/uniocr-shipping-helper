"""Opt-in synthetic native QA; watchdog stacks never contain customer documents."""
import faulthandler,json,gc
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication,QDialog,QWidget
from request_review import RecognitionDialog,EvidencePane
from request_document import SourceInput,PageOverride
from request_verification import window_for,close,wait
from core import selection_text


def run(destination):
    root=Path(destination).resolve();root.mkdir(parents=True,exist_ok=False)
    app=QApplication.instance() or QApplication([]);window=None
    report={'passed':False,'synthetic_only':True,'checks':[]}
    def check(value,label):
        if not value:raise AssertionError(label)
        report['checks'].append(label)
    trace=(root/'stacks.log').open('w')
    faulthandler.dump_traceback_later(40,repeat=True,file=trace,exit=True)
    try:
        window=window_for(root);window.show();app.processEvents()
        image=Image.new('RGB',(1000,400),'white')
        ImageDraw.Draw(image).text((50,60),'합성 OCR 반복 검사',font=ImageFont.truetype('C:/Windows/Fonts/malgun.ttf',40),fill='black')
        cached=SourceInput(image=image,overrides={0:PageOverride(image,0,(),())})
        for timing in ('before','during'):
            for outcome in ('success','error','cancel'):
                class DuringShow(RecognitionDialog):
                    def showEvent(self,event):
                        super().showEvent(event)
                        wait(app,lambda:not self.running)
                        if outcome=='cancel':self.cancel()
                cls=DuringShow if timing=='during' else RecognitionDialog
                inputs=(SourceInput(path=str(root/'absent.png')),) if outcome=='error' else (cached,)
                dialog=cls(inputs,window)
                try:
                    if timing=='before':
                        wait(app,lambda:not dialog.running)
                        if outcome=='cancel':dialog.cancel()
                    expected=QDialog.DialogCode.Accepted if outcome=='success' else QDialog.DialogCode.Rejected
                    check(dialog.exec()==expected,f'{timing}: {outcome} returns the correct completed result')
                    check(not dialog.thread.isRunning() and not dialog.isVisible(),f'{timing}: {outcome} leaves no waiting worker or window')
                finally:dialog.deleteLater();app.processEvents()
        for index in range(3):
            window.import_requests((SourceInput(image=image,name='synthetic.png'),))
            check(len(window.store.list())==index+1,f'real local OCR intake {index+1} returns and persists one case')
            evidence=window.store.request_evidence(window.workspace.current.id)['packet']
            pane=EvidencePane(evidence,window)
            row=next(pane.layout().itemAt(i).layout() for i in range(pane.layout().count())
                     if pane.layout().itemAt(i).layout() is not None
                     and pane.layout().itemAt(i).layout().indexOf(pane.mode)>=0)
            check(not any(isinstance(ref,QWidget) for ref in gc.get_referents(row)),
                  f'review toolbar {index+1} has no temporary widget reference map')
            check(row.parentWidget() is pane and row.count()==4,
                  f'review toolbar {index+1} retains its existing owner and four controls')
            # Leave deletion queued when the next real OCR worker starts, as in
            # the 3.34 failure. No delay, GC-policy change or eager cleanup.
            pane.deleteLater()
        current=window.workspace.current
        archive=window.store.request_evidence(current.id)
        text=selection_text(archive['packet'].sources[0].pages[0].words)
        check(text=='합성 OCR 반복 검사','existing engine retains exact synthetic original text')
        window.copy_text(text)
        check(app.clipboard().text()==text,'original text still copies through the existing clipboard path')
        before=window.store.path.read_bytes()
        dialog=RecognitionDialog((SourceInput(image=image),),window)
        QTimer.singleShot(0,dialog.cancel)
        try:
            check(dialog.exec()==QDialog.DialogCode.Rejected,'normal in-flight cancellation still rejects')
            check(window.store.path.read_bytes()==before,'cancel does not change the isolated database')
        finally:dialog.deleteLater();app.processEvents()
        check(QApplication.activeModalWidget() is None,'no completed dialog blocks later requests')
        report['screen_ratio']=window.devicePixelRatioF();report['passed']=True
    except Exception as exc:report['error']=str(exc)
    finally:
        if window is not None:close(app,window)
        faulthandler.cancel_dump_traceback_later();trace.close()
        (root/'ocr-liveness-verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    return 0 if report['passed'] else 1
