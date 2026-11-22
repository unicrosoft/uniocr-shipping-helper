"""Opt-in actual tabbed-workspace QA; no business database or external documents."""
from contextlib import contextmanager
from dataclasses import asdict
from datetime import datetime
from io import BytesIO
from pathlib import Path
import hashlib
import json
import os
import sys
import threading
import time

from PySide6.QtCore import QTimer, QDate, Qt
from PySide6.QtGui import QPalette, QKeySequence, QTextCursor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox


def run(app, output):
    from module_launcher import run as launch
    from hotkey_settings import HotkeySettings
    from windows_startup import WindowsStartup
    from shipping_store import ShippingStore, Shipment, Item
    from shipping_ui import ShipmentEditor
    from core import LocalOCR
    from smoke import create_fixtures
    from proof_files import ProofFile
    import proof_storage
    from uni_data import delivery_storage, proof_review
    root = Path(output).resolve(); root.mkdir(parents=True, exist_ok=False)
    report = dict(passed=False, frozen=bool(getattr(sys, 'frozen', False)), mode='menu',
                  business_database_used=False, checks=[], errors=[], qt_scale=os.environ.get('QT_SCALE_FACTOR', '1'))
    keep = {}; release = threading.Event()

    def audit(event, args):
        if event != 'sqlite3.connect' or str(args[0]) == ':memory:': return
        path = str(args[0])
        if path.startswith('file:'):
            from urllib.parse import unquote, urlsplit
            path = unquote(urlsplit(path).path).lstrip('/')
        if not Path(path).resolve().is_relative_to(root): raise PermissionError('QA database outside test directory')
    sys.addaudithook(audit)

    def check(ok, name):
        report['checks'].append(dict(name=name, passed=bool(ok)))
        if not ok: raise AssertionError(name)

    def text_contrast(widget):
        def luminance(color):
            channels=[color.redF(),color.greenF(),color.blueF()]
            values=[v/12.92 if v<=.04045 else ((v+.055)/1.055)**2.4 for v in channels]
            return sum(v*w for v,w in zip(values,(.2126,.7152,.0722)))
        palette=widget.palette()
        low,high=sorted(luminance(palette.color(role)) for role in (QPalette.ColorRole.Text,QPalette.ColorRole.Base))
        return (high+.05)/(low+.05)

    def wait(predicate, name='operation', seconds=60):
        end = time.monotonic()+seconds
        while time.monotonic() < end:
            app.processEvents()
            if predicate(): return
            time.sleep(.01)
        raise AssertionError('Timeout: '+name)

    def settle():
        for _ in range(3): app.processEvents(); QTest.qWait(40)

    def shot(host, name):
        settle(); check(host.grab().save(str(root/(name+'.png'))), 'screen '+name)

    @contextmanager
    def answer(value):
        timer = QTimer(); timer.setInterval(10)
        def tick():
            dialog = QApplication.activeModalWidget()
            if isinstance(dialog, QMessageBox) and dialog.button(value):
                QTest.mouseClick(dialog.button(value), Qt.MouseButton.LeftButton)
        timer.timeout.connect(tick); timer.start()
        try: yield
        finally: timer.stop()

    class Guard:
        def __init__(self, *_): pass
        def enter(self, **_): return True
        def attach(self, *_): pass
        def stop_accepting(self): pass
        def close(self): pass
    class MemoryRun:
        def read(self): return None
        def write(self, _): raise AssertionError('Startup write in workspace QA')

    def observe(composition, guard):
        def drive():
            editor = None
            try:
                host, store, ocr = composition.host, composition.store, composition.ocr
                w = composition.shipping.workspace
                palette = QPalette(app.palette())
                check(host.menu.current_key == 'shipping', 'existing shipping startup preserved')
                check([s.key for s in host.menu.specs] == ['home','shipping','ocr','journal','calendar','reference'], 'one fixed tab per module including reference data')
                check(host.workspace_theme.name == 'dark', 'charcoal dark default')
                from workdori_branding import workdori_icon
                expected_icon=workdori_icon()
                check(not expected_icon.isNull(),'bundled Workdori sprout icon available')
                def icon_image(icon):return icon.pixmap(32,32).toImage()
                check(icon_image(host.windowIcon())==icon_image(expected_icon),'actual workspace window uses approved icon')
                check(host.windowIcon().pixmap(64,64).save(str(root/'brand-window.png')),'window icon captured')
                report['tray_available']=ocr.tray.available
                if ocr.tray.available:
                    check(icon_image(ocr.tray.icon.icon())==icon_image(expected_icon),'actual native tray uses approved icon')
                    check(ocr.tray.icon.icon().pixmap(64,64).save(str(root/'brand-tray.png')),'native tray icon captured')
                else:report['unverified']=['native system tray unavailable in this desktop session']
                original_ocr = ocr.ocr_page; original_shipping = composition.shipping
                wait(lambda: composition.backups is None or
                     (not composition.backups.start_timer.isActive() and not composition.backups.busy),
                     'startup backup boundary before navigation')
                check(composition.backups is None or composition.backups.capture_dialog is None,
                      'startup backup boundary finished before navigation')
                w.clock = lambda: datetime(2034, 6, 21, 10)
                records = []
                for name in ('★ 가온 합성', '한빛 합성', '온유 합성'):
                    records.append(store.save(Shipment(customer=name,shipping_company='jiwoo',request_date='2034-06-21',
                        loading_date='2034-06-21',loading_time='09:00',unloading_date='2034-06-21',arrival_request='11:00 도착',
                        loading_place='충북 음성 · 합성 상차장',unloading_place='경기 가상시 · 합성 창고',
                        items=[Item('합성 컵','40','박스','6.5온스','포장 확인')],special='하차 전 연락\n인수증 확인')))
                delivery_storage.set_completed(store,records[1],True,0)
                # Reuse current completion rules, not a visual-only "done" flag.
                from PIL import Image
                image=Image.new('RGB',(50,50),'white'); data=BytesIO();image.save(data,format='PNG');raw=data.getvalue()
                proof=ProofFile('합성 증빙.png','image/png',raw,hashlib.sha256(raw).hexdigest())
                record=records[2];identifier=proof_storage.add(store,record,'statement',[proof])[0]
                proof_storage.set_pallet(store,record,'no',0)
                state=proof_review.read(store,record.id,identifier)
                proof_review.confirm(store,record,identifier,expected=state['expected_key'],run=state['run_id'],revision=state['file_revision'])
                delivery_storage.set_completed(store,record,True,0)
                for task in record.tasks: task.state='done'
                records[2]=store.save(record)
                w.day.setDate(QDate(2034,6,21)); w.refresh(); settle()
                baseline = [asdict(store.get(r.id)) for r in records]
                for i in range(w.daily_list.count()):
                    if w.daily_list.item(i).data(Qt.ItemDataRole.UserRole)==records[1].id:w.daily_list.setCurrentRow(i)
                check(w.selected_id == records[1].id, 'actual shipment selected')
                settings=root/'settings.ini'; preferences=settings.read_bytes() if settings.exists() else None
                shot(host,'shipping-dark')
                editor=ShipmentEditor(store,store.get(records[1].id),w);w.editor=editor
                editor.inputs['customer'].setText('미저장 합성 수정');editor.open();settle()
                host.menu.navigation.setCurrentIndex(2)
                check(host.menu.current_key=='shipping' and host.menu.navigation.currentIndex()==1,'editor veto restores current tab')
                check(editor.inputs['customer'].text()=='미저장 합성 수정','veto keeps unsaved editor input')
                host.theme_choice.setCurrentIndex(1)
                check(host.workspace_theme.name=='dark','open editor blocks theme rebuild')
                with answer(QMessageBox.StandardButton.Cancel): editor.reject()
                check(editor.isVisible() and editor.inputs['customer'].text()=='미저장 합성 수정','cancel close protects editor input')
                editor.inputs['customer'].setText(records[1].customer);editor.reject();w.editor=None;editor.deleteLater();editor=None
                check(host.menu.select('home'),'home selects through ordinary page contract')
                shot(host,'home-dark')
                host.home.requested.emit('ocr');settle()
                check(host.menu.current_key=='ocr' and ocr.ocr_page is original_ocr,'home opens existing OCR page')
                fixtures=root/'synthetic';fixtures.mkdir();create_fixtures(fixtures)
                entered=threading.Event()
                class HeldExistingEngine:
                    engine=None
                    def recognize(self,image,*,enhance=False):
                        entered.set()
                        if not release.wait(45):raise RuntimeError('Owned QA release not delivered')
                        if self.engine is None:self.engine=LocalOCR()
                        return self.engine.recognize(image,enhance=enhance)
                ocr.worker.ocr=HeldExistingEngine()
                ocr.start(str(fixtures/'sample.png'),0);wait(entered.is_set,'existing engine request')
                check(ocr.busy,'controlled existing OCR is in progress')
                check(host.menu.select('shipping') and host.menu.select('home'),'ordinary busy OCR permits safe tab switch')
                release.set();wait(lambda:not ocr.busy,'real local OCR result')
                check(host.menu.current_key=='home','OCR completion does not steal current tab')
                check({'한국어','Hello','123'}.issubset({word.text for word in ocr.view.words}),'unchanged local engine recognizes synthetic source')
                check(tuple(ocr.view.words)==ocr.original_words,'original OCR words preserved')
                host.menu.select('ocr');ocr.view.select([0]);ocr.view.zoom(1.2)
                original = tuple(ocr.view.words),tuple(ocr.original_words),set(ocr.view.selected),ocr.view.transform(),ocr.preview.toPlainText()
                scene=ocr.view.scene();settings_before=settings.read_bytes() if settings.exists() else None
                host.menu.select('shipping');host.theme_choice.setCurrentIndex(1);host.menu.select('ocr');settle()
                check((tuple(ocr.view.words),tuple(ocr.original_words),set(ocr.view.selected),ocr.view.transform(),ocr.preview.toPlainText())==original,'theme and tab retain words selection zoom preview')
                check(ocr.view.scene() is scene,'theme never recreates OCR scene')
                check(app.palette()==palette,'workspace theme does not mutate application palette')
                check((settings.read_bytes() if settings.exists() else None)==settings_before,'theme choice does not write settings')
                cursor=ocr.preview.textCursor();cursor.select(QTextCursor.SelectionType.Document);ocr.preview.setTextCursor(cursor)
                copy_results=[];ocr.copy_status.connect(copy_results.append)
                try:
                    ocr.copy_preview_selection()
                    wait(lambda:bool(copy_results) or ocr.copy_pending_generation is None,'native original copy result')
                    try:
                        check(any('✓ 복사했습니다' in value for value in copy_results),
                              'native original copy reports success; '+ocr.status.text())
                    except AssertionError as exc:report['errors'].append(str(exc))
                finally:ocr.copy_status.disconnect(copy_results.append)
                try:check(app.clipboard().text()==original[-1],'native clipboard contains selected original text')
                except AssertionError as exc:report['errors'].append(str(exc))
                shot(host,'ocr-light')
                host.menu.select('shipping');shot(host,'shipping-light')
                host.theme_choice.setCurrentIndex(0)
                from uni_ui.design import COLORS
                check(bool(ocr.ocr_page.property('commonOCRDesign')) and
                      ocr.preview.palette().color(QPalette.ColorRole.Text).name().lower()==COLORS['text'].lower() and
                      ocr.preview.font().pixelSize()==18 and text_contrast(ocr.preview)>=4.5,
                      'approved common-light OCR preview retains 18px foreground and contrast after dark host selection')
                host.menu.select('ocr')
                ocr.open_settings();settle()
                ocr.shortcut_editor.setKeySequence(QKeySequence('Ctrl+F3'))
                check(not host.menu.select('shipping'),'existing settings dialog vetoes tab switch')
                check(ocr.shortcut_editor.keySequence()==QKeySequence('Ctrl+F3'),'settings draft remains intact')
                ocr.settings_dialog.reject();settle()
                for _ in range(3):host.menu.select('home');host.home.requested.emit('shipping');host.menu.select('ocr')
                check(ocr.ocr_page is original_ocr and composition.shipping is original_shipping and len(host.menu._pages)==3,'repeated navigation keeps one instance per module')
                # Real PDF input and page cache using the unchanged worker.
                ocr.start(str(fixtures/'scanned.pdf'),0);wait(lambda:not ocr.busy,'PDF first page')
                ocr.view.select([0]);ocr.view.zoom(1.2)
                pdf=(tuple(ocr.view.words),set(ocr.view.selected),ocr.view.transform())
                host.menu.select('shipping');host.menu.select('ocr')
                check((tuple(ocr.view.words),set(ocr.view.selected),ocr.view.transform())==pdf,'PDF page and selection persist across tabs')
                host.menu.select('shipping');host.showMaximized();settle();shot(host,'shipping-maximized')
                check(host.isMaximized(),'real maximize state')
                check(all(w.dashboard.rect().contains(card.geometry()) and
                          all(label.height()>=label.sizeHint().height() for label in (card.caption,card.value,card.hint) if label.isVisible())
                          for card in w.dashboard.cards.values()),'maximized dashboard captions counts and delivery hint remain unclipped after theme repolish')
                host.showNormal();host.resize(640,480);settle()
                check(host.width()==640 and host.height()==480,'640x480 minimum remains usable')
                for i,spec in enumerate(host.menu.specs):
                    QTest.mouseClick(host.menu.compact_button,Qt.MouseButton.LeftButton);settle()
                    menu=host.menu.compact_menu;action=host.menu.compact_actions[spec.key]
                    check(menu.isVisible() and menu.rect().contains(menu.actionGeometry(action)),'compact menu action reachable '+spec.key)
                    QTest.mouseClick(menu,Qt.MouseButton.LeftButton,pos=menu.actionGeometry(action).center());settle()
                    check(host.menu.current_key==spec.key,'compact menu actual click selects '+spec.key)
                host.menu.select('shipping')
                check(host.rect().contains(host.footer.geometry()),'footer remains visible in narrow window')
                shot(host,'shipping-narrow')
                host.menu.select('ocr');settle();shot(host,'ocr-narrow')
                check(ocr.tool_panel.height() <= 220 and ocr.preview.height() >=36,'OCR height budget uses actual page area')
                check(ocr.preview.viewport().height()>=ocr.preview.fontMetrics().height()+2*ocr.preview.document().documentMargin(),'minimum OCR preview fits a full original-text line')
                host.menu.select('journal');journal=composition.journal
                journal.todo.new_text.setText('미저장 할 일 · 탭 전환 보호')
                journal.tabs.setCurrentIndex(1)
                journal.entries.body.setPlainText('미저장 업무일지\n테마와 탭 전환으로 저장하거나 덮어쓰지 않습니다.')
                draft=journal.entries.body.toPlainText()
                journal_before=journal.store.connection.serialize()
                from jl_ui import RequestDialog
                from proof_ui import ProofDialog
                from proof_review_ui import ProofReviewDialog
                for theme_index,theme_name in enumerate(('dark','light')):
                    host.theme_choice.setCurrentIndex(theme_index)
                    for key in ('home','shipping','ocr','journal','calendar','reference'):
                        host.menu.select(key);host.resize(640,480);settle()
                        check(host.width()==640 and host.height()==480,'minimum window '+key+' '+theme_name)
                        shot(host,'unified-'+key+'-'+theme_name+'-narrow')
                        host.resize(1220,800);settle();shot(host,'unified-'+key+'-'+theme_name)
                    check(journal.entries.body.toPlainText()==draft and journal.todo.new_text.text()=='미저장 할 일 · 탭 전환 보호','journal drafts survive '+theme_name)
                    host.menu.select('shipping')
                    dialogs=(('editor',lambda:ShipmentEditor(store,store.get(records[0].id),w)),
                             ('jl',lambda:RequestDialog(store,store.get(records[0].id),w)),
                             ('proofs',lambda:ProofDialog(store,store.get(records[2].id),'receipt',w)),
                             ('proof-review',lambda:ProofReviewDialog(store,records[2].id,identifier,w)))
                    for name,create in dialogs:
                        dialog=create();dialog.show();settle()
                        try:
                            if name=='editor':
                                check(bool(dialog.property('uniDesignDialogRoot')),'editor keeps explicit high-visibility design')
                            else:
                                check(bool(dialog.property('commonAuxDesign')) and
                                      dialog.palette().color(QPalette.ColorRole.Window).name().lower()==COLORS['canvas'].lower(),
                                      'owned '+name+' keeps explicit common-light surface in '+theme_name)
                            if name=='editor':
                                from uni_ui.design import COLORS
                                check(dialog.request_date.known.palette().color(QPalette.ColorRole.WindowText).name().lower()==COLORS['text'].lower(),'editor checkbox readable high-visibility light in '+theme_name)
                            shot(dialog,'unified-'+name+'-'+theme_name)
                        finally:dialog.reject();dialog.deleteLater();settle()
                check(journal.store.connection.serialize()==journal_before,'presentation never saves journal drafts')
                if ocr.tray.available:
                    host.hide();ocr.tray.open_action.trigger();settle()
                    check(host.isVisible() and journal.entries.body.toPlainText()==draft,'native tray reopen retains journal draft')
                    check(icon_image(host.windowIcon())==icon_image(expected_icon),'tray reopen retains Workdori icon')
                check(len(host.menu._pages)==6,'all six module pages have one retained instance')
                journal.entries.body.setPlainText(journal.entries.original);journal.todo.new_text.clear()
                check([asdict(store.get(r.id)) for r in records]==baseline,'navigation and theme do not modify shipment or checklist')
                check(store.connection.execute('PRAGMA user_version').fetchone()[0]==10,'database remains format 10')
                check((settings.read_bytes() if settings.exists() else None)==preferences,'settings draft and theme leave persistent settings intact')
                keep['records']=baseline
            except Exception as exc: report['errors'].append(type(exc).__name__+': '+str(exc))
            finally:
                release.set()
                if editor is not None:
                    editor.inputs['customer'].setText(records[1].customer);editor.reject();w.editor=None
                if composition.ocr.settings_dialog is not None:composition.ocr.settings_dialog.reject()
                if composition.journal is not None:
                    composition.journal.todo.new_text.clear()
                    composition.journal.entries.body.setPlainText(composition.journal.entries.original)
                from work_calendar.probe import finish_verification
                finish_verification(app,composition,report)
        QTimer.singleShot(150,drive)
    try:
        code=launch(app,mode='menu',settings_store=HotkeySettings(root/'settings.ini'),database=root/'synthetic.sqlite3',
                    journal_path=root/'journal.sqlite3',calendar_path=root/'calendar.sqlite3',
                    enable_tray=True,guard_factory=Guard,show_errors=False,observer=observe,
                    startup_manager=WindowsStartup(backend=MemoryRun()))
        check(code==0,'owned runtime exits cleanly')
        if not report['errors']:
            reopened=ShippingStore(root/'synthetic.sqlite3')
            try:check([asdict(reopened.get(r['id'])) for r in keep['records']]==keep['records'],'repository reopens with original shipment data')
            finally:reopened.close()
    except Exception as exc:report['errors'].append(type(exc).__name__+': '+str(exc))
    report['passed']=not report['errors'] and bool(report['checks'])
    (root/'result.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    print(json.dumps({'passed':report['passed'],'checks':len(report['checks']),'errors':report['errors'],'output':str(root)},ensure_ascii=False),flush=True)
    return 0 if report['passed'] else 1
