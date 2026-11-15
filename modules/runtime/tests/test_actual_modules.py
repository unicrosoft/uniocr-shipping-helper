from dataclasses import asdict
import sys
import pytest
from PySide6.QtCore import QDate, Qt
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import QMainWindow
from PySide6.QtTest import QTest
from conftest import wait


@pytest.mark.parametrize('mode', [
    pytest.param('ocr', marks=pytest.mark.ocr_module),
    pytest.param('shipping', marks=pytest.mark.shipping_module),
    pytest.param('menu', marks=pytest.mark.menu_integration),
])
def test_real_worker_ocr_selection_copy_and_shutdown_in_each_host(qapp, assembled, samples, mode):
    module = assembled(mode)
    ocr = module.ocr
    assert not isinstance(ocr, QMainWindow) and not isinstance(ocr.ocr_page, QMainWindow)
    ocr.start(str(samples / 'sample.png'), 0)
    wait(qapp, lambda: not ocr.busy)
    assert {'한국어', 'Hello', '123'}.issubset({word.text for word in ocr.view.words})
    assert tuple(ocr.view.words) == ocr.original_words
    ocr.view.select([0])
    ocr.copy_selection()
    wait(qapp, lambda: '복사했습니다' in ocr.status.text())
    from PySide6.QtWidgets import QApplication
    assert QApplication.clipboard().text() == ocr.view.selected_text()
    if mode == 'menu':
        assert module.host.menu.current_key == 'ocr'
        assert module.host.menu.select('shipping')
        assert module.host.menu.select('ocr')
        assert ocr.view.selected and ocr.preview.toPlainText()
    elif mode == 'shipping':
        assert module.stack.currentWidget() is ocr.ocr_page
        module.reveal_shipping()
        assert module.stack.currentWidget() is module.shipping
        module.reveal_ocr()
        assert module.stack.currentWidget() is ocr.ocr_page
    assert 'app' not in sys.modules and 'shipping_app' not in sys.modules


@pytest.mark.ocr_module
def test_real_pdf_page_cache_in_standalone_module(qapp, assembled, samples):
    module = assembled('ocr')
    ocr = module.ocr
    ocr.start(str(samples / 'scanned.pdf'), 0)
    wait(qapp, lambda: not ocr.busy)
    ocr.view.select([0])
    ocr.view.zoom(1.2)
    before = tuple(ocr.view.words), set(ocr.view.selected), ocr.view.transform()
    ocr.go(1)
    wait(qapp, lambda: not ocr.busy)
    assert ocr.current_page == 1 and 'Second' in [word.text for word in ocr.view.words]
    ocr.go(0)
    wait(qapp, lambda: not ocr.busy)
    assert before == (tuple(ocr.view.words), set(ocr.view.selected), ocr.view.transform())


@pytest.mark.menu_integration
def test_settings_unsaved_input_survives_activation_and_blocks_navigation(qapp, assembled):
    module = assembled()
    module.host.menu.select('ocr')
    ocr = module.ocr
    ocr.open_settings()
    dialog = ocr.settings_dialog
    ocr.shortcut_editor.setKeySequence(QKeySequence('Ctrl+Shift+F4'))
    module.host.reopen_window()
    assert ocr.settings_dialog is dialog
    assert ocr.shortcut_editor.keySequence().toString() == 'Ctrl+Shift+F4'
    assert not module.host.menu.select('shipping')
    assert not ocr.settings_store.path.exists()
    QTest.keyClick(dialog, Qt.Key.Key_Escape)
    qapp.processEvents()
    assert ocr.settings_dialog is None
    assert module.host.menu.select('shipping')


