from pathlib import Path
import pytest
from PySide6.QtCore import QTimer


class Guard:
    def __init__(self, namespace):
        self.namespace = namespace
        self.stopped = self.closed = False
    def enter(self, **kwargs): return True
    def attach(self, window): window.instance_guard = self
    def stop_accepting(self): self.stopped = True
    def close(self): self.closed = True


@pytest.mark.ocr_module
def test_ocr_entry_runs_without_data_or_menu_and_closes_owned_runtime(qapp, tmp_path):
    from module_launcher import run
    from hotkey_settings import HotkeySettings
    observations = []
    guard = Guard('test')
    def observe(module, active_guard):
        assert module.store is None and active_guard is guard
        observations.append(module)
        QTimer.singleShot(0, module.request_exit)
    previous = qapp.quitOnLastWindowClosed()
    assert run(qapp, mode='ocr', settings_store=HotkeySettings(tmp_path / 'settings.ini'),
        enable_tray=False, observer=observe, guard_factory=lambda _: guard, show_errors=False) == 0
    assert not observations[0].ocr.thread.isRunning()
    assert guard.closed and guard.stopped
    assert qapp.quitOnLastWindowClosed() == previous
    assert list(tmp_path.iterdir()) == []


@pytest.mark.shipping_module
def test_shipping_entry_reopens_selected_data_and_preserves_preferences(qapp, tmp_path):
    from module_launcher import run
    from hotkey_settings import HotkeySettings
    from shipping_store import Shipment
    from shipping_launch import DatabaseChoice
    path = tmp_path / 'workspace.sqlite3'
    settings = HotkeySettings(tmp_path / 'settings.ini')
    backend = settings.backend()
    backend.setValue('future/keep', 'unmodified')
    backend.sync()
    identifiers = []
    def first(module, guard):
        saved = module.store.save(Shipment(customer='합성 거래처', shipping_company='jiwoo'))
        identifiers.append(saved.id)
        QTimer.singleShot(0, module.request_exit)
    assert run(qapp, mode='shipping', settings_store=settings, enable_tray=False,
        select_database=lambda: DatabaseChoice(path, create=True), observer=first,
        guard_factory=Guard, show_errors=False) == 0
    def second(module, guard):
        assert module.store.get(identifiers[0]).customer == '합성 거래처'
        QTimer.singleShot(0, module.request_exit)
    assert run(qapp, mode='shipping', settings_store=settings, enable_tray=False, observer=second,
        select_database=lambda: pytest.fail('Remembered data was not reused'),
        guard_factory=Guard, show_errors=False) == 0
    assert settings.backend().value('future/keep') == 'unmodified'


@pytest.mark.shipping_module
def test_cancel_data_choice_creates_no_files_and_releases_guard(qapp, tmp_path):
    from module_launcher import run
    from hotkey_settings import HotkeySettings
    guard = Guard('test')
    assert run(qapp, mode='shipping', settings_store=HotkeySettings(tmp_path / 'settings.ini'),
        select_database=lambda: None, guard_factory=lambda _: guard, show_errors=False) == 0
    assert guard.closed and list(tmp_path.iterdir()) == []


