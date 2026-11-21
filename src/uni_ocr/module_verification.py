"""Opt-in source/frozen module QA, using only a new isolated synthetic workspace."""
from contextlib import contextmanager
import ctypes
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time
from uuid import uuid4

from PIL import Image, ImageDraw, ImageFont
from PySide6.QtCore import Qt, QTimer, QPoint, QRect
from PySide6.QtGui import QKeySequence, QTextCursor
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox, QDialogButtonBox
from hotkey_settings import HotkeySettings
from windows_startup import WindowsStartup
from module_launcher import run as launch
from smoke import create_fixtures


class MemoryRun:
    def __init__(self): self.value = None
    def read(self): return self.value
    def write(self, value): self.value = value


class Probe:
    def __init__(self, application, root, mode, namespace):
        self.app, self.root, self.mode, self.namespace = application, root, mode, namespace
        self.checks, self.errors, self.children = [], [], []
        self.expected = {}

    def check(self, condition, name):
        self.checks.append({'name': name, 'passed': bool(condition)})
        if not condition:
            raise AssertionError(name)

    def wait(self, predicate, name, timeout=40):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            self.app.processEvents()
            if predicate():
                return
            # qWait processes Qt events while retaining Python execution in
            # this nested QA callback. Explicitly yield the GIL so the Python
            # worker can finish lazy model imports and emit its result.
            time.sleep(.01)
        import faulthandler
        with (self.root / 'timeout-trace.txt').open('w', encoding='utf-8') as stream:
            faulthandler.dump_traceback(file=stream)
        self.errors.append({'stage': name, 'busy': self.module.ocr.busy,
            'has_document': self.module.ocr.worker.document is not None,
            'has_engine': self.module.ocr.worker.ocr is not None,
            'status': self.module.ocr.status.text()})
        raise AssertionError('Timeout: ' + name)

    @contextmanager
    def answer(self, standard):
        timer = QTimer(self.module.host)
        timer.setInterval(10)
        clicked = []
        def click():
            dialog = QApplication.activeModalWidget()
            if isinstance(dialog, QMessageBox) and dialog.button(standard) is not None:
                clicked.append(True)
                QTest.mouseClick(dialog.button(standard), Qt.MouseButton.LeftButton)
        timer.timeout.connect(click)
        timer.start()
        try:
            yield clicked
        finally:
            timer.stop()
            timer.deleteLater()

    def observe(self, module, guard):
        self.module, self.guard = module, guard
        QTimer.singleShot(0, self.steps)

    def steps(self):
        module, ocr = self.module, self.module.ocr
        try:
            self.check(ocr.tray.available and ocr.capture_hotkey.registered, 'native tray and default global shortcut available')
            self.check('app' not in sys.modules and 'shipping_app' not in sys.modules, 'legacy whole windows not imported')
            if self.mode == 'ocr':
                self.check(all(name not in sys.modules for name in ('uni_data', 'shipping_ui', 'workdori_app')),
                           'standalone OCR has no data, shipping or menu imports')
            ocr.start(str(self.root / 'fixtures/sample.png'), 0)
            self.wait(lambda: not ocr.busy, 'initial OCR')
            self.check({'Hello', '한국어', '123'}.issubset({word.text for word in ocr.view.words}), 'actual local Korean and English recognition')
            original = tuple(ocr.view.words)
            self.check(original == ocr.original_words, 'first OCR words preserved')
            index = next(i for i, word in enumerate(ocr.view.words) if word.text == 'Hello')
            ocr.view.fit_page()
            self.app.processEvents()
            point = ocr.view.mapFromScene(ocr.view.polygons[index].boundingRect().center())
            QTest.mouseDClick(ocr.view.viewport(), Qt.MouseButton.LeftButton, pos=point)
            self.wait(lambda: self.app.clipboard().text() == 'Hello', 'double click copy')
            self.check(ocr.preview.toPlainText() == 'Hello', 'double click original preview')
            cursor = ocr.preview.textCursor()
            cursor.setPosition(1)
            cursor.setPosition(4, QTextCursor.MoveMode.KeepAnchor)
            ocr.preview.setTextCursor(cursor)
            QTest.keyClick(ocr.preview, Qt.Key.Key_C, Qt.KeyboardModifier.ControlModifier)
            self.wait(lambda: self.app.clipboard().text() == 'ell', 'partial preview copy')
            self.check(tuple(ocr.view.words) == original, 'partial copy leaves OCR original unchanged')
            mime = self.app.clipboard().mimeData()
            self.check(bytes(mime.data('application/x-qt-windows-mime;value="CanIncludeInClipboardHistory"')) == b'\0'*4,
                       'protected clipboard flags retained')
            self.settings_and_duplicate()
            self.pdf_and_region()
            if self.mode != 'ocr':
                self.shipping_flow()
                self.proof_flow()
            self.capture_from_tray()
            self.module.host.grab().save(str(self.root / 'assembled.png'))
            self.check(True, 'owned synthetic window rendered')
        except Exception as exc:
            self.errors.append({'type': type(exc).__name__, 'message': str(exc)})
        finally:
            for child in self.children:
                if child.poll() is None:
                    child.terminate()
                    child.wait(timeout=10)
            for dialog in (ocr.settings_dialog, ocr.numeric_dialog, ocr.region_dialog):
                if dialog is not None:
                    dialog.reject()
            with self.answer(QMessageBox.StandardButton.Discard):
                module.request_exit()

    def settings_and_duplicate(self):
        module, ocr = self.module, self.module.ocr
        ocr.open_settings()
        dialog = ocr.settings_dialog
        ocr.shortcut_editor.setKeySequence(QKeySequence('Ctrl+Shift+F4'))
        previous = module.host.reopen_window
        reopened = []
        def reopen():
            reopened.append(True)
            previous()
        module.host.reopen_window = reopen
        command = [sys.executable]
        if not getattr(sys, 'frozen', False):
            command.append(str(Path(__file__).with_name('workdori_entry.py')))
        command += ['--module', self.mode, '--settings', str(self.root / 'settings.ini'),
                    '--namespace', self.namespace, '--no-tray']
        if self.mode != 'ocr':
            command += ['--database', str(self.root / 'shipments.sqlite3'),
                        '--journal-database', str(self.root/'journal.sqlite3'),
                        '--calendar-database', str(self.root/'calendar.sqlite3')]
        child = subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.children.append(child)
        self.wait(lambda: child.poll() is not None and bool(reopened), 'duplicate activation', 30)
        self.check(child.returncode == 0, 'duplicate executable exits without a second runtime')
        self.check(ocr.settings_dialog is dialog and ocr.shortcut_editor.keySequence().toString() == 'Ctrl+Shift+F4',
                   'duplicate activation preserves unsaved settings input')
        self.check(not ocr.settings_store.path.exists(), 'duplicate activation does not save unapproved settings')
        module.host.reopen_window = previous
        dialog.reject()
        ocr.open_settings()
        ocr.shortcut_editor.setKeySequence(QKeySequence('Ctrl+Shift+F3'))
        QTest.mouseClick(ocr.shortcut_save_button, Qt.MouseButton.LeftButton)
        self.check(ocr.settings_dialog is None and ocr.capture_sequence == 'Ctrl+Shift+F3' and ocr.capture_hotkey.registered,
                   'settings change registers and saves global shortcut')

    def pdf_and_region(self):
        ocr = self.module.ocr
        ocr.start(str(self.root / 'fixtures/scanned.pdf'), 0)
        self.wait(lambda: not ocr.busy, 'PDF page zero')
        ocr.view.select([0])
        ocr.view.zoom(1.2)
        before = tuple(ocr.view.words), set(ocr.view.selected), ocr.view.transform()
        ocr.go(1)
        self.wait(lambda: not ocr.busy, 'PDF page one')
        self.check(ocr.current_page == 1 and 'Second' in [word.text for word in ocr.view.words], 'multi-page PDF recognition')
        ocr.go(0)
        self.wait(lambda: not ocr.busy, 'PDF restored page')
        self.check(before == (tuple(ocr.view.words), set(ocr.view.selected), ocr.view.transform()), 'page OCR zoom and selection restored')
        original = tuple(ocr.view.words)
        ocr.start_region((70, 200, 470, 290))
        self.wait(lambda: ocr.region_dialog is not None, 'region comparison')
        dialog = ocr.region_dialog
        QTest.mouseClick(dialog.copy_before, Qt.MouseButton.LeftButton)
        self.wait(lambda: self.app.clipboard().text() == dialog.before_text, 'region original copy')
        dialog.reject()
        self.check(tuple(ocr.view.words) == original, 'region comparison cancel preserves page words')

    def shipping_flow(self):
        from shipping_store import Shipment, Item
        from shipping_ui import ShipmentEditor
        from request_document import SourceInput
        from jl_ui import CompanySelection
        module = self.module
        store, page, workspace = module.store, module.shipping, module.shipping.workspace
        saved = store.save(Shipment(customer='합성 검증 거래처', shipping_company='jiwoo', request_date='2026-11-10',
            items=[Item('합성 품목', '12', '박스', '규격', '비고')], special='합성 특이사항 원문'))
        module.reveal_shipping()
        workspace.focus_registered(saved)
        row = workspace.detail.task_rows[saved.tasks[0].id]
        workspace.detail.ensureWidgetVisible(row)
        self.app.processEvents()
        QTest.mouseClick(row, Qt.MouseButton.LeftButton, pos=QPoint(max(35, row.width()//2), row.height()//2))
        self.check(store.get(saved.id).tasks[0].state == 'done', 'whole checklist row click saves completion')
        editor = ShipmentEditor(store, store.get(saved.id), workspace)
        workspace.editor = editor
        editor.open()
        editor.inputs['customer'].setText('미저장 합성 입력')
        with self.answer(QMessageBox.StandardButton.Cancel) as clicked:
            module.request_exit()
        self.check(bool(clicked) and editor.isVisible() and not module.ocr.exit_requested and self.guard.accepting,
                   'unsaved editor veto preserves instance handoff and worker')
        self.check(store.get(saved.id).customer == '합성 검증 거래처', 'veto does not write edited data')
        with self.answer(QMessageBox.StandardButton.Discard):
            editor.reject()
        workspace.editor = None
        editor.deleteLater()
        image = Image.new('RGB', (1600, 1000), 'white')
        draw = ImageDraw.Draw(image)
        font = ImageFont.truetype('C:/Windows/Fonts/malgun.ttf', 44)
        for i, text in enumerate(('출고요청', '거래처: 합성상사', '요청일: 2026-11-10',
                                  '하차일: 2026-11-11', '품목: 합성품목 수량: 12 단위: 박스')):
            draw.text((80, 70+i*130), text, font=font, fill='black')
        path = self.root / 'synthetic-request.png'
        image.save(path)
        timer = QTimer(module.host)
        timer.setInterval(20)
        selected = []
        deadline = time.monotonic()+30
        def choose():
            dialog = page.request_dialog
            if isinstance(dialog, CompanySelection):
                for control in dialog.choices:
                    control.setCurrentIndex(control.findData('jiwoo'))
                selected.append(True)
                QTest.mouseClick(dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Ok), Qt.MouseButton.LeftButton)
            elif time.monotonic() > deadline and dialog is not None:
                dialog.reject()
        timer.timeout.connect(choose)
        timer.start()
        try:
            page.import_requests((SourceInput(path=str(path)),))
        finally:
            timer.stop()
        self.check(bool(selected) and len(store.list()) == 2 and store.pending_intake_count() == 1,
                   'actual request OCR company selection and automatic registration')
        registered = store.get(workspace.selected_id)
        packet = store.request_evidence(registered.id)['packet']
        self.check(packet.sources[0].data == path.read_bytes() and bool(packet.sources[0].pages[0].words),
                   'registered request bytes and original OCR archived')
        self.expected = {'id': saved.id, 'task_id': saved.tasks[0].id, 'registered_id': registered.id}

    def proof_flow(self):
        from proof_ui import ProofDialog
        from PySide6.QtCore import QProcess
        from proof_review_ui import ProofReviewDialog
        from proof_files import load
        from uni_data import proof_review,proof_storage,delivery_storage
        from shipping_store import Shipment,Item
        store=self.module.store;workspace=self.module.shipping.workspace
        record=store.get(self.expected['id'])
        image=Image.new('RGB',(1200,650),'white');draw=ImageDraw.Draw(image)
        font=ImageFont.truetype('C:/Windows/Fonts/malgun.ttf',34)
        for i,text in enumerate(('인수증','거래처: 합성 검증 거래처','품목명: 합성 품목 | 규격: 규격 | 수량: 12 | 단위: 박스','납품일: 2026-11-10')):
            draw.text((30,30+i*100),text,font=font,fill='black')
        paths=[self.root/'synthetic-proof.png',self.root/'synthetic-proof.jpg',self.root/'synthetic-proof.pdf']
        image.save(paths[0]);image.save(paths[1]);image.save(paths[2],'PDF',save_all=True,append_images=[image],resolution=150)
        ids=[]
        for path,kind in zip(paths,('delivery_receipt','statement','pallet_slip')):
            ids.extend(proof_storage.add(store,record,kind,[load(path)]))
        manager=ProofDialog(store,record,'receipt',workspace,on_saved=lambda _:workspace.refresh())
        manager.show();self.app.processEvents()
        try:
            manager.ocr.enqueue(ids[:1])
            self.wait(lambda:manager.ocr.process is not None and manager.ocr.process.state()==QProcess.ProcessState.Running,'proof subprocess start')
            manager.ocr.process.kill()
            self.wait(lambda:not manager.ocr.running,'proof child exit containment')
            self.check(proof_review.read(store,record.id,ids[0])['state']=='failed' and self.module.ocr.thread.isRunning(),
                       'proof child unexpected termination is isolated from application and existing OCR')
            manager.ocr.enqueue(ids)
            self.wait(lambda:manager.ocr.process is not None,'proof retry starts')
            self.wait(lambda:not manager.ocr.running,'three proof OCR jobs finish')
            values=[proof_review.read(store,record.id,identifier) for identifier in ids]
            self.check(all(v['state']=='ready' and v['raw']['offline'] for v in values),'receipt statement and pallet slip OCR results separately stored offline')
            self.check([len(v['raw']['pages']) for v in values]==[1,1,2],'multi-page proof PDF keeps separate pages')
            self.check(all(proof_review.original(store,record.id,identifier).data==path.read_bytes() for identifier,path in zip(ids,paths)),
                       'proof original files preserved through child failure retry and OCR')
            self.check(all(task.state==old.state for task,old in zip(store.get(record.id).tasks,record.tasks)),
                       'proof OCR never auto-completes checklist')
            manager.resize(min(640,manager.screen().availableGeometry().width()-24),480);self.app.processEvents()
            for control in (manager.review_button,manager.retry_button,manager.stop_button,manager.remove_button):
                scroll=getattr(manager,'_aux_scroll',None)
                if scroll is not None:
                    scroll.ensureWidgetVisible(control);self.app.processEvents()
                    self.check(scroll.viewport().rect().contains(QRect(control.mapTo(scroll.viewport(),QPoint()),control.size())),
                               'scrolled proof manager control fully inside viewport: '+control.text())
                self.check(manager.rect().contains(control.mapTo(manager,control.rect().bottomRight())),'proof manager control remains visible: '+control.text())
            manager.grab().save(str(self.root/'proof-manager.png'))
            review=ProofReviewDialog(store,record.id,ids[0],manager);review.show();self.app.processEvents()
            try:
                self.check(bool(review.raw.toPlainText()) and bool(review.view.words),'proof original image and selectable raw OCR visible')
                review.raw.selectAll();review.raw.copy()
                self.wait(lambda:self.app.clipboard().text()==review.raw.toPlainText(),'proof original copy')
                self.check(bool(self.app.clipboard().text()),'proof raw OCR copy uses shared protected writer')
                review.note.setPlainText('합성 원본 대조 확인')
                with self.answer(QMessageBox.StandardButton.Yes):review.confirm()
                self.check(bool(proof_review.read(store,record.id,ids[0])['verified_at']),'explicit human proof review and timestamp persisted')
                review.grab().save(str(self.root/'proof-review.png'))
            finally:review.note.clear();review.reject();review.deleteLater()
            for identifier in ids[1:]:
                data=proof_review.read(store,record.id,identifier)
                proof_review.confirm(store,record,identifier,expected=data['expected_key'],run=data['run_id'],revision=data['file_revision'])
            proof_storage.set_pallet(store,record,'no',0)
            delivery_storage.set_completed(store,record,True,0)
            self.check(not proof_review.summaries(store)[record.id]['warning'],'resolved delivered proof removes warning without changing checklist')
            missing=store.save(Shipment(customer='합성 증빙 미첨부',shipping_company='jiwoo',request_date='2026-11-10'))
            proof_storage.set_pallet(store,missing,'no',0);delivery_storage.set_completed(store,missing,True,0)
            workspace.refresh();workspace.proof_queue_button.click()
            self.check(len(workspace.rows)==1 and workspace.rows[0]['id']==missing.id and workspace.rows[0]['proof_status']['warning'],
                       'global proof count opens paginated missing-evidence inquiry for the correct shipment')
            self.check('증빙 확인 필요' in workspace.detail.proof_attention.text(),'proof reason remains visible in detail')
            workspace.grab().save(str(self.root/'proof-warning.png'))
            self.expected.update(proof_ship=record.id,proof_id=ids[0],proof_sha=hashlib.sha256(paths[0].read_bytes()).hexdigest())
        finally:
            manager.reject();manager.deleteLater();self.app.processEvents()

    def capture_from_tray(self):
        from screen_capture import WindowsCapture
        from capture_verification import FixturePanel, fixture_image
        from qa_capture_input import CaptureTestInput
        from clipboard_image import image_from_clipboard
        ocr, host = self.module.ocr, self.module.host
        snapshot = ocr.path, tuple(ocr.view.words), set(ocr.view.selected)
        backend = WindowsCapture()
        screen = self.app.primaryScreen()
        monitor = next(m for m in backend.monitors() if m.name == backend.screen_name(screen))
        panel = FixturePanel(screen, monitor)
        panel.show()
        panel.raise_()
        self.app.processEvents()
        try:
            host.close()
            self.check(not host.isVisible() and ocr.thread.isRunning() and ocr.capture_hotkey.registered,
                       'close hides to tray without losing worker or shortcut')
            user = backend.user
            user.keybd_event.argtypes = [ctypes.c_ubyte, ctypes.c_ubyte, ctypes.c_ulong, ctypes.c_size_t]
            for key in (0x11, 0x10, 0x72): user.keybd_event(key, 0, 0, 0)
            for key in (0x72, 0x10, 0x11): user.keybd_event(key, 0, 2, 0)
            self.wait(lambda: ocr.capture_session is not None and bool(ocr.capture_session.overlays), 'hidden global shortcut capture')
            QTest.keyClick(ocr.capture_session.overlays[0], Qt.Key.Key_Escape)
            self.wait(lambda: ocr.capture_session is None, 'capture Esc cancel')
            self.check(snapshot == (ocr.path, tuple(ocr.view.words), set(ocr.view.selected)) and host.isVisible(),
                       'global capture cancel preserves original and restores host')
            ocr.begin_capture()
            self.wait(lambda: ocr.capture_session is not None and bool(ocr.capture_session.overlays), 'capture overlay')
            session = ocr.capture_session
            user.SetPhysicalCursorPos.argtypes = [ctypes.c_int, ctypes.c_int]
            user.SetPhysicalCursorPos.restype = ctypes.c_int
            user.mouse_event.argtypes = [ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_size_t]
            driver = CaptureTestInput(user, backend.cursor, self.app.processEvents,
                lambda predicate: self.wait(predicate, 'physical capture input', 10))
            l, t, r, b = monitor.bounds
            driver.drag(session, (l+80, t+80), (l+800, t+300))
            self.wait(lambda: ocr.capture_session is None and not ocr.busy, 'captured OCR')
            expected = fixture_image((r-l, b-t)).crop((80, 80, 800, 300))
            self.check(ocr.worker.source_image.size == (720, 220) and ocr.worker.source_image.tobytes() == expected.tobytes(),
                       'native capture pixels and OCR coordinate dimensions identical')
            self.check(image_from_clipboard(self.app.clipboard()).tobytes() == expected.tobytes(), 'captured image available for Ctrl+V')
            self.check('Hello' in [word.text for word in ocr.view.words], 'captured image recognized offline')
        finally:
            if ocr.capture_session is not None:
                ocr.capture_session.finish(None, '검사 취소')
            panel.close()
            panel.deleteLater()
        self.module.reveal_shipping() if self.mode != 'ocr' else None


def install_test_guard(root):
    """Deny any accidental default-path database access in this opt-in probe."""
    root=Path(root).resolve()
    def audit(event,args):
        if event in ('socket.connect','socket.connect_ex','socket.getaddrinfo','socket.bind','socket.sendto'):
            raise PermissionError('Module verification is offline')
        if event.startswith(('winreg.CreateKey','winreg.SetValue','winreg.Delete')):
            raise PermissionError('Module verification never writes system startup settings')
        if event=='sqlite3.connect' and str(args[0])!=':memory:':
            value=str(args[0])
            if value.startswith('file:'):
                from urllib.parse import unquote,urlsplit
                value=unquote(urlsplit(value).path).lstrip('/')
            if not Path(value).resolve().is_relative_to(root):raise PermissionError('Database outside owned module verification')
    sys.addaudithook(audit)


def run(application, destination, mode):
    root = Path(destination).resolve()
    if root.exists():
        raise ValueError('Verification requires a new empty destination')
    root.mkdir(parents=True)
    install_test_guard(root)
    create_fixtures(root / 'fixtures')
    namespace = 'VerifyModules-' + uuid4().hex[:20]
    probe = Probe(application, root, mode, namespace)
    code = 1
    try:
        code = launch(application, mode=mode, settings_store=HotkeySettings(root / 'settings.ini'),
            database=root / 'shipments.sqlite3' if mode != 'ocr' else None, enable_tray=True,
            namespace=namespace, startup_manager=WindowsStartup(backend=MemoryRun()), observer=probe.observe,
            show_errors=False,journal_path=root/'journal.sqlite3',calendar_path=root/'calendar.sqlite3')
        probe.check(HotkeySettings(root / 'settings.ini').load()[0] == 'Ctrl+Shift+F3', 'shortcut persists after runtime shutdown')
        if mode != 'ocr' and probe.expected:
            from shipping_store import ShippingStore
            with_store = ShippingStore(root / 'shipments.sqlite3')
            try:
                record = with_store.get(probe.expected['id'])
                probe.check(record.customer == '합성 검증 거래처' and record.tasks[0].state == 'done', 'shipping data and completion survive reopen')
                probe.check(with_store.has_request(probe.expected['registered_id']), 'archived original accessible after reopen')
                if 'proof_id' in probe.expected:
                    from uni_data import proof_review
                    proof=proof_review.read(with_store,probe.expected['proof_ship'],probe.expected['proof_id'])
                    probe.check(bool(proof['verified_at']) and bool(proof['raw']) and len(proof['runs'])==2,'proof OCR human confirmation and earlier failed run survive reopening')
                    probe.check(proof_review.warning_count(with_store)==1,'unresolved proof warning survives reopening')
            finally:
                with_store.close()
    except Exception as exc:
        probe.errors.append({'type': type(exc).__name__, 'message': str(exc)})
    required = {'ocr': 22, 'shipping': 28, 'menu': 28}[mode]
    passed = (code == 0 and not probe.errors and len(probe.checks) >= required
              and all(item['passed'] for item in probe.checks))
    result = {'passed': passed, 'mode': mode, 'frozen': bool(getattr(sys, 'frozen', False)),
        'qt_scale': __import__('os').environ.get('QT_SCALE_FACTOR', '1'), 'checks': probe.checks,
        'errors': probe.errors, 'business_database_used': False, 'offline': True}
    (root / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    return 0 if passed else 1