@pytest.mark.shipping_module
def test_saved_shipping_checklist_reopens_after_ocr_navigation(qapp, assembled):
    from shipping_store import Shipment, Item
    module = assembled('shipping')
    store = module.store
    saved = store.save(Shipment(customer='합성 고객', shipping_company='jiwoo', request_date='2026-11-10',
        loading_date='2026-11-10',
        items=[Item('검증 품목', '12', '박스', '규격', '비고')]))
    module.reveal_shipping()
    workspace = module.shipping.workspace
    workspace.day.setDate(QDate(2026, 11, 10))
    workspace.refresh()  # Today may already be 11/10; setDate then emits no dateChanged signal.
    # The current calendar is schedule-based, not request-date-based.
    assert [row['id'] for row in workspace.rows] == [saved.id]
    assert workspace.current is not None and workspace.current.id == saved.id
    toggle = workspace.detail.task_toggles[saved.tasks[0].id]
    QTest.mouseClick(toggle, Qt.MouseButton.LeftButton)
    wait(qapp, lambda: store.get(saved.id).tasks[0].state == 'done')
    assert store.get(saved.id).tasks[0].state == 'done'
    before = asdict(store.get(saved.id))
    module.reveal_ocr()
    module.reveal_shipping()
    assert module.stack.currentWidget() is module.shipping
    assert asdict(store.get(saved.id)) == before
    assert [row['id'] for row in workspace.rows] == [saved.id]
    module.request_exit()
    wait(qapp, lambda: not module.ocr.thread.isRunning())
    assert asdict(store.get(saved.id)) == before  # Borrowed store remains usable.


@pytest.mark.shipping_module
def test_request_only_hidden_row_cannot_change_unselected_checklist(qapp, assembled):
    from shipping_store import Shipment
    module = assembled('shipping')
    workspace = module.shipping.workspace
    saved = module.store.save(Shipment(customer='합성 일정 미정',shipping_company='jiwoo',request_date='2026-11-10'))
    workspace.day.setDate(QDate(2026,11,10));workspace.refresh()
    assert workspace.current is None and not workspace.rows
    before = module.store.connection.serialize()
    workspace.on_task_change(saved.id,saved.tasks[0].id,'done')
    assert module.store.connection.serialize() == before
    assert module.store.get(saved.id).loading_date == ''
    assert module.store.get(saved.id).tasks[0].state == 'pending'


@pytest.mark.ocr_module
def test_region_comparison_copy_uses_controller_port_and_cancel_keeps_original(qapp, assembled, samples):
    from dataclasses import replace
    from region import RegionResult, box
    from PySide6.QtWidgets import QApplication
    module = assembled('ocr')
    ocr = module.ocr
    ocr.start(str(samples / 'sample.png'), 0)
    wait(qapp, lambda: not ocr.busy)
    before = tuple(ocr.view.words)
    original = ocr.original_words
    result = RegionResult(box(before[0]), (replace(before[0], text='검토 후보'),), frozenset({0}))
    ocr.region_loaded(result)
    dialog = ocr.region_dialog
    assert dialog is not None and not ocr.may_leave()
    QTest.mouseClick(dialog.copy_candidate, Qt.MouseButton.LeftButton)
    wait(qapp, lambda: QApplication.clipboard().text() == '검토 후보')
    assert '복사했습니다' in dialog.notice.text()
    QTest.mouseClick(dialog.copy_before, Qt.MouseButton.LeftButton)
    wait(qapp, lambda: QApplication.clipboard().text() == dialog.before_text)
    dialog.reject()
    qapp.processEvents()
    assert ocr.region_dialog is None
    assert tuple(ocr.view.words) == before and ocr.original_words == original


@pytest.mark.menu_integration
def test_editor_veto_prevents_exit_before_stopping_instance_handoff(qapp, assembled):
    from shipping_store import Shipment
    module = assembled()
    saved = module.store.save(Shipment(customer='원래 거래처', shipping_company='jiwoo'))
    workspace = module.shipping.workspace
    from shipping_ui import ShipmentEditor
    editor = ShipmentEditor(module.store, module.store.get(saved.id), workspace)
    workspace.editor = editor
    editor.open()
    qapp.processEvents()
    editor.inputs['customer'].setText('미저장 입력')
    # The real editor's unsaved decision is covered by the module UI suite.
    # Simulate choosing "continue editing" without an unattended modal prompt.
    reject = editor.reject
    editor.reject = lambda: None
    class Guard:
        stopped = False
        def stop_accepting(self): self.stopped = True
    guard = Guard()
    module.ocr.instance_guard = guard
    try:
        module.ocr.request_exit()  # Same command used by the tray.
        assert not module.ocr.exit_requested and not guard.stopped
        assert module.ocr.thread.isRunning() and editor.isVisible()
        assert editor.inputs['customer'].text() == '미저장 입력'
        assert module.store.get(saved.id).customer == '원래 거래처'
    finally:
        editor.reject = reject
        editor.inputs['customer'].setText('원래 거래처')
        editor.reject()
        workspace.editor = None
        editor.deleteLater()
        module.ocr.instance_guard = None


