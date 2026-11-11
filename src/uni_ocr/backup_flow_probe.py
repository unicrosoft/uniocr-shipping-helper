"""Opt-in frozen/native QA using generated records only, under an explicit folder."""
from datetime import date,datetime
from pathlib import Path
import base64,hashlib,json,sys,time
from uuid import uuid4
from PySide6.QtCore import QTimer,QDate,Qt,QBuffer,QIODevice
from PySide6.QtWidgets import QMessageBox,QStyleOptionViewItem,QStyle
from PySide6.QtGui import QPixmap,QPainter,QColor,QPalette,QImage
from PySide6.QtTest import QTest


def run(app,output,mode):
    from module_launcher import run as launch
    from hotkey_settings import HotkeySettings
    from shipping_store import ShippingStore,Shipment
    from proof_files import ProofFile
    from uni_data import proof_storage as files,proof_review as review,delivery_storage
    from daily_backup import DailyBackups,verify_archive
    root=Path(output).resolve()/('backup-flow-'+uuid4().hex[:12]);root.mkdir(parents=True)
    result={'passed':False,'frozen':bool(getattr(sys,'frozen',False)),'mode':mode,'checks':[],'business_database_opened':False,'library_suites_run':False}
    def check(value,label):
        result['checks'].append({'check':label,'passed':bool(value)})
        if not value:raise AssertionError(label)
    def wait(predicate):
        until=time.monotonic()+50
        while time.monotonic()<until:
            app.processEvents()
            if predicate():return
            time.sleep(.01)
        raise AssertionError('Timed out')
    def restrict(event,args):
        if event!='sqlite3.connect' or str(args[0])==':memory:':return
        value=str(args[0])
        if value.startswith('file:'):
            from urllib.parse import urlsplit,unquote
            value=unquote(urlsplit(value).path)
            if sys.platform=='win32' and value.startswith('/'):value=value[1:]
        if not Path(value).resolve().is_relative_to(root):raise PermissionError('QA database outside isolated folder')
    sys.addaudithook(restrict)
    class Guard:
        def __init__(self,*_):pass
        def enter(self,**_):return True
        def attach(self,window):pass
        def stop_accepting(self):pass
        def close(self):pass
    store=None;failures=[];restarted=[];saved={}
    try:
        path=root/'synthetic.db';settings=HotkeySettings(root/'settings.ini');store=ShippingStore(path)
        record=store.save(Shipment(customer='합성 완료 거래처',shipping_company='jiwoo',request_date=date.today().isoformat()))
        generated=QImage(50,50,QImage.Format.Format_RGB32);generated.fill(QColor('white'))
        buffer=QBuffer();buffer.open(QIODevice.OpenModeFlag.WriteOnly);generated.save(buffer,'PNG');data=bytes(buffer.data());buffer.close()
        identifier=files.add(store,record,'statement',[ProofFile('synthetic.png','image/png',data,hashlib.sha256(data).hexdigest())])[0]
        files.set_pallet(store,record,'no',0);job=review.start(store,record,identifier)
        review.finish(store,record.id,identifier,job,raw={'engine':'synthetic QA','offline':True,'pages':[{'index':0,'width':1,'height':1,'words':[]}]})
        info=review.read(store,record.id,identifier);review.confirm(store,record,identifier,expected=info['expected_key'],run=info['run_id'],revision=info['file_revision'])
        for task in record.tasks:
            if task.title!='전표 마감':task.state='done'
        record=store.save(record);delivery_storage.set_completed(store,record,True,0);store.close();store=None
        backend=settings.backend();backend.setValue('future/synthetic','backup value');backend.sync()
        def setting():
            backend=settings.backend();backend.sync();return backend.value('future/synthetic')
        def observer(composition,guard):
            def drive():
                original_question=QMessageBox.question
                try:
                    page=composition.shipping;c=page.backups;workspace=page.workspace
                    wait(lambda:c.attempt_day and not c.busy)
                    check(len(c.points)==1 and c.points[0]['valid'],'startup creates one verified full daily backup')
                    backup=c.points[0]['path'];check(verify_archive(backup)['purpose']=='daily','published bundle integrity')
                    workspace.refresh();listing=workspace.list_widget;index=listing.model().index(0,0)
                    check(index.data(Qt.ItemDataRole.UserRole+1)['work_complete'],'operational completion derived without status rewrite')
                    for dark in (False,True):
                        image=QPixmap(450,90);image.fill(QColor('white'));painter=QPainter(image)
                        option=QStyleOptionViewItem();option.rect=image.rect();option.font=workspace.font();option.state|=QStyle.StateFlag.State_Selected
                        option.palette.setColor(QPalette.ColorRole.Window,QColor('#202020' if dark else 'white'))
                        option.palette.setColor(QPalette.ColorRole.Text,QColor('#edf0f4' if dark else '#27292d'))
                        listing.itemDelegate().paint(painter,option,index);painter.end()
                        check(image.toImage().pixelColor(8,12).name()==('#383c42' if dark else '#eef0f2'),'selected gray '+('dark' if dark else 'light'))
                    current=page.store.get(record.id);current.memo='시작 후 저장한 합성 메모';page.store.save(current)
                    c.show();wait(lambda:not c.busy);dialog=c.dialog
                    daily_bytes=Path(backup).read_bytes()
                    QTest.mouseClick(dialog.manual,Qt.MouseButton.LeftButton);wait(lambda:not c.busy)
                    saved['manual']=c.points[0]['path']
                    check(c.view_kind=='manual' and verify_archive(saved['manual'])['purpose']=='manual','manual button publishes a full checked current snapshot')
                    check(Path(backup).read_bytes()==daily_bytes,'manual snapshot preserves the existing daily backup')
                    check(dialog.list.currentItem() is not None and dialog.restore.isEnabled(),'new manual snapshot is immediately selectable')
                    dialog.reject()
                    current=page.store.get(record.id);delivery_storage.set_completed(page.store,current,False,1);workspace.refresh()
                    check(not listing.item(0).data(Qt.ItemDataRole.UserRole+1)['work_complete'],'delivery reversal clears gray')
                    delivery_storage.set_completed(page.store,current,True,2)
                    # New unchecked evidence makes the existing done tasks insufficient.
                    extra=data+b'\n';files.add(page.store,current,'delivery_receipt',[ProofFile('synthetic-extra.png','image/png',extra,hashlib.sha256(extra).hexdigest())]);workspace.refresh()
                    row=listing.item(0).data(Qt.ItemDataRole.UserRole+1)
                    check(row['proof_status']['warning'] and not row['work_complete'],'unreviewed evidence overrides gray')
                    current.customer='복원 전 변경 거래처';page.store.save(current)
                    backend=settings.backend();backend.setValue('future/synthetic','after manual');backend.sync()
                    c.show();wait(lambda:not c.busy);dialog=c.dialog
                    check(dialog.rect().contains(dialog.close_button.geometry().bottomRight()),'backup controls within dialog at current scale')
                    check(dialog.frameGeometry().height()<=dialog.screen().availableGeometry().height() and
                          dialog.frameGeometry().width()<=dialog.screen().availableGeometry().width(),'backup dialog fits available screen at current scale')
                    composition.host.grab().save(str(root/'daily.png'));dialog.grab().save(str(root/'backup.png'))
                    QTest.mouseClick(dialog.retry,Qt.MouseButton.LeftButton);wait(lambda:not c.busy)
                    check(len(c.points)==1 and '정상 백업이 있습니다' in c.status,'same-day retry does not create a duplicate')
                    dialog.kind.setCurrentIndex(dialog.kind.findData('manual'));wait(lambda:not c.busy)
                    backup=saved['manual']
                    check(len(c.points)==1 and c.points[0]['path']==backup,'manual view retains the earlier full snapshot')
                    dialog.list.setCurrentRow(0);QMessageBox.question=lambda *a,**k:QMessageBox.StandardButton.No
                    QTest.mouseClick(dialog.restore,Qt.MouseButton.LeftButton);check(c.pending_restore is None,'restore cancel preserves current work')
                    QMessageBox.question=lambda *a,**k:QMessageBox.StandardButton.Yes
                    QTest.mouseClick(dialog.restore,Qt.MouseButton.LeftButton)
                    check(c.pending_restore==backup and composition.ocr.closing,'confirmed restore requests ordinary application shutdown')
                except Exception as exc:failures.append(type(exc).__name__+': '+str(exc));composition.request_exit()
                finally:QMessageBox.question=original_question
            QTimer.singleShot(0,drive)
        check(launch(app,mode=mode,settings_store=settings,database=path,enable_tray=False,observer=observer,guard_factory=Guard,show_errors=False,restart=lambda:restarted.append(True))==0,'first application lifecycle closes cleanly')
        if failures:raise AssertionError(failures[0])
        check(restarted==[True],'restore reached restart boundary after repository close')
        def reopened(composition,guard):
            def drive():
                original_question=QMessageBox.question
                try:
                    restored=composition.store.get(record.id)
                    check(restored.customer=='합성 완료 거래처','reopen restores selected DB snapshot')
                    check(restored.memo=='시작 후 저장한 합성 메모','manual snapshot includes changes saved after the daily startup backup')
                    check(len(files.listing(composition.store,record.id))==1,'reopen restores matching evidence set')
                    check(review.read(composition.store,record.id,identifier)['verified_at'],'evidence confirmation/history restored')
                    check(setting()=='backup value','manual restore includes user settings')
                    wait(lambda:composition.shipping.backups.attempt_day and not composition.shipping.backups.busy)
                    check(len(composition.shipping.backups.points)==1,'relaunch recognizes same-day valid backup')
                    c=composition.shipping.backups;c.show();wait(lambda:not c.busy);dialog=c.dialog
                    QTest.mouseClick(dialog.recovery,Qt.MouseButton.LeftButton);wait(lambda:not c.busy)
                    check(c.view_kind=='before-restore' and len(c.points)==1 and c.points[0]['valid'],'recovery button lists the preserved pre-restore snapshot')
                    dialog.list.setCurrentRow(0);saved['recovery']=c.points[0]['path']
                    QMessageBox.question=lambda *a,**k:QMessageBox.StandardButton.No
                    QTest.mouseClick(dialog.restore,Qt.MouseButton.LeftButton)
                    check(c.pending_restore is None and composition.store.get(record.id).customer=='합성 완료 거래처','undo confirmation cancel preserves current restored data')
                    dialog.grab().save(str(root/'recovery.png'))
                    QMessageBox.question=lambda *a,**k:QMessageBox.StandardButton.Yes
                    QTest.mouseClick(dialog.restore,Qt.MouseButton.LeftButton)
                    check(c.pending_restore==saved['recovery'] and composition.ocr.closing,'undo confirmation requests safe shutdown and restoration')
                except Exception as exc:failures.append(type(exc).__name__+': '+str(exc));composition.request_exit()
                finally:QMessageBox.question=original_question
            QTimer.singleShot(0,drive)
        launch(app,mode=mode,settings_store=settings,database=path,enable_tray=False,observer=reopened,guard_factory=Guard,show_errors=False,restart=lambda:restarted.append(True))
        if failures:raise AssertionError(failures[0])
        check(restarted==[True,True],'both restore and undo reach the restart boundary')
        def undone(composition,guard):
            def drive():
                try:
                    store=composition.store;c=composition.shipping.backups
                    check(store.get(record.id).customer=='복원 전 변경 거래처','reopen after undo recovers the pre-restore shipment')
                    check(setting()=='after manual','undo restores the matching user settings')
                    check(len(files.listing(store,record.id))==2,'undo restores both attachment originals')
                    check(review.summaries(store)[record.id]['warning'],'undo restores the unreviewed proof warning')
                    wait(lambda:c.attempt_day and not c.busy)
                    check(len(DailyBackups(path,path.parent/'복원 전 보관').listing(purpose='before-restore'))==2,'undo keeps a second recovery point rather than deleting history')
                    c.show();wait(lambda:not c.busy);dialog=c.dialog
                    dialog.kind.setCurrentIndex(dialog.kind.findData('manual'));wait(lambda:not c.busy)
                    check(len(c.points)==1 and c.points[0]['path']==saved['manual'],'manual backups remain accessible after restore and undo')
                    dialog.reject()
                except Exception as exc:failures.append(type(exc).__name__+': '+str(exc))
                finally:composition.request_exit()
            QTimer.singleShot(0,drive)
        launch(app,mode=mode,settings_store=settings,database=path,enable_tray=False,observer=undone,guard_factory=Guard,show_errors=False)
        if failures:raise AssertionError(failures[0])
        result['passed']=True
    except Exception as exc:
        import traceback
        result['error']=type(exc).__name__+': '+str(exc);result['traceback']=traceback.format_exc()
    finally:
        if store is not None:store.close()
        (root/'result.json').write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf-8')
    return 0 if result['passed'] else 1
