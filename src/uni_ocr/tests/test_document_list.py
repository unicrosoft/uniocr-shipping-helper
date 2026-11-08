import hashlib
import threading
from pathlib import Path
import pytest
from PIL import Image
from PySide6.QtCore import Qt, QMimeData, QUrl
from PySide6.QtGui import QImage
from PySide6.QtTest import QTest
from app import MainWindow
from core import Word, DocumentError
from document_list import DocumentList, path_key
from file_drop import document_paths_from_mime, FileDropError
from test_app import qapp, pump, samples
from test_clipboard_image import close, state, press_paste
from test_file_drop import mime_for, send_drop


def choose(window, path, *, keyboard=False):
    listing = window.documents.list
    item = window.documents.items[path_key(str(path))]
    if keyboard:
        listing.setCurrentItem(item)
        listing.setFocus()
        QTest.keyClick(listing, Qt.Key.Key_Return)
    else:
        listing.scrollToItem(item)
        QTest.mouseClick(listing.viewport(), Qt.MouseButton.LeftButton,
                         pos=listing.visualItemRect(item).center())


def test_multi_mime_validates_all_urls_preserves_order_and_never_reads_disk(tmp_path, monkeypatch):
    paths = [str(tmp_path / n) for n in ['한글 #1.PNG', 'file.JPEG', 'scan.pdf', 'file.jpg']]
    def forbidden(*args, **kwargs):
        raise AssertionError('filesystem access during drag-over')
    monkeypatch.setattr(Path, 'is_file', forbidden)
    assert document_paths_from_mime(mime_for(*paths)) == paths


@pytest.mark.parametrize('bad', ['https://example.com/file.pdf', 'file.txt', 'folder'])
def test_mixed_invalid_mime_rejects_whole_drop(tmp_path, bad):
    mime = mime_for(tmp_path / 'ok.png')
    url = QUrl(bad) if bad.startswith('https:') else QUrl.fromLocalFile(str(tmp_path / bad))
    mime.setUrls([*mime.urls(), url])
    with pytest.raises(FileDropError):
        document_paths_from_mime(mime)


def test_panel_deduplicates_paths_case_insensitively_and_disambiguates_same_names(qapp, tmp_path):
    panel = DocumentList()
    paths = [str(tmp_path / 'A' / 'same.png'), str(tmp_path / 'B' / 'same.png')]
    requests = []
    panel.open_requested.connect(requests.append)
    assert panel.add_paths([paths[0], paths[1], paths[0].upper()]) == 2
    assert panel.paths() == paths and not requests
    assert panel.list.item(0).text() == panel.list.item(1).text() == 'same.png'
    assert panel.list.item(0).toolTip() != panel.list.item(1).toolTip()
    panel.set_active_path(paths[0])
    assert panel.list.item(0).font().bold() and not panel.list.item(1).font().bold()
    panel.set_active_path(paths[1])
    assert not panel.list.item(0).font().bold() and panel.list.item(1).font().bold()
    panel.close()


@pytest.mark.parametrize('surface', ['document', 'preview', 'button', 'window', 'list'])
def test_multi_drop_adds_to_list_without_opening_or_initializing_ocr(qapp, samples, surface):
    window = MainWindow()
    window.show()
    qapp.processEvents()
    files = [samples / 'sample.png', samples / 'scanned.pdf', samples / 'sample.jpg']
    try:
        # Make the list a visible drop target when testing its viewport.
        if surface == 'list':
            window.documents.add_paths([str(files[0])])
            qapp.processEvents()
        original = state(window)
        target = {'document':window.view.viewport(), 'preview':window.preview.viewport(),
                  'button':window.open_button, 'window':window, 'list':window.documents.list.viewport()}[surface]
        events = send_drop(target, mime_for(*files))
        qapp.processEvents()
        assert all(e.isAccepted() for e in events)
        assert events[-1].dropAction() == Qt.DropAction.CopyAction
        assert window.documents.paths() == [str(p) for p in files]
        assert not window.busy and window.worker.ocr is None and state(window) == original
        assert window.documents.isVisible()
    finally:
        close(window, qapp)


