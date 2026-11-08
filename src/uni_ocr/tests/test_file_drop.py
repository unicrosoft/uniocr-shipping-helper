import hashlib
import threading
import pytest
from PySide6.QtCore import Qt, QMimeData, QUrl, QPoint, QPointF
from PySide6.QtGui import QDragEnterEvent, QDragMoveEvent, QDropEvent, QDragLeaveEvent
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
from app import MainWindow
from core import Word
from file_drop import document_paths_from_mime, FileDropError
from test_app import qapp, pump, samples
from test_clipboard_image import close, state


def mime_for(*paths):
    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(str(p)) for p in paths])
    return mime


def send_drop(target, mime, actions=Qt.DropAction.CopyAction):
    point = QPointF(8, 8)
    enter = QDragEnterEvent(point, actions, mime, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
    QApplication.sendEvent(target, enter)
    move = QDragMoveEvent(point, actions, mime, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
    QApplication.sendEvent(target, move)
    drop = QDropEvent(QPointF(point), actions, mime, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
    QApplication.sendEvent(target, drop)
    return enter, move, drop


@pytest.mark.parametrize('name', ['문서 띄어쓰기 #1.PNG', 'a.JPG', 'a.JpEg', 'a.PDF'])
def test_supported_local_path_preserves_unicode_spaces_and_case(tmp_path, name):
    path = tmp_path / name
    assert document_paths_from_mime(mime_for(path)) == [str(path)]


@pytest.mark.parametrize('kind', ['empty', 'text', 'image', 'remote', 'mixed-remote', 'unsupported'])
def test_invalid_mime_does_not_choose_or_download_a_document(tmp_path, kind):
    mime = QMimeData()
    if kind == 'text':
        mime.setText(str(tmp_path / 'sample.png'))
    elif kind == 'image':
        mime.setData('image/png', b'not a file URL')
    elif kind == 'remote':
        mime.setUrls([QUrl('https://example.com/sample.pdf')])
    elif kind == 'mixed-remote':
        mime.setUrls([QUrl.fromLocalFile(str(tmp_path / 'a.png')), QUrl('https://example.com/b.pdf')])
    elif kind == 'unsupported':
        mime = mime_for(tmp_path / 'program.exe')
    with pytest.raises(FileDropError):
        document_paths_from_mime(mime)


@pytest.mark.parametrize('surface', ['document', 'preview', 'button', 'window'])
def test_drop_routes_from_all_main_surfaces_without_scene_consuming_it(qapp, samples, monkeypatch, surface):
    window = MainWindow()
    window.show()
    qapp.processEvents()
    requests = []
    monkeypatch.setattr(window, 'start', lambda *args, **kwargs: requests.append(args))
    target = {'document': window.view.viewport(), 'preview': window.preview.viewport(),
              'button': window.open_button, 'window': window}[surface]
    try:
        events = send_drop(target, mime_for(samples / 'sample.png'), Qt.DropAction.CopyAction | Qt.DropAction.MoveAction)
        assert all(e.isAccepted() for e in events)
        assert events[-1].dropAction() == Qt.DropAction.CopyAction
        assert requests == [(str(samples / 'sample.png'), 0)]
    finally:
        close(window, qapp)


@pytest.mark.parametrize('name', ['sample.png', 'sample.jpg', 'scanned.pdf'])
def test_drop_runs_real_ocr_copy_numeric_and_pdf_navigation(qapp, samples, name):
    window = MainWindow()
    window.show()
    qapp.processEvents()
    path = samples / name
    digest = hashlib.sha256(path.read_bytes()).digest()
    try:
        events = send_drop(window.view.viewport(), mime_for(path))
        assert events[-1].isAccepted()
        pump(qapp, lambda: not window.busy and window.path == str(path))
        assert all(t in [w.text for w in window.view.words] for t in ['한국어', 'Hello', 'world', '123'])
        hello = next(i for i,w in enumerate(window.view.words) if w.text == 'Hello')
        point = window.view.mapFromScene(window.view.polygons[hello].boundingRect().center())
        QTest.mouseDClick(window.view.viewport(), Qt.MouseButton.LeftButton, pos=point)
        pump(qapp, lambda: qapp.clipboard().text() == 'Hello')
        window.copy_text('sentinel')
        QTest.keyClick(window.view, Qt.Key.Key_C, Qt.KeyboardModifier.ControlModifier)
        pump(qapp, lambda: qapp.clipboard().text() == 'Hello')
        window.view.replace_words([Word('12s4', ((10,10),(100,10),(100,60),(10,60)), 0, 0, .95)])
        window.set_numeric_compare_mode(True)
        window.start_region((0,0,110,70))
        assert window.numeric_original.toPlainText() == '12s4'
        assert window.numeric_corrected.toPlainText() == '1254'
        QTest.mouseClick(window.numeric_copy_corrected, Qt.MouseButton.LeftButton)
        pump(qapp, lambda: qapp.clipboard().text() == '1254')
        QTest.keyClick(window.numeric_dialog, Qt.Key.Key_C, Qt.KeyboardModifier.ControlModifier)
        pump(qapp, lambda: qapp.clipboard().text() == '12s4')
        window.numeric_dialog.reject()
        qapp.processEvents()
        if name.endswith('pdf'):
            assert window.page_count == 2 and window.current_page == 0
            window.go(1)
            pump(qapp, lambda: not window.busy)
            assert any(w.text == 'Second' for w in window.view.words)
        window.rotate_current()
        pump(qapp, lambda: not window.busy)
        assert window.rotation == 1
        assert hashlib.sha256(path.read_bytes()).digest() == digest
    finally:
        close(window, qapp)
        qapp.clipboard().clear()


@pytest.mark.parametrize('failure', ['broken.png', 'broken.pdf', 'missing.png', 'folder.png', 'cancel'])
def test_drop_failure_or_cancellation_preserves_previous_work(qapp, samples, tmp_path, failure):
    window = MainWindow()
    window.show()
    release = threading.Event()
    started = threading.Event()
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
        if failure == 'cancel':
            class Paused:
                def recognize(self, image, enhance=False):
                    started.set()
                    release.wait(10)
                    return []
            window.worker.ocr = Paused()
            target = samples / 'sample.png'
        assert send_drop(window.view.viewport(), mime_for(target))[-1].isAccepted()
        if failure == 'cancel':
            pump(qapp, started.is_set)
            window.cancel_job()
            release.set()
        pump(qapp, lambda: not window.busy)
        assert state(window) == original
    finally:
        release.set()
        close(window, qapp)


@pytest.mark.parametrize('blocked', ['busy', 'settings', 'numeric', 'region', 'capture', 'closing'])
def test_drop_rechecks_blocked_state_after_drag_enter(qapp, samples, monkeypatch, blocked):
    window = MainWindow()
    window.show()
    qapp.processEvents()
    requests = []
    monkeypatch.setattr(window, 'start', lambda *args, **kwargs: requests.append(args))
    mime = mime_for(samples / 'sample.png')
    target = window.view.viewport()
    enter = QDragEnterEvent(QPointF(8,8), Qt.DropAction.CopyAction, mime, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
    QApplication.sendEvent(target, enter)
    assert enter.isAccepted()
    attribute = {'busy':'busy', 'settings':'settings_dialog', 'numeric':'numeric_dialog',
                 'region':'region_dialog', 'capture':'capture_session', 'closing':'closing'}[blocked]
    previous = getattr(window, attribute)
    try:
        setattr(window, attribute, True if blocked in ['busy','closing'] else object())
        drop = QDropEvent(QPointF(8,8), Qt.DropAction.CopyAction, mime, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
        QApplication.sendEvent(target, drop)
        assert not drop.isAccepted() and requests == []
        assert not send_drop(target, mime)[0].isAccepted()
    finally:
        setattr(window, attribute, previous)
        close(window, qapp)


def test_drag_leave_and_move_only_never_open_or_change_work(qapp, samples, monkeypatch):
    window = MainWindow()
    window.show()
    qapp.processEvents()
    requests = []
    monkeypatch.setattr(window, 'start', lambda *args, **kwargs: requests.append(args))
    try:
        mime = mime_for(samples / 'sample.png')
        target = window.view.viewport()
        enter = QDragEnterEvent(QPointF(8,8), Qt.DropAction.CopyAction, mime, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
        QApplication.sendEvent(target, enter)
        QApplication.sendEvent(target, QDragLeaveEvent())
        assert not requests and window.path is None
        assert not send_drop(target, mime, Qt.DropAction.MoveAction)[-1].isAccepted()
        assert not requests
    finally:
        close(window, qapp)


@pytest.mark.parametrize('invalid', ['mixed-unsupported', 'remote', 'unsupported', 'text'])
def test_invalid_drop_preserves_loaded_work_and_never_starts(qapp, samples, monkeypatch, invalid):
    window = MainWindow()
    window.show()
    try:
        window.start(str(samples / 'scanned.pdf'), 1)
        pump(qapp, lambda: not window.busy)
        window.view.select([0])
        window.view.zoom(1.2)
        original = state(window)
        requests = []
        monkeypatch.setattr(window, 'start', lambda *args, **kwargs: requests.append(args))
        mime = QMimeData()
        if invalid == 'mixed-unsupported':
            mime = mime_for(samples / 'sample.png', samples / 'file.txt')
        elif invalid == 'remote':
            mime.setUrls([QUrl('https://example.com/remote.png')])
        elif invalid == 'unsupported':
            mime = mime_for(samples / 'file.txt')
        else:
            mime.setText(str(samples / 'sample.png'))
        assert not send_drop(window.view.viewport(), mime)[0].isAccepted()
        # Defend at drop time as well, even if a provider changes its payload.
        drop = QDropEvent(QPointF(8,8), Qt.DropAction.CopyAction, mime, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
        window.dropEvent(drop)
        assert not drop.isAccepted() and not requests
        assert state(window) == original
        assert '기존 작업은 유지' in window.status.text()
    finally:
        close(window, qapp)


def test_actual_modal_dialog_and_hidden_window_reject_drop(qapp, samples, monkeypatch):
    from PySide6.QtWidgets import QDialog
    window = MainWindow()
    window.show()
    qapp.processEvents()
    requests = []
    monkeypatch.setattr(window, 'start', lambda *args, **kwargs: requests.append(args))
    dialog = QDialog(window)
    dialog.setModal(True)
    dialog.show()
    qapp.processEvents()
    try:
        drop = QDropEvent(QPointF(8,8), Qt.DropAction.CopyAction, mime_for(samples / 'sample.png'), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
        window.dropEvent(drop)
        assert not drop.isAccepted() and not requests
        dialog.reject()
        qapp.processEvents()
        window.hide()
        window.dropEvent(drop)
        assert not drop.isAccepted() and not requests
    finally:
        dialog.reject()
        close(window, qapp)


def test_mime_is_validated_again_when_drop_payload_changes(qapp, samples, monkeypatch):
    window = MainWindow()
    window.show()
    qapp.processEvents()
    requests = []
    monkeypatch.setattr(window, 'start', lambda *args, **kwargs: requests.append(args))
    mime = mime_for(samples / 'sample.png')
    try:
        enter = QDragEnterEvent(QPointF(8,8), Qt.DropAction.CopyAction, mime, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
        QApplication.sendEvent(window.view.viewport(), enter)
        assert enter.isAccepted()
        mime.setUrls([QUrl('https://example.com/changed.png')])
        drop = QDropEvent(QPointF(8,8), Qt.DropAction.CopyAction, mime, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
        QApplication.sendEvent(window.view.viewport(), drop)
        assert not drop.isAccepted() and not requests
    finally:
        close(window, qapp)
