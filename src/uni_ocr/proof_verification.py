"""Opt-in native supporting-documents QA. Generated files, isolated DB and fresh process."""
from dataclasses import asdict
import hashlib,json,subprocess,sys
from pathlib import Path
from PIL import Image
from PySide6.QtCore import Qt,QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication,QFileDialog,QMessageBox
from request_verification import window_for,wait,close
from editor_verification import settle
from shipping_store import Shipment
import proof_storage as proof
from proof_files import load as load_file


def run(destination):
    root=Path(destination).resolve();root.mkdir(parents=True,exist_ok=False)
    app=QApplication.instance() or QApplication([]);window=None
    report={'passed':False,'synthetic_only':True,'production_db_opened':False,'checks':[]}
    def check(value,label):
        if not value:raise AssertionError(label)
        report['checks'].append(label)
    def task(r,title):return next(t for t in r.tasks if t.title==title)
    try:
        window=window_for(root);window.show();settle(app);s=window.store;w=window.workspace
        day=w.day.date().toString('yyyy-MM-dd')
        r=s.save(Shipment(customer='합성 증빙 출고',shipping_company='jiwoo',request_date=day,special='원문 보존 문구'))
        other=s.save(Shipment(customer='보존할 다른 합성 출고',shipping_company='hyundai',memo='기존 메모'))
        other_before=asdict(other);w.focus_registered(r);settle(app)
        png=root/'synthetic-slip.png';jpg=root/'synthetic-statement.jpg';pdf=root/'synthetic-receipt.pdf';bad=root/'synthetic-bad.png'
        a=Image.new('RGB',(900,650),'white');b=Image.new('RGB',(900,650),'lightblue')
        a.save(png);b.save(jpg);a.save(pdf,save_all=True,append_images=[b]);bad.write_bytes(b'not a picture')
        originals={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in (png,jpg,pdf,bad)}
        check(window.worker.ocr is None,'proof management starts without initializing OCR')
        check(proof.context(s,r)['pallet']=='unknown','pallet shipment starts unconfirmed and is never inferred')
        check(all(w.detail.proof_buttons[t.id].isVisible() for t in r.tasks if t.title in ('영수증 처리','전표 마감')),'receipt and slip have visible evidence actions in their existing rows')
        def drive(action,fill):
            errors=[];handled=[];timer=QTimer();timer.setInterval(10);watchdog=QTimer();watchdog.setSingleShot(True)
            def tick():
                d=w.proof_dialog
                if d is None or not d.isVisible():return
                timer.stop();handled.append(True)
                try:fill(d)
                except Exception as exc:errors.append(exc)
                finally:d.done(0)
            def expired():
                errors.append(AssertionError('proof form timed out'))
                if w.proof_dialog is not None:w.proof_dialog.done(0)
            timer.timeout.connect(tick);watchdog.timeout.connect(expired);timer.start();watchdog.start(30000)
            try:action()
            finally:timer.stop();watchdog.stop()
            if errors:raise errors[0]
            check(bool(handled),'native row action opens the matching proof form')
        def pick(d,paths):
            original=QFileDialog.getOpenFileNames;QFileDialog.getOpenFileNames=staticmethod(lambda *a,**k:([str(p) for p in paths],''))
            try:QTest.mouseClick(d.add_button,Qt.MouseButton.LeftButton)
            finally:QFileDialog.getOpenFileNames=original
        def answer_delete():
            box=app.activeModalWidget()
            if isinstance(box,QMessageBox):
                for btn in box.buttons():
                    if box.buttonRole(btn)==QMessageBox.ButtonRole.AcceptRole:btn.click();return
        receipt_id=task(r,'영수증 처리').id;slip_id=task(r,'전표 마감').id;ids={}
        def receipt(d):
            check(d.category=='receipt','receipt checkbox asks for receipt-family evidence')
            d.complete_button.click();check('첨부' in d.error.text() and task(s.get(r.id),'영수증 처리').state=='pending','completion is blocked before evidence exists')
            pick(d,[]);check(not proof.listing(s,r.id),'cancelled file choice changes no data')
            pick(d,[bad]);check(not proof.listing(s,r.id) and d.error.text(),'malformed image is rejected without a partial attachment')
            pick(d,[pdf]);rows=proof.listing(s,r.id);ids['receipt']=rows[0]['id']
            check(len(rows)==1 and proof.load(s,r.id,ids['receipt']).data==pdf.read_bytes(),'two-page PDF is stored byte-for-byte as an owned original')
            check(task(s.get(r.id),'영수증 처리').state=='pending','attachment alone never completes the task')
            pick(d,[pdf]);check(len(proof.listing(s,r.id))==1 and '이미' in d.error.text(),'duplicate attachment is rejected without replacing the saved original')
            errors=[];seen=[];timer=QTimer();timer.setInterval(10)
            def viewer():
                v=d.viewer
                if v is None or not v.isVisible():return
                timer.stop();seen.append(True)
                try:
                    check(v.page.maximum()==2,'internal proof viewer exposes both PDF pages')
                    v.page.setValue(2);settle(app);check(not v.error.text() and bool(v.view.scene().items()),'second PDF page renders without an external program')
                    before=v.view.transform().m11();v.view.zoom(1.25);check(v.view.transform().m11()>before,'proof viewer zoom works independently of OCR')
                    v.screen().grabWindow(int(v.winId())).save(str(root/'proof-viewer.png'))
                except Exception as exc:errors.append(exc)
                finally:v.reject()
            timer.timeout.connect(viewer);timer.start()
            try:d.open_button.click()
            finally:timer.stop()
            if errors:raise errors[0]
            check(bool(seen),'native original proof viewer opens')
            target=root/'exported-receipt.pdf';original=QFileDialog.getSaveFileName
            QFileDialog.getSaveFileName=staticmethod(lambda *a,**k:(str(target),''))
            try:
                d.export_button.click();check(target.read_bytes()==pdf.read_bytes(),'export preserves every original PDF byte')
                d.export_button.click();check('덮어쓰지' in d.error.text() and target.read_bytes()==pdf.read_bytes(),'export refuses to overwrite an existing file')
            finally:QFileDialog.getSaveFileName=original
            for width in (640,950):
                area=d.screen().availableGeometry();d.resize(min(width,area.width()-24),min(600,area.height()-48));settle(app)
                check(d.width()<=area.width() and d.height()<=area.height(),'proof dialog fits available screen '+str(width))
                check(d.rect().contains(d.complete_button.mapTo(d,d.complete_button.rect().center())),'proof completion button stays inside resized dialog')
            d.grab().save(str(root/'receipt.png'));d.complete_button.click()
        w.detail.ensureWidgetVisible(w.detail.task_toggles[receipt_id]);settle(app)
        drive(lambda:QTest.mouseClick(w.detail.task_toggles[receipt_id],Qt.MouseButton.LeftButton),receipt)
        completed=task(s.get(r.id),'영수증 처리').completed_at
        check(bool(completed) and task(s.get(r.id),'영수증 처리').state=='done','explicit evidence confirmation completes and timestamps the receipt task')
        def protected_delete(d):
            QTimer.singleShot(20,answer_delete);d.remove_button.click()
            check('마지막' in d.error.text() and len(proof.listing(s,r.id))==1,'last required document cannot disappear while its task is complete')
        drive(lambda:w.detail.proof_buttons[receipt_id].click(),protected_delete)
        def reopen_answer(approve):
            d=w.task_confirmation
            if d is not None:
                for btn in d.buttons():
                    if d.buttonRole(btn)==(QMessageBox.ButtonRole.AcceptRole if approve else QMessageBox.ButtonRole.RejectRole):btn.click();return
        QTimer.singleShot(20,lambda:reopen_answer(False));w.detail.task_toggles[receipt_id].click()
        check(task(s.get(r.id),'영수증 처리').completed_at==completed,'cancel reopening retains completion and its exact time')
        QTimer.singleShot(20,lambda:reopen_answer(True));w.detail.task_toggles[receipt_id].click()
        check(task(s.get(r.id),'영수증 처리').state=='pending','confirmed reopening permits later evidence removal')
        def remove_restore(d):
            QTimer.singleShot(20,answer_delete);d.remove_button.click()
            check(not proof.listing(s,r.id) and proof.load(s,r.id,ids['receipt']).data==pdf.read_bytes(),'deletion hides the document but preserves original bytes')
            d.deleted.setChecked(True);d.remove_button.click();d.deleted.setChecked(False)
            check(len(proof.listing(s,r.id))==1,'explicit restore returns the same saved document')
            d.kind.setCurrentIndex(d.kind.findData('statement'));pick(d,[jpg])
            check(proof.context(s,s.get(r.id))['receipt']==2,'JPEG transaction statement is also valid receipt-family evidence')
            d.complete_button.click()
        drive(lambda:w.detail.proof_buttons[receipt_id].click(),remove_restore)
        def slip(d):
            check(d.category=='slip' and d.pallet.currentData()=='unknown','slip row retains manual unconfirmed pallet classification')
            d.complete_button.click();check('직접 선택' in d.error.text(),'unconfirmed pallet classification cannot complete a slip task')
            d.pallet.setCurrentIndex(d.pallet.findData('yes'));d.pallet_save.click();d.complete_button.click()
            check('전표를' in d.error.text(),'receipt documents cannot satisfy required pallet-slip evidence')
            pick(d,[png]);ids['slip']=next(x['id'] for x in proof.listing(s,r.id) if x['kind']=='pallet_slip')
            check(proof.load(s,r.id,ids['slip']).data==png.read_bytes(),'PNG pallet slip is stored separately and unchanged')
            d.complete_button.click()
        drive(lambda:w.detail.task_toggles[slip_id].click(),slip)
        check(task(s.get(r.id),'전표 마감').state=='done' and proof.context(s,s.get(r.id))['pallet']=='yes','manual pallet-yes plus a slip permits completion')
        no=s.save(Shipment(customer='합성 파레트 없음',shipping_company='jiwoo',request_date=day));proof.set_pallet(s,no,'no',0)
        task(no,'전표 마감').state='done';no=s.save(no)
        check(task(no,'전표 마감').state=='done' and proof.context(s,no)['slip']==0,'explicit pallet-no permits completion without inventing a slip')
        check(asdict(s.get(other.id))==other_before,'other shipments and their original work state stay unchanged')
        check(s.get(r.id).special=='원문 보존 문구' and window.worker.ocr is None,'proof processing preserves source notes and never initializes OCR')
        check(all(hashlib.sha256((root/name).read_bytes()).hexdigest()==h for name,h in originals.items()),'all selected input files remain unchanged')
        backup=s.backup(root/'proof-backup.sqlite3');before_history=proof.history_text(s,r.id)
        proof.add(s,s.get(r.id),'statement',[load_file(png)]);s.restore(backup);w.refresh()
        check(proof.context(s,s.get(r.id))['receipt']==2 and proof.history_text(s,r.id)==before_history,'backup restore contains exact original documents pallet choice and proof history')
        config={'synthetic_only':True,'id':r.id,'other':other_before,'ids':ids,'no':no.id}
        (root/'proof-reopen-config.json').write_text(json.dumps(config,ensure_ascii=False),encoding='utf-8')
        close(app,window);window=None
        args=([sys.executable,'--verify-proofs-reopen',str(root)] if getattr(sys,'frozen',False) else [sys.executable,str(Path(__file__).with_name('app.py')),'--verify-proofs-reopen',str(root)])
        result=subprocess.run(args,capture_output=True,timeout=90,creationflags=subprocess.CREATE_NO_WINDOW)
        reopened=json.loads((root/'proof-reopen.json').read_text(encoding='utf-8'));report['reopen']=reopened
        check(result.returncode==0 and reopened['passed'],'fresh process reopens proof originals and completed tasks')
        report.update(passed=True,screen_ratio=app.primaryScreen().devicePixelRatio())
    except Exception as exc:report['error']=type(exc).__name__+': '+str(exc)
    finally:
        if window is not None:close(app,window)
        (root/'proof-verification.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    return 0 if report['passed'] else 1


def reopen(destination):
    root=Path(destination).resolve();config=json.loads((root/'proof-reopen-config.json').read_text(encoding='utf-8'))
    if config.get('synthetic_only') is not True:return 1
    app=QApplication.instance() or QApplication([]);window=None;report={'passed':False,'checks':[]}
    def check(value,label):
        if not value:raise AssertionError(label)
        report['checks'].append(label)
    try:
        window=window_for(root);window.show();s=window.store;r=s.get(config['id']);data=proof.context(s,r)
        check(data['receipt']==2 and data['slip']==1 and data['pallet']=='yes','all proof kinds and manual pallet selection persist')
        check(all(t.state=='done' and t.completed_at for t in r.tasks if t.title in ('영수증 처리','전표 마감')),'task completion and timestamps survive restart')
        check(proof.load(s,r.id,config['ids']['receipt']).data==(root/'synthetic-receipt.pdf').read_bytes(),'multi-page original PDF survives restart exactly')
        check(proof.load(s,r.id,config['ids']['slip']).data==(root/'synthetic-slip.png').read_bytes(),'original slip bytes survive restart exactly')
        history=proof.history_text(s,r.id);check(all(v in history for v in ('증빙 첨부','증빙 삭제','증빙 복원','파레트 출고 구분')),'proof and classification histories remain available')
        check(asdict(s.get(config['other']['id']))==config['other'],'unrelated record remains unchanged across restart')
        check(proof.context(s,s.get(config['no']))['pallet']=='no','explicit pallet-no persists')
        window.workspace.focus_registered(r);settle(app)
        check(window.worker.ocr is None and all(b.text().startswith('증빙 ') for b in window.workspace.detail.proof_buttons.values()),'saved proof status appears without OCR or model downloads')
        report['passed']=True
    except Exception as exc:report['error']=type(exc).__name__+': '+str(exc)
    finally:
        if window is not None:close(app,window)
        (root/'proof-reopen.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    return 0 if report['passed'] else 1