@pytest.mark.ocr_module
def test_worker_region_delivery_runs_only_on_gui_thread(qapp, assembled, samples, monkeypatch):
    from PySide6.QtCore import QThread
    module = assembled('ocr')
    ocr = module.ocr
    delivered = []
    loaded = ocr.loaded
    region_loaded = ocr.region_loaded
    def receive_page(payload):
        delivered.append(('page', QThread.currentThread()))
        loaded(payload)
    def receive_region(payload):
        delivered.append(('region', QThread.currentThread()))
        region_loaded(payload)
    monkeypatch.setattr(ocr, 'loaded', receive_page)
    monkeypatch.setattr(ocr, 'region_loaded', receive_region)
    ocr.start(str(samples / 'sample.png'), 0)
    wait(qapp, lambda: not ocr.busy)
    before = tuple(ocr.view.words)
    ocr.start_region((70, 200, 470, 290))
    wait(qapp, lambda: ocr.region_dialog is not None)
    assert [kind for kind, _ in delivered] == ['page', 'region']
    assert all(thread == qapp.thread() for _, thread in delivered)
    assert ocr.worker.thread() != qapp.thread()
    ocr.region_dialog.reject()
    qapp.processEvents()
    assert tuple(ocr.view.words) == before


@pytest.mark.menu_integration
@pytest.mark.native_capture
def test_menu_capture_cancel_and_native_pixels_keep_shipping_data(qapp, native_capture_environment, assembled, samples):
    import ctypes
    from capture_verification import FixturePanel, fixture_image
    from screen_capture import WindowsCapture
    from qa_capture_input import CaptureTestInput
    from clipboard_image import image_from_clipboard
    module = assembled()
    ocr = module.ocr
    ocr.start(str(samples / 'sample.png'), 0)
    wait(qapp, lambda: not ocr.busy)
    ocr.view.select([0])
    original = ocr.path, tuple(ocr.view.words), set(ocr.view.selected)
    rows = module.store.list()
    assert module.host.menu.select('shipping')
    backend = WindowsCapture()
    screen = qapp.primaryScreen()
    monitor = next(m for m in backend.monitors() if m.name == backend.screen_name(screen))
    fixture = FixturePanel(screen, monitor)
    fixture.show()
    fixture.raise_()
    qapp.processEvents()
    try:
        ocr.begin_capture()
        wait(qapp, lambda: ocr.capture_session is not None and bool(ocr.capture_session.overlays))
        assert not module.host.isVisible()
        QTest.keyClick(ocr.capture_session.overlays[0], Qt.Key.Key_Escape)
        wait(qapp, lambda: ocr.capture_session is None)
        assert module.host.isVisible() and module.host.menu.current_key == 'shipping'
        assert original == (ocr.path, tuple(ocr.view.words), set(ocr.view.selected))
        ocr.begin_capture()
        wait(qapp, lambda: ocr.capture_session is not None and bool(ocr.capture_session.overlays))
        session = ocr.capture_session
        user = backend.user
        user.SetPhysicalCursorPos.argtypes = [ctypes.c_int, ctypes.c_int]
        user.SetPhysicalCursorPos.restype = ctypes.c_int
        user.mouse_event.argtypes = [ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong,
                                    ctypes.c_ulong, ctypes.c_size_t]
        driver = CaptureTestInput(user, backend.cursor, qapp.processEvents,
                                  lambda predicate: wait(qapp, predicate, 10))
        l, t, r, b = monitor.bounds
        driver.drag(session, (l+80, t+80), (l+800, t+300))
        wait(qapp, lambda: ocr.capture_session is None and not ocr.busy)
        assert module.host.menu.current_key == 'ocr'
        assert ocr.worker.source_image.size == (720, 220)
        expected = fixture_image((r-l, b-t)).crop((80, 80, 800, 300))
        assert ocr.worker.source_image.tobytes() == expected.tobytes()
        assert image_from_clipboard(qapp.clipboard()).tobytes() == expected.tobytes()
        assert 'Hello' in [word.text for word in ocr.view.words]
        assert module.store.list() == rows
    finally:
        if ocr.capture_session is not None:
            ocr.capture_session.finish(None, '검사 취소')
        fixture.close()
        fixture.deleteLater()


