from pathlib import Path
from contextlib import closing
import sqlite3
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QMessageBox
from conftest import wait
from shipping_store import Shipment
from shipping_page import ShippingPage
from shipping_ports import ShippingPorts
from daily_backup import DailyBackups,read_archive,restore_pair


def close(page,qapp):
    page.backups.shutdown();page.close();page.deleteLater();qapp.processEvents()


def test_manual_button_captures_current_data_and_keeps_daily_point(qapp,store,tmp_path):
    page=ShippingPage(store,settings_path=tmp_path/'test.ini');page.show()
    try:
        wait(qapp,lambda:page.backups.attempt_day and not page.backups.busy)
        daily=Path(page.backups.points[0]['path']);before=daily.read_bytes()
        record=store.save(Shipment(customer='합성 마감 자료',shipping_company='jiwoo'))
        backend=page.backups.settings.storage.backend();backend.setValue('synthetic/current','new setting');backend.sync()
        page.backups.show();wait(qapp,lambda:not page.backups.busy);dialog=page.backups.dialog
        QTest.mouseClick(dialog.manual,Qt.MouseButton.LeftButton)
        assert page.backups.busy and not dialog.manual.isEnabled() and not dialog.recovery.isEnabled()
        wait(qapp,lambda:not page.backups.busy)
        assert page.backups.view_kind=='manual' and '지금 전체 백업 완료' in dialog.message.text()
        point=dialog.list.currentItem().data(Qt.ItemDataRole.UserRole)
        assert point['valid'] and point['purpose']=='manual' and dialog.restore.isEnabled()
        destination=tmp_path/'manual-copy';destination.mkdir();read_archive(point['path'],destination)
        with closing(sqlite3.connect(destination/'database.sqlite3')) as c:assert c.execute('SELECT customer FROM shipments').fetchone()[0]==record.customer
        assert b'new setting' in (destination/'settings.ini').read_bytes()
        assert daily.read_bytes()==before
        QTest.mouseClick(dialog.manual,Qt.MouseButton.LeftButton);wait(qapp,lambda:not page.backups.busy)
        assert len(page.backups.points)==2
        dialog.kind.setCurrentIndex(dialog.kind.findData('daily'));wait(qapp,lambda:not page.backups.busy)
        assert len(page.backups.points)==1 and page.backups.points[0]['path']==str(daily)
    finally:close(page,qapp)


def test_recovery_view_reads_existing_points_without_changing_data(qapp,store,tmp_path,monkeypatch):
    settings=tmp_path/'test.ini';settings.write_text('[synthetic]\nvalue=first\n',encoding='utf-8')
    record=store.save(Shipment(customer='합성 이전',shipping_company='jiwoo'));path=store.path
    backup=DailyBackups(path,tmp_path/'archives').manual(settings.read_bytes())['path']
    record.customer='합성 복원 직전';store.save(record);store.close()
    recovery=restore_pair(path,settings,backup);store.__init__(path)
    page=ShippingPage(store,settings_path=settings,ports=ShippingPorts(request_exit=lambda:None))
    try:
        wait(qapp,lambda:page.backups.attempt_day and not page.backups.busy)
        page.backups.show();wait(qapp,lambda:not page.backups.busy);dialog=page.backups.dialog
        QTest.mouseClick(dialog.recovery,Qt.MouseButton.LeftButton);wait(qapp,lambda:not page.backups.busy)
        assert page.backups.view_kind=='before-restore' and len(page.backups.points)==1
        dialog.list.setCurrentRow(0);point=dialog.list.currentItem().data(Qt.ItemDataRole.UserRole)
        assert point['path']==str(recovery) and dialog.restore.isEnabled()
        asked=[]
        def no(*args,**kwargs):asked.append(args[2]);return QMessageBox.StandardButton.No
        monkeypatch.setattr(QMessageBox,'question',no)
        QTest.mouseClick(dialog.restore,Qt.MouseButton.LeftButton)
        assert page.backups.pending_restore is None and store.get(record.id).customer=='합성 이전'
        assert point['day'] in asked[0] and '현재 자료와 설정은 먼저 별도 보관' in asked[0]
        monkeypatch.setattr(QMessageBox,'question',lambda *a,**k:QMessageBox.StandardButton.Yes)
        QTest.mouseClick(dialog.restore,Qt.MouseButton.LeftButton)
        assert page.backups.pending_restore is None  # The exit callback vetoed; no replacement allowed.
    finally:close(page,qapp)


def test_recovery_view_survives_bad_backup_preferences_and_blocks_corruption(qapp,store,tmp_path):
    settings=tmp_path/'test.ini';settings.write_bytes(b'[synthetic]\nvalue=first\n');path=store.path
    backup=DailyBackups(path,tmp_path/'archives').manual(settings.read_bytes())['path'];store.close()
    recovery=restore_pair(path,settings,backup);store.__init__(path)
    page=ShippingPage(store,settings_path=settings)
    try:
        wait(qapp,lambda:page.backups.attempt_day and not page.backups.busy)
        backend=page.backups.settings.storage.backend();backend.setValue(page.backups.settings.KEY,'broken');backend.sync()
        page.backups.show();qapp.processEvents();dialog=page.backups.dialog
        QTest.mouseClick(dialog.recovery,Qt.MouseButton.LeftButton);wait(qapp,lambda:not page.backups.busy)
        assert len(page.backups.points)==1 and page.backups.points[0]['valid']
        recovery.write_bytes(b'corrupted after initial scan')
        QTest.mouseClick(dialog.refresh,Qt.MouseButton.LeftButton);wait(qapp,lambda:not page.backups.busy)
        dialog.list.setCurrentRow(0)
        assert not page.backups.points[0]['valid'] and not dialog.restore.isEnabled()
    finally:close(page,qapp)


def test_manual_respects_unsaved_backup_location_and_recovery_empty_state(qapp,store,tmp_path):
    page=ShippingPage(store,settings_path=tmp_path/'test.ini')
    try:
        wait(qapp,lambda:page.backups.attempt_day and not page.backups.busy)
        page.backups.show();wait(qapp,lambda:not page.backups.busy);dialog=page.backups.dialog
        changed=str(tmp_path/'not-saved');dialog.path.setText(changed)
        QTest.mouseClick(dialog.manual,Qt.MouseButton.LeftButton)
        assert not page.backups.busy and dialog.path.text()==changed and '먼저 저장' in dialog.message.text()
        assert not Path(changed).exists() and page.backups.view_kind=='daily'
        QTest.mouseClick(dialog.recovery,Qt.MouseButton.LeftButton);wait(qapp,lambda:not page.backups.busy)
        assert not page.backups.points and not dialog.restore.isEnabled() and '아직 없습니다' in dialog.message.text()
    finally:close(page,qapp)