@pytest.mark.shipping_module
@pytest.mark.parametrize('approve',[False,True])
def test_schema6_gui_upgrade_requires_confirmation_and_preserves_backup(qapp,tmp_path,monkeypatch,approve):
    import sqlite3
    from PySide6.QtWidgets import QMessageBox
    from shipping_store import ShippingStore,Shipment
    from shipping_launch import DatabaseChoice
    from module_launcher import run
    from hotkey_settings import HotkeySettings
    path=tmp_path/'synthetic-six.db';store=ShippingStore(path)
    record=store.save(Shipment(customer='합성 이전 자료',shipping_company='jiwoo'))
    with store.connection:
        for table in ('proof_review_events','proof_review_heads','proof_ocr_runs','proof_review_meta'):store.connection.execute('DROP TABLE '+table)
        from qa_company import remove_reference_profile_for_legacy
        remove_reference_profile_for_legacy(store.connection)
        store.connection.execute('PRAGMA user_version=6')
    store.close();before=path.read_bytes();asked=[];backups=[]
    def answer(*args,**kwargs):
        assert '형식13' in args[2] and '계정·잔량 없는 KPP 출납과 정정·취소 이력' in args[2]
        assert '전체 보관본과 이전 버전용 DB 백업' in args[2]
        assert args[3] == QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No
        assert args[4] == QMessageBox.StandardButton.No
        asked.append(True)
        return QMessageBox.StandardButton.Yes if approve else QMessageBox.StandardButton.No
    monkeypatch.setattr(QMessageBox,'question',answer)
    monkeypatch.setattr(QMessageBox,'warning',lambda *a,**k:pytest.fail('Unexpected upgrade warning: '+str(a[2])))
    choices=iter((DatabaseChoice(path),None))
    def observe(module,guard):
        assert approve and module.store.get(record.id).customer==record.customer
        backups.append(module.store.migration_backup)
        QTimer.singleShot(0,module.request_exit)
    assert run(qapp,mode='shipping',settings_store=HotkeySettings(tmp_path/'settings.ini'),enable_tray=False,
               select_database=lambda:next(choices),observer=observe,guard_factory=Guard,
               journal_path=tmp_path/'journal.sqlite3',calendar_path=tmp_path/'calendar.sqlite3')==0
    assert len(asked)==1
    if approve:
        with sqlite3.connect(backups[0]) as c:assert c.execute('PRAGMA user_version').fetchone()[0]==6
        with sqlite3.connect(path) as c:assert c.execute('PRAGMA user_version').fetchone()[0]==13
    else:assert path.read_bytes()==before and not backups


@pytest.mark.shipping_module
def test_old_or_unknown_database_is_rejected_without_upgrade(tmp_path):
    from contextlib import closing
    from uni_data.sqlite import connect
    from shipping_store import ShippingStore, ShippingError
    from shipping_launch import DatabaseChoice, open_repository
    path = tmp_path / 'synthetic-old.sqlite3'
    ShippingStore(path).close()
    with closing(connect(path)) as connection:
        connection.execute('PRAGMA user_version=4')
        connection.commit()
    before, modified = path.read_bytes(), path.stat().st_mtime_ns
    with pytest.raises(ShippingError, match='원본은 변경하지 않았습니다'):
        open_repository(DatabaseChoice(path))
    assert path.read_bytes() == before and path.stat().st_mtime_ns == modified
    broken = tmp_path / 'broken.sqlite3'
    broken.write_bytes(b'invalid synthetic file')
    with pytest.raises(ShippingError, match='원본은 변경하지 않았습니다'):
        open_repository(DatabaseChoice(broken))
    assert broken.read_bytes() == b'invalid synthetic file'


@pytest.mark.shipping_module
def test_missing_remembered_file_is_not_recreated(tmp_path):
    from shipping_store import ShippingError
    from shipping_launch import DatabaseChoice, open_repository
    path = tmp_path / 'missing.sqlite3'
    with pytest.raises(ShippingError, match='새로 만들지 않았습니다'):
        open_repository(DatabaseChoice(path))
    assert not path.exists()


@pytest.mark.shipping_module
def test_data_choice_gui_uses_human_file_and_folder_actions(qapp, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QFileDialog, QDialog
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from shipping_launch import DatabaseChoiceDialog
    dialog = DatabaseChoiceDialog()
    monkeypatch.setattr(QFileDialog, 'getExistingDirectory', lambda *a, **k: str(tmp_path))
    dialog.show()
    QTest.mouseClick(dialog.folder_button, Qt.MouseButton.LeftButton)
    assert dialog.result() == QDialog.DialogCode.Accepted
    assert dialog.choice.create and dialog.choice.path == tmp_path / 'workdori.sqlite3'
    assert list(tmp_path.iterdir()) == []
    dialog.deleteLater()


@pytest.mark.ocr_module
def test_secondary_entry_does_not_load_a_document_or_change_settings(qapp, tmp_path):
    from module_launcher import run
    from hotkey_settings import HotkeySettings
    class Secondary(Guard):
        def enter(self, **kwargs): return False
    guard = Secondary('test')
    assert run(qapp, mode='ocr', settings_store=HotkeySettings(tmp_path / 'settings.ini'),
        observer=lambda *a: pytest.fail('A duplicate process created a page'),
        guard_factory=lambda _: guard, show_errors=False) == 0
    assert guard.closed and not list(tmp_path.iterdir())