@pytest.mark.parametrize('name,keyboard', [('sample.png',False), ('sample.jpg',True), ('scanned.pdf',False)])
def test_picking_queued_file_runs_ocr_original_copy_and_numeric_comparison(qapp, samples, name, keyboard):
    window = MainWindow()
    window.show()
    qapp.processEvents()
    files = [samples / 'sample.png', samples / 'scanned.pdf', samples / 'sample.jpg']
    try:
        send_drop(window.view.viewport(), mime_for(*files))
        qapp.processEvents()
        choose(window, samples / name, keyboard=keyboard)
        pump(qapp, lambda: not window.busy and window.path == str(samples / name))
        assert all(t in [w.text for w in window.view.words] for t in ['한국어','영어','Hello','world','123'])
        assert window.documents.items[path_key(window.path)].font().bold()
        hello = next(i for i,w in enumerate(window.view.words) if w.text == 'Hello')
        QTest.mouseDClick(window.view.viewport(), Qt.MouseButton.LeftButton,
                         pos=window.view.mapFromScene(window.view.polygons[hello].boundingRect().center()))
        pump(qapp, lambda: qapp.clipboard().text() == 'Hello')
        # Ctrl+C still copies selected OCR text when the file list has focus.
        window.copy_text('sentinel')
        window.documents.list.setFocus()
        QTest.keyClick(window.documents.list, Qt.Key.Key_C, Qt.KeyboardModifier.ControlModifier)
        pump(qapp, lambda: qapp.clipboard().text() == 'Hello')
        window.view.replace_words([Word('12s4', ((10,10),(100,10),(100,60),(10,60)),0,0,.95)])
        window.set_numeric_compare_mode(True)
        window.start_region((0,0,110,70))
        assert window.numeric_original.toPlainText() == '12s4'
        assert window.numeric_corrected.toPlainText() == '1254'
        assert not window.documents.isEnabled()
        QTest.mouseClick(window.numeric_copy_corrected, Qt.MouseButton.LeftButton)
        pump(qapp, lambda: qapp.clipboard().text() == '1254')
        QTest.keyClick(window.numeric_dialog, Qt.Key.Key_C, Qt.KeyboardModifier.ControlModifier)
        pump(qapp, lambda: qapp.clipboard().text() == '12s4')
        window.numeric_dialog.reject()
        qapp.processEvents()
        assert window.documents.isEnabled() and window.view.words[0].text == '12s4'
        if name.endswith('pdf'):
            window.go(1)
            pump(qapp, lambda: not window.busy)
            assert window.page_count == 2 and any(w.text == 'Second' for w in window.view.words)
    finally:
        close(window, qapp)
        qapp.clipboard().clear()


def test_append_duplicates_current_file_click_remove_and_clear_preserve_work(qapp, samples):
    window = MainWindow()
    window.show()
    files = [samples / 'sample.png', samples / 'scanned.pdf', samples / 'sample.jpg']
    hashes = {p:hashlib.sha256(p.read_bytes()).digest() for p in files}
    try:
        window.start(str(files[1]), 1)
        pump(qapp, lambda: not window.busy)
        window.view.select([0])
        window.view.zoom(1.2)
        original = state(window)
        send_drop(window.view.viewport(), mime_for(*files, files[1]))
        qapp.processEvents()
        assert state(window) == original and len(window.documents.items) == 3
        choose(window, files[1])
        qapp.processEvents()
        assert state(window) == original and window.current_page == 1
        # Removing an unopened row does not open its neighbour.
        window.documents.list.setCurrentItem(window.documents.items[path_key(str(files[0]))])
        QTest.mouseClick(window.documents.remove_button, Qt.MouseButton.LeftButton)
        qapp.processEvents()
        assert state(window) == original and len(window.documents.items) == 2
        # Removing the open row only removes the list entry.
        window.documents.list.setCurrentItem(window.documents.items[path_key(str(files[1]))])
        QTest.mouseClick(window.documents.remove_button, Qt.MouseButton.LeftButton)
        qapp.processEvents()
        assert state(window) == original and len(window.documents.items) == 1
        QTest.mouseClick(window.documents.clear_button, Qt.MouseButton.LeftButton)
        qapp.processEvents()
        assert state(window) == original and not window.documents.items
        assert not window.documents.isVisible()
        window.copy_selection()
        pump(qapp, lambda: qapp.clipboard().text() == window.view.selected_text())
        assert all(hashlib.sha256(p.read_bytes()).digest() == digest for p,digest in hashes.items())
    finally:
        close(window, qapp)
        qapp.clipboard().clear()


@pytest.mark.parametrize('failure', ['broken.png', 'broken.pdf', 'missing.png', 'folder.png', 'ocr', 'cancel'])
def test_failed_list_switch_retains_current_document_and_queue(qapp, samples, tmp_path, failure):
    window = MainWindow()
    window.show()
    release, started = threading.Event(), threading.Event()
    try:
        window.start(str(samples / 'scanned.pdf'), 1)
        pump(qapp, lambda: not window.busy)
        window.view.select([0])
        window.view.zoom(1.2)
        original = state(window)
        target = samples / failure
        if failure == 'folder.png':
            target = tmp_path / failure
            target.mkdir()
        elif failure in ['ocr','cancel']:
            target = samples / 'sample.png'
            class Failed:
                def recognize(self, image, enhance=False):
                    if failure == 'cancel':
                        started.set()
                        release.wait(10)
                        return []
                    raise RuntimeError('controlled OCR failure')
            window.worker.ocr = Failed()
        send_drop(window.view.viewport(), mime_for(target, samples / 'sample.jpg'))
        qapp.processEvents()
        queued = window.documents.paths()
        choose(window, target)
        if failure == 'cancel':
            pump(qapp, started.is_set)
            assert not window.documents.isEnabled()
            window.cancel_job()
            release.set()
        pump(qapp, lambda: not window.busy)
        assert state(window) == original and window.documents.paths() == queued
        assert window.documents.isEnabled()
        assert window.documents.items[path_key(window.path)].font().bold()
        assert not window.documents.items[path_key(str(target))].font().bold()
    finally:
        release.set()
        close(window, qapp)


