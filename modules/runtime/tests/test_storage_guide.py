"""Only guidance entry points, with existing isolated runtime fixture and fake hotkeys."""
import hashlib
import pytest
from PySide6.QtCore import QTimer,QPoint,QRect
from PySide6.QtWidgets import QApplication
from test_settings_backup_design import no_native_hotkey_writes
from conftest import wait


def hashes(folder):
    return {str(p.relative_to(folder)):hashlib.sha256(p.read_bytes()).hexdigest() for p in folder.rglob('*') if p.is_file()}


def drive(app,call,action):
    from work_storage_guide_ui import StorageGuideDialog
    seen=[];errors=[];timer=QTimer();timer.setInterval(5)
    def tick():
        d=QApplication.activeModalWidget()
        if not isinstance(d,StorageGuideDialog):return
        timer.stop();seen.append(d)
        try:action(d)
        except Exception as exc:errors.append(exc)
        d.close_button.click()
    timer.timeout.connect(tick);timer.start();watchdog=QTimer();watchdog.setSingleShot(True)
    def expire():
        errors.append(AssertionError('storage guide not opened'));d=QApplication.activeModalWidget()
        if d:d.reject()
    watchdog.timeout.connect(expire);watchdog.start(5000)
    try:call()
    finally:timer.stop();watchdog.stop()
    assert seen and not errors,errors


@pytest.mark.parametrize('mode',['menu','shipping'])
def test_current_owned_paths_reach_guide_from_draft_manager_without_opening_modules(qapp,assembled,mode):
    from work_draft_browser import DraftBrowser
    c=assembled(mode)
    if mode=='shipping':wait(qapp,lambda:not c.shipping.backups.busy)
    before=hashes(c.store.path.parent);seen=[];errors=[]
    def inspect():
        d=c.drafts.dialog if c.drafts is not None else None
        if not isinstance(d,DraftBrowser):return
        timer.stop();seen.append(d)
        try:
            def check(guide):
                assert guide.guide.owners==c.drafts.index.owners
                assert guide.guide.settings==c.ocr.settings_store.path
                assert guide.pages['location'].isReadOnly() and guide.pages['backup'].isReadOnly()
                assert ('통합 백업' if mode=='menu' else '출고 단독 백업') in guide.pages['backup'].toPlainText()
            drive(qapp,d.storage_guide_button.click,check)
            assert hashes(c.store.path.parent)==before and c.journal is None and c.calendar is None
        except Exception as exc:errors.append(exc)
        d.reject()
    timer=QTimer();timer.setInterval(5);timer.timeout.connect(inspect);timer.start()
    watchdog=QTimer();watchdog.setSingleShot(True)
    def expire():
        errors.append(AssertionError('draft browser not opened'));d=QApplication.activeModalWidget()
        if d:d.reject()
    watchdog.timeout.connect(expire);watchdog.start(6000)
    try:c.show_drafts()
    finally:timer.stop();watchdog.stop()
    assert seen and not errors,errors


@pytest.mark.parametrize('mode',['menu','shipping'])
def test_backup_guide_keeps_unsaved_location_and_uses_saved_settings(qapp,assembled,mode):
    from workspace_backup.ui import CommonDialog
    from backup_ui import BackupDialog
    c=assembled(mode);controller=c.backups if mode=='menu' else c.shipping.backups
    wait(qapp,lambda:not controller.busy)
    d=CommonDialog(controller) if mode=='menu' else BackupDialog(controller,c.host)
    d.show();qapp.processEvents();original=d.path.text();d.path.setText(str(c.store.path.parent/'아직 저장하지 않은 위치'))
    before=hashes(c.store.path.parent)
    def check(guide):
        text=guide.pages['backup'].toPlainText()
        assert '아직 저장하지 않은 위치' not in text and '아직 저장하지 않은 경로' in text
        assert guide.guide.settings==c.ocr.settings_store.path
        assert guide.close_button.isVisible() and guide.rect().contains(QRect(guide.close_button.mapTo(guide,QPoint()),guide.close_button.size()))
    try:
        drive(qapp,d.storage_guide_button.click,check)
        assert d.path.text().endswith('아직 저장하지 않은 위치') and hashes(c.store.path.parent)==before
        d.path.setText(original)
    finally:controller.changed.disconnect(d.render);d.hide();d.deleteLater();qapp.processEvents()
