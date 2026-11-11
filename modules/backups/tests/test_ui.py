from datetime import date,timedelta
import json
from pathlib import Path
import pytest
from PySide6.QtCore import QTimer,QSettings,Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QMessageBox
from conftest import wait
from backup_ui import BackupSettings
from hotkey_settings import HotkeySettings,SettingsError
from shipping_page import ShippingPage
from shipping_store import ShippingStore,Shipment
from daily_backup import DailyBackups,read_archive


def test_startup_settings_ui_retry_and_shutdown(qapp,store,tmp_path,monkeypatch):
    page=ShippingPage(store,settings_path=tmp_path/'test.ini');page.show()
    try:
        wait(qapp,lambda:page.backups.attempt_day==date.today() and not page.backups.busy)
        assert len(page.backups.points)==1 and page.backups.points[0]['valid']
        path=Path(page.backups.points[0]['path']);before=path.read_bytes()
        page.backups.check_day();qapp.processEvents();assert not page.backups.busy
        page.backups.show();dialog=page.backups.dialog
        wait(qapp,lambda:not page.backups.busy)
        dialog.path.setText(str(tmp_path/'chosen'));dialog.days.setValue(7)
        QTest.mouseClick(dialog.save,Qt.MouseButton.LeftButton);wait(qapp,lambda:not page.backups.busy)
        assert page.backups.settings.load()=={'path':str((tmp_path/'chosen').resolve()),'days':7}
        assert path.read_bytes()==before and len(dialog.controller.points)==1
        QTest.mouseClick(dialog.retry,Qt.MouseButton.LeftButton);wait(qapp,lambda:not page.backups.busy)
        assert '정상 백업이 있습니다' in page.backups.status
        page.backups.attempt_day=date.today()-timedelta(days=1);page.backups.check_day()
        assert page.backups.busy;wait(qapp,lambda:not page.backups.busy)
        page.backups.start();assert page.backups.busy
        assert page.prepare_close();assert not page.backups.busy
    finally:page.backups.shutdown();page.close();page.deleteLater();qapp.processEvents()


def test_settings_targeted_write_and_corrupt_policy_is_not_overwritten(store,tmp_path):
    path=tmp_path/'test.ini';settings=HotkeySettings(path);backend=settings.backend();backend.setValue('other/keep','unchanged');backend.sync()
    config=BackupSettings(path,store.path);config.save(str(tmp_path/'chosen'),14)
    assert settings.backend().value('other/keep')=='unchanged'
    backend.setValue(config.KEY,'invalid config');backend.sync();before=path.read_bytes()
    with pytest.raises(SettingsError):config.load()
    assert path.read_bytes()==before


def test_restore_confirmation_cancel_and_unsaved_close_veto(qapp,store,tmp_path,monkeypatch):
    from shipping_ports import ShippingPorts
    page=ShippingPage(store,settings_path=tmp_path/'test.ini',ports=ShippingPorts(request_exit=lambda:None))
    try:
        wait(qapp,lambda:page.backups.attempt_day and not page.backups.busy)
        page.backups.show();wait(qapp,lambda:not page.backups.busy);dialog=page.backups.dialog;dialog.list.setCurrentRow(0)
        monkeypatch.setattr(QMessageBox,'question',lambda *a,**k:QMessageBox.StandardButton.No)
        dialog.restore_selected();assert page.backups.pending_restore is None and dialog.isVisible()
        monkeypatch.setattr(QMessageBox,'question',lambda *a,**k:QMessageBox.StandardButton.Yes)
        dialog.restore_selected();assert page.backups.pending_restore is None  # Exit was vetoed, no restore scheduled.
    finally:page.backups.shutdown();page.close();page.deleteLater();qapp.processEvents()


def test_actual_launcher_closed_pair_restore_then_reopen(qapp,tmp_path):
    from module_launcher import run
    from shipping_launch import DatabaseChoice
    class Guard:
        def __init__(self,*_):pass
        def enter(self,**_):return True
        def attach(self,window):pass
        def stop_accepting(self):pass
        def close(self):pass
    path=tmp_path/'test.db';ini=tmp_path/'test.ini';store=ShippingStore(path)
    record=store.save(Shipment(customer='backed up',shipping_company='jiwoo'));store.close()
    settings=HotkeySettings(ini);backend=settings.backend();backend.setValue('future/keep','backup');backend.sync()
    archive=DailyBackups(path,tmp_path/'archives').daily(ini.read_bytes())['path']
    store=ShippingStore(path);record=store.get(record.id);record.customer='current';store.save(record);store.close()
    restarted=[]
    def observer(composition,guard):
        composition.shipping.backups.pending_restore=archive
        QTimer.singleShot(0,composition.request_exit)
    assert run(qapp,mode='shipping',settings_store=settings,database=path,enable_tray=False,
        observer=observer,guard_factory=Guard,show_errors=False,restart=lambda:restarted.append(True))==0
    assert restarted
    restored=ShippingStore(path);assert restored.get(record.id).customer=='backed up';restored.close()
    # QSettings instances cache external edits until sync; a fresh backend refreshes that cache.
    backend=settings.backend();backend.sync();assert backend.value('future/keep')=='backup' and backend.value('modules/database')==str(path.resolve())


def test_manager_detects_corruption_at_same_path(qapp,store,tmp_path):
    page=ShippingPage(store,settings_path=tmp_path/'test.ini')
    try:
        wait(qapp,lambda:page.backups.attempt_day and not page.backups.busy)
        page.backups.show();wait(qapp,lambda:not page.backups.busy)
        dialog=page.backups.dialog;dialog.list.setCurrentRow(0);assert dialog.restore.isEnabled()
        Path(page.backups.points[0]['path']).write_bytes(b'corrupted after initial listing')
        page.backups.start(scan=True);wait(qapp,lambda:not page.backups.busy)
        dialog.list.setCurrentRow(0)
        assert not dialog.list.currentItem().data(Qt.ItemDataRole.UserRole)['valid'] and not dialog.restore.isEnabled()
        page.backups.start();wait(qapp,lambda:not page.backups.busy)
        assert sum(p['valid'] for p in page.backups.points)==1
    finally:page.backups.shutdown();page.close();page.deleteLater();qapp.processEvents()