def test_missing_queued_file_can_be_retried_without_readding(qapp, samples, tmp_path):
    window = MainWindow()
    window.show()
    qapp.processEvents()
    target = tmp_path / 'later.png'
    try:
        send_drop(window.view.viewport(), mime_for(target, samples / 'sample.jpg'))
        qapp.processEvents()
        choose(window, target)
        pump(qapp, lambda: not window.busy)
        assert window.path is None and len(window.documents.items) == 2
        target.write_bytes((samples / 'sample.png').read_bytes())
        choose(window, target)
        pump(qapp, lambda: not window.busy and window.path == str(target))
        assert any(w.text == '한국어' for w in window.view.words)
    finally:
        close(window, qapp)


@pytest.mark.parametrize('blocked', ['busy','settings','numeric','region','capture','closing','hidden'])
def test_blocked_multi_drop_and_list_open_leave_queue_and_work_unchanged(qapp, samples, monkeypatch, blocked):
    window = MainWindow()
    window.show()
    window.documents.add_paths([str(samples / 'sample.png')])
    qapp.processEvents()
    requests = []
    monkeypatch.setattr(window, 'start', lambda *args, **kwargs: requests.append(args))
    attribute = {'busy':'busy','settings':'settings_dialog','numeric':'numeric_dialog',
                 'region':'region_dialog','capture':'capture_session','closing':'closing','hidden':None}[blocked]
    previous = getattr(window, attribute) if attribute else None
    try:
        if attribute:
            setattr(window, attribute, True if blocked in ['busy','closing'] else object())
        else:
            window.hide()
        assert not send_drop(window.view.viewport(), mime_for(samples / 'sample.jpg', samples / 'scanned.pdf'))[0].isAccepted()
        window.open_list_file(str(samples / 'sample.png'))
        assert not requests and window.documents.paths() == [str(samples / 'sample.png')]
    finally:
        if attribute:
            setattr(window, attribute, previous)
        close(window, qapp)


def test_clipboard_and_capture_documents_keep_queue_and_clear_active_file(qapp, samples):
    window = MainWindow()
    window.show()
    try:
        window.start(str(samples / 'sample.png'), 0)
        pump(qapp, lambda: not window.busy)
        queued = window.documents.paths()
        press_paste(window, qapp, QImage(str(samples / 'sample.jpg')))
        pump(qapp, lambda: not window.busy and window.path == '클립보드 이미지 (메모리)')
        assert window.documents.paths() == queued and not window.documents.list.item(0).font().bold()
        window.start(None, 0, image=Image.new('RGB',(80,60),'white'))
        pump(qapp, lambda: not window.busy)
        assert window.path == '화면 캡처 (메모리)' and window.documents.paths() == queued
        choose(window, samples / 'sample.png')
        pump(qapp, lambda: not window.busy and window.path == queued[0])
        assert window.documents.list.item(0).font().bold()
    finally:
        close(window, qapp)
        qapp.clipboard().clear()


def test_open_dialog_adds_file_and_list_is_not_persisted(qapp, samples, tmp_path, monkeypatch):
    import app
    from hotkey_settings import HotkeySettings
    settings = HotkeySettings(tmp_path / 'isolated.ini')
    window = MainWindow(settings)
    window.show()
    try:
        window.documents.add_paths([str(samples / 'sample.jpg')])
        monkeypatch.setattr(app.QFileDialog, 'getOpenFileName', lambda *args: (str(samples / 'sample.png'), ''))
        window.open_dialog()
        pump(qapp, lambda: not window.busy and window.path == str(samples / 'sample.png'))
        assert len(window.documents.items) == 2
    finally:
        close(window, qapp)
    restarted = MainWindow(settings)
    try:
        assert not restarted.documents.items and restarted.path is None
        assert not (tmp_path / 'isolated.ini').exists()
    finally:
        close(restarted, qapp)


def test_long_list_scroll_keyboard_open_and_main_window_remain_usable(qapp, samples, tmp_path):
    window = MainWindow()
    window.show()
    paths = [str(tmp_path / f'긴 파일 이름 {i:04d}.pdf') for i in range(250)]
    try:
        send_drop(window.view.viewport(), mime_for(*paths, samples / 'sample.png'))
        qapp.processEvents()
        assert window.documents.list.count() == 251 and not window.busy
        assert window.documents.width() <= 320
        choose(window, samples / 'sample.png', keyboard=True)
        pump(qapp, lambda: not window.busy and window.path == str(samples / 'sample.png'))
        assert any(w.text == 'Hello' for w in window.view.words)
    finally:
        close(window, qapp)