@pytest.mark.menu_integration
def test_actual_request_ocr_company_selection_registers_original_in_calendar(qapp, assembled, tmp_path):
    import time
    from PIL import Image, ImageDraw, ImageFont
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QDialogButtonBox
    from request_document import SourceInput
    from jl_ui import CompanySelection
    module = assembled()
    image = Image.new('RGB', (1600, 1000), 'white')
    draw = ImageDraw.Draw(image)
    font = ImageFont.truetype('C:/Windows/Fonts/malgun.ttf', 44)
    for line, text in enumerate(('출고요청', '거래처: 합성상사', '요청일: 2026-11-10',
                                 '하차일: 2026-11-11', '품목: 합성품목 수량: 12 단위: 박스')):
        draw.text((80, 70 + line*130), text, font=font, fill='black')
    source = tmp_path / 'synthetic-request.png'
    image.save(source)
    original = source.read_bytes()
    timer = QTimer(module.host)
    timer.setInterval(20)
    deadline = time.monotonic() + 20
    observation = {'selected': False, 'timed_out': False}
    def choose():
        dialog = module.shipping.request_dialog
        if isinstance(dialog, CompanySelection):
            for control in dialog.choices:
                control.setCurrentIndex(control.findData('jiwoo'))
            observation['selected'] = True
            QTest.mouseClick(dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Ok),
                             Qt.MouseButton.LeftButton)
        elif time.monotonic() > deadline:
            observation['timed_out'] = True
            if dialog is not None:
                dialog.reject()
    timer.timeout.connect(choose)
    timer.start()
    try:
        module.shipping.import_requests((SourceInput(path=str(source)),))
    finally:
        timer.stop()
    assert observation == {'selected': True, 'timed_out': False}
    rows = module.store.list()
    assert len(rows) == 1
    saved = module.store.get(rows[0]['id'])
    assert saved.customer and saved.request_date == '2026-11-10'
    assert saved.shipping_company == 'jiwoo' and module.store.pending_intake_count() == 1
    archive = module.store.request_evidence(saved.id)['packet']
    assert archive.sources[0].data == original
    page = archive.sources[0].pages[0]
    assert page.words and page.original_words == page.words
    assert module.host.menu.current_key == 'shipping'
    assert module.shipping.workspace.selected_id == saved.id
    assert source.read_bytes() == original


@pytest.mark.shipping_module
def test_failed_shipping_page_assembly_stops_worker_and_keeps_borrowed_store(qapp, tmp_path, monkeypatch):
    from shipping_store import ShippingStore, Shipment
    from hotkey_settings import HotkeySettings
    import desktop_composition
    import shipping_page
    store = ShippingStore(tmp_path / 'synthetic.db')
    saved = store.save(Shipment(customer='유지할 합성 거래처', shipping_company='jiwoo'))
    original = asdict(store.get(saved.id))
    controllers = []
    real = desktop_composition.OCRController
    def controller(*args, **kwargs):
        instance = real(*args, **kwargs)
        controllers.append(instance)
        return instance
    def fail(*args, **kwargs):
        raise MemoryError('controlled page preparation failure')
    monkeypatch.setattr(desktop_composition, 'OCRController', controller)
    monkeypatch.setattr(shipping_page, 'ShippingPage', fail)
    try:
        with pytest.raises(MemoryError):
            desktop_composition.DesktopComposition(store=store,
                settings_store=HotkeySettings(tmp_path / 'settings.ini'), mode='shipping', enable_tray=False)
        assert controllers and not controllers[0].thread.isRunning()
        assert not controllers[0].capture_hotkey.registered
        assert asdict(store.get(saved.id)) == original
        assert not (tmp_path / 'settings.ini').exists()
    finally:
        store.close()
