"""Opt-in Windows/frozen workflow, confined to a fresh synthetic database directory."""
from contextlib import contextmanager
from copy import deepcopy
from dataclasses import asdict
from pathlib import Path
import json
import os
import sys
import time
from uuid import uuid4
from PySide6.QtCore import QTimer, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox


def run(app, output, mode):
    from module_launcher import run as launch
    from hotkey_settings import HotkeySettings
    from shipping_store import Shipment, ShippingStore, Item
    from jl_dispatch import seed, text, Confirmation
    from jl_ui import RequestDialog
    import jl_storage as storage
    from uni_data import jl_review as review, jl_fares as fares
    root = Path(output).resolve(); root.mkdir(parents=True, exist_ok=False)
    report = dict(passed=False, frozen=bool(getattr(sys, 'frozen', False)), mode=mode,
                  business_database_used=False, checks=[], errors=[], qt_scale=os.environ.get('QT_SCALE_FACTOR','1'))
    keep = {}
    def audit(event, args):
        if event != 'sqlite3.connect' or str(args[0]) == ':memory:': return
        value = str(args[0])
        if value.startswith('file:'):
            from urllib.parse import urlsplit, unquote
            value = unquote(urlsplit(value).path).lstrip('/')
        if not Path(value).resolve().is_relative_to(root):
            raise PermissionError('QA database outside test directory')
    sys.addaudithook(audit)
    def check(condition, name):
        report['checks'].append(dict(name=name, passed=bool(condition)))
        if not condition: raise AssertionError(name)
    def wait(condition):
        end = time.monotonic()+25
        while time.monotonic()<end:
            app.processEvents()
            if condition(): return
            time.sleep(.01)
        raise AssertionError('Owned QA operation timed out')
    @contextmanager
    def answer(standard):
        timer=QTimer(); timer.setInterval(10)
        def tick():
            box=QApplication.activeModalWidget()
            if isinstance(box,QMessageBox) and box.button(standard):
                QTest.mouseClick(box.button(standard),Qt.MouseButton.LeftButton)
        timer.timeout.connect(tick);timer.start()
        try: yield
        finally: timer.stop()
    class Guard:
        def __init__(self,*args): pass
        def enter(self,**kwargs): return True
        def attach(self,*args): pass
        def stop_accepting(self): pass
        def close(self): pass
    def shipment(name):
        return Shipment(customer=name,shipping_company='jiwoo',dispatch_method='jl',
            loading_place='충북 음성군 대소읍 합성로 1',unloading_place='경기도 가상시 샘플로 20',
            loading_date='2034-06-21',loading_time='11:00',vehicle='1톤 카고',
            items=[Item('합성 종이컵','24','박스','6.5온스','별도 포장'),Item('합성 무지컵','16','박스','12온스','파손 주의')],
            arrival_request='오전 중 도착',special='지게차 상차\n수작업 하차\n도착 전 연락')
    def complete_draft(record,fare):
        value=seed(record);value.destination_phone='010-0000-0000';value.reference_fare=str(fare);value.payment='착불'
        value.body=text(value,record.shipping_company);return value
    def observe(composition,guard):
        def drive():
            dialog=None
            try:
                store=composition.store;composition.reveal_shipping()
                past=store.save(shipment('제이엘 검수 합성 거래처'))
                past,_=storage.copied(store,past,complete_draft(past,160000),0)
                storage.save_confirmation(store,past,Confirmation('가상 기사','1톤 카고','010-0000-0000','160000','선불'),0)
                current=store.save(shipment('제이엘 검수 합성 거래처'))
                original=asdict(current);d=complete_draft(current,150000)
                current,_=storage.save_draft(store,current,d,0)
                dialog=RequestDialog(store,current,composition.host,copy_owner=composition.shipping)
                dialog.show();app.processEvents()
                check(dialog.mode=='generated' and dialog.body.isReadOnly(),'generated version is explicit and separate')
                dialog.spec.setChecked(True);dialog.notes.setChecked(True)
                with answer(QMessageBox.StandardButton.Yes):dialog.use_items()
                dialog.generate();dialog.save();generated=dialog.body.toPlainText()
                check('6.5온스' in generated and '24 박스' in generated and '별도 포장' in generated,'item specifications quantities and notes remain associated')
                dialog.version.setCurrentIndex(1);dialog.body.setPlainText(dialog.body.toPlainText()+'\n기사님, 담당자 연락 부탁드립니다.')
                dialog.save_manual();manual=dialog.body.toPlainText()
                check(storage.read(store,current.id)[0].body==generated,'manual save cannot overwrite generated draft')
                check(review.read(store,current.id)[0]['manual']['body']==manual,'manual version saves independently')
                dialog.generate();check(dialog.body.toPlainText()==manual,'regeneration preserves manual text')
                before_ref=dialog.inputs['reference_fare'].text()
                from jl_request_review import FareHistoryDialog
                history=FareHistoryDialog(store,current,dialog.value(),dialog)
                history.show();app.processEvents()
                check(not history.use_button.isEnabled() and history.selected is None,'history has no automatic candidate selection')
                history.table.selectRow(0);app.processEvents()
                check('다름' in history.details.toPlainText() and '선불' in history.details.toPlainText(),'historical payment differences are visible')
                check(dialog.inputs['reference_fare'].text()==before_ref,'candidate selection is comparison only')
                history.grab().save(str(root/'fare-comparison.png'));history.done(0);history.deleteLater()
                def choose():
                    box=QApplication.activeModalWidget()
                    if isinstance(box,FareHistoryDialog):
                        box.table.selectRow(0);box.use()
                    else: QTimer.singleShot(20,choose)
                QTimer.singleShot(20,choose)
                with answer(QMessageBox.StandardButton.Yes):dialog.choose_fare()
                check(dialog.inputs['reference_fare'].text()=='160,000원' and dialog.inputs['payment'].text()=='착불','explicit historical use changes reference amount only')
                check(dialog.body.toPlainText()==manual and storage.read(store,current.id,confirmation=True)[0] is None,'fare use preserves manual text and does not create current confirmed fare')
                dialog.generate();check(dialog.body.toPlainText()==manual,'fare regeneration still preserves selected manual body')
                dialog.body.setPlainText(manual.replace('150,000원','160,000원'))
                dialog.save_manual()
                with answer(QMessageBox.StandardButton.Yes):dialog.reconfirm()
                check(not review.changes(review.read(store,current.id)[0]['review_basis'],review.basis(current,dialog.value())),'explicit recheck binds current saved text and data')
                dialog.body.appendPlainText('확인 후 추가한 합성 전달사항')
                dialog.save_manual()
                check('수기 문구 변경' in dialog.review_label.text(),'editing confirmed manual text requires fresh body review')
                with answer(QMessageBox.StandardButton.Yes):dialog.reconfirm()
                for width,height in ((1100,740),(640,480)):
                    area=dialog.screen().availableGeometry();dialog.resize(min(width,area.width()-24),min(height,area.height()-48));app.processEvents()
                    check(dialog.rect().contains(dialog.copy_button.mapTo(dialog,dialog.copy_button.rect().center())),'copy remains accessible at '+str(width))
                    compact=dialog.compact_button.isVisible()
                    if compact and dialog.compact_page!='input':
                        QTest.mouseClick(dialog.compact_button,Qt.MouseButton.LeftButton)
                        wait(lambda:dialog.input_pane.isVisible() and dialog.input_pane.width()==dialog.splitter.width())
                    check(dialog.input_pane.isVisible(),'actual input form visible before measuring at '+str(width))
                    check(dialog.input_pane.horizontalScrollBar().maximum()==0,'form has no horizontal clipping at '+str(width))
                    if compact:
                        dialog.grab().save(str(root/f'input-{width}.png'))
                        QTest.mouseClick(dialog.compact_button,Qt.MouseButton.LeftButton)
                        wait(lambda:dialog.preview_pane.isVisible())
                    dialog.grab().save(str(root/f'request-{width}.png'))
                expected=dialog.body.toPlainText()
                dialog.copy();wait(lambda:not dialog.pending)
                check(app.clipboard().text()==expected and '복사되었습니다' in dialog.error.text(),'real protected clipboard receives exact selected manual text')
                check(storage.dispatch_task(store.get(current.id)).state=='done','only copy success completes dispatch receipt')
                check(storage.read(store,current.id)[0].body!=expected,'manual copy still leaves generated draft independent')
                events=storage.history(store,current.id);stamp=storage.dispatch_task(store.get(current.id)).completed_at
                dialog.copy();wait(lambda:not dialog.pending)
                check(storage.history(store,current.id)==events and storage.dispatch_task(store.get(current.id)).completed_at==stamp,'repeat manual copy keeps history and completion time stable')
                after=asdict(store.get(current.id))
                check(all(after[key]==original[key] for key in original if key not in ('version','updated_at','tasks')),'request review preserves original shipment and item data')
                keep.update(id=current.id,manual=expected,generated=storage.read(store,current.id)[0].body)
                dialog.done(0);dialog.deleteLater();dialog=None
                reopened=RequestDialog(store,store.get(current.id),composition.host,copy_owner=composition.shipping)
                reopened.version.setCurrentIndex(1)
                check(reopened.body.toPlainText()==expected and reopened.inputs['reference_fare'].text()=='160,000원','reopening manual version restores its own inputs and body')
                reopened.version.setCurrentIndex(0)
                check(reopened.inputs['reference_fare'].text()=='150000','generated inputs do not inherit manual edits on reopen')
                reopened.done(0);reopened.deleteLater()
                failed=store.save(shipment('복사 실패 합성'))
                storage.save_draft(store,failed,complete_draft(failed,70000),0)
                class Failure:
                    def __init__(self,owner,body,callback,parent):self.callback=callback
                    def start(self):self.callback(False)
                failure=RequestDialog(store,failed,composition.host,copy_factory=Failure)
                failure.copy();check(storage.dispatch_task(store.get(failed.id)).state=='pending' and '실패' in failure.error.text(),'clipboard failure keeps receipt pending')
                failure.done(0);failure.deleteLater()
                check(store.connection.execute('PRAGMA user_version').fetchone()[0]==10,'database remains format 10')
                backup=store.backup(root/'checked-backup.sqlite3')
                snapshot=ShippingStore(backup)
                check(review.read(snapshot,current.id)[0]['manual']['body']==expected,'existing backup retains manual body and fare provenance')
                snapshot.close()
            except Exception as exc:report['errors'].append(type(exc).__name__+': '+str(exc))
            finally:
                if dialog is not None:dialog.done(0);dialog.deleteLater()
                composition.request_exit();app.quit()
        QTimer.singleShot(0,drive)
    code=launch(app,mode=mode,settings_store=HotkeySettings(root/'settings.ini'),database=root/'test.sqlite3',
        namespace='JLReviewQA-'+uuid4().hex[:10],enable_tray=False,guard_factory=Guard,observer=observe,show_errors=False)
    if keep:
        store=ShippingStore(root/'test.sqlite3')
        try:
            data,_=review.read(store,keep['id'])
            check(data['manual']['body']==keep['manual'] and data['manual_fare_source']['kind']=='history','manual body and immutable fare source survive repository reopen')
            check(storage.read(store,keep['id'])[0].body==keep['generated'],'generated body survives reopen independently')
        except Exception as exc: report['errors'].append(type(exc).__name__+': '+str(exc))
        finally:store.close()
    report['passed']=code==0 and not report['errors']
    (root/'result.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    return 0 if report['passed'] else 1
