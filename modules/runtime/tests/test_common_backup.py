from PySide6.QtCore import Qt
from conftest import wait


def test_common_scope_lazy_storage_and_existing_standalone(assembled,qapp):
    m=assembled();c=m.backups
    assert m.shipping.backups is c
    assert not m.journal_path.exists() and not m.calendar_path.exists()
    assert c.points and c.points[0]['valid']
    assert c.points[0]['files']['journal'] is None
    assert m.backup_button.text()=='백업·복원'
    standalone=assembled('shipping');assert standalone.backups is None
    assert standalone.shipping.backups.__class__.__name__=='BackupController'


def test_manual_backup_preserves_draft_and_restore_veto(assembled,qapp,monkeypatch):
    m=assembled();m.host.show();m.host.menu.select('journal')
    m.journal_store.add_todo('합성 할 일');m.journal.entries.body.setPlainText('저장하지 않은 기록')
    m.host.menu.select('calendar')
    from work_calendar.rules import Event
    m.calendar_store.add(Event('합성 일정','2026-11-13'))
    c=m.backups;c.show();wait(qapp,lambda:not c.busy);d=c.dialog
    d.manual.click();wait(qapp,lambda:not c.busy)
    assert m.journal.entries.body.toPlainText()=='저장하지 않은 기록'
    assert all(c.points[0]['files'][k] is not None for k in ('shipping','journal','calendar'))
    d.list.setCurrentRow(0)
    monkeypatch.setattr('workspace_backup.ui.ask',lambda *_:True)
    monkeypatch.setattr(m.journal,'prepare_close',lambda:False)
    d.restore.click();qapp.processEvents()
    assert c.pending_restore is None and not m.ocr.closing
    assert m.journal.entries.body.toPlainText()=='저장하지 않은 기록'


def test_bad_point_disabled_config_protection_and_theme_size(assembled,qapp,monkeypatch):
    m=assembled();m.host.show();c=m.backups;c.show();wait(qapp,lambda:not c.busy);d=c.dialog
    original=c.settings.load();d.path.setText(str(m.store.path.parent/'other'))
    monkeypatch.setattr('workspace_backup.ui.ask',lambda *_:False)
    d.reject();assert d.isVisible() and c.settings.load()==original
    d.path.setText(original['path'])
    c.points.append(dict(path=str(m.store.path.parent/'bad.zip'),valid=False,created_at='',day='',purpose='',files={},legacy=False))
    c.changed.emit();d.list.setCurrentRow(d.list.count()-1)
    assert not d.restore.isEnabled() and '검증 실패' in d.detail.text()
    for theme in ('light','dark'):
        from uni_ui.workspace import THEMES
        d.theme=THEMES[theme];d.setPalette(d.theme.palette());d.setStyleSheet(d.theme.dialog_style())
        for size in ((980,740),(640,480)):
            d.resize(*size);qapp.processEvents()
            assert d.restore.isVisible() and d.rect().contains(d.restore.mapTo(d,d.restore.rect().bottomRight()))
    d.reject()


def test_save_new_settings_preserves_legacy_preference(assembled,qapp):
    m=assembled();c=m.backups
    from backup_ui import BackupSettings
    old=BackupSettings(c.paths['settings'],c.paths['shipping']).load()
    c.settings.save(str(m.store.path.parent/'new-common'),30)
    assert c.settings.load()['days']==30
    assert BackupSettings(c.paths['settings'],c.paths['shipping']).load()==old


def test_manual_backup_waits_for_existing_ocr(assembled):
    m=assembled();m.ocr.busy=True
    m.backups.start(kind='manual')
    assert not m.backups.busy and 'OCR' in m.backups.status
    m.ocr.busy=False


def test_invalid_common_setting_is_repairable_without_silent_reset(assembled,qapp):
    m=assembled();c=m.backups
    b=c.settings.storage.backend();b.setValue(c.settings.KEY,'bad json');b.sync();del b
    c.show();d=c.dialog
    assert d is not None and not d.valid_config
    assert m.backup_button.text()=='백업 확인 필요'
    assert c.settings.storage.backend().value(c.settings.KEY)=='bad json'
    d.manual.click();assert not c.busy
    d.path.setText(str(m.store.path.parent/'repair-backups'));d.save.click()
    assert d.valid_config and c.settings.load()['path']==d.path.text()
    d.manual.click();wait(qapp,lambda:not c.busy)
    assert m.backup_button.text()=='백업·복원'
    d.reject()


def test_invalid_legacy_preference_does_not_block_new_backup(assembled,qapp):
    m=assembled();c=m.backups
    from backup_ui import BackupSettings
    b=c.settings.storage.backend();b.setValue(BackupSettings.KEY,'invalid legacy json');b.sync();del b
    c.settings.save(str(m.store.path.parent/'common-only'),14)
    c.start(kind='manual');wait(qapp,lambda:not c.busy)
    assert '완료' in c.status and c.points[0]['valid']
    c.start(scan=True);wait(qapp,lambda:not c.busy)
    assert c.points and '기존 출고 백업 위치 설정을 읽지 못해' in c.status
    assert c.settings.storage.backend().value(BackupSettings.KEY)=='invalid legacy json'


def test_restore_preserves_actual_ocr_settings_draft(assembled,qapp):
    from PySide6.QtGui import QKeySequence
    m=assembled();m.host.show();c=m.backups;c.show();wait(qapp,lambda:not c.busy)
    d=c.dialog;d.list.setCurrentRow(0)
    m.ocr.open_settings();qapp.processEvents()
    editor=m.ocr.settings_dialog
    assert editor is not None
    m.ocr.shortcut_editor.setKeySequence(QKeySequence('Ctrl+Alt+F9'))
    d.restore.click();qapp.processEvents()
    assert c.pending_restore is None and not m.ocr.closing
    assert m.ocr.settings_dialog is editor and editor.isVisible()
    assert m.ocr.shortcut_editor.keySequence()==QKeySequence('Ctrl+Alt+F9')
    editor.reject();qapp.processEvents();d.reject()


def test_selected_archive_cancel_inspect_and_corruption_preserve_draft(assembled,qapp,monkeypatch):
    import shutil
    from pathlib import Path
    from daily_backup import digest
    m=assembled();m.host.show();m.host.menu.select('journal')
    m.journal.entries.body.setPlainText('검사 중 유지할 미저장 원문')
    c=m.backups;c.show();wait(qapp,lambda:not c.busy);d=c.dialog
    source=next(p for p in c.points if p['valid'] and not p['legacy'])
    selected=m.store.path.parent/'selected.workdori-backup.zip';shutil.copyfile(source['path'],selected)
    settings=c.paths['settings'].read_bytes() if c.paths['settings'].exists() else None
    before=m.store.connection.serialize();original_points=list(c.points)
    monkeypatch.setattr('workspace_backup.ui.QFileDialog.getOpenFileName',lambda *_:('',''))
    d.open_archive.click();assert not c.busy and c.points==original_points
    # Inspection must not force saving unrelated backup settings.
    d.path.setText(str(m.store.path.parent/'unsaved-config'))
    monkeypatch.setattr('workspace_backup.ui.QFileDialog.getOpenFileName',lambda *_:(str(selected),''))
    d.open_archive.click();wait(qapp,lambda:not c.busy)
    point=d.list.currentItem().data(Qt.ItemDataRole.UserRole)
    assert point['path']==str(selected) and point['valid'] and d.restore.isEnabled()
    assert '파일 검사 완료' in d.detail.text() and '선택 파일' in d.detail.text()
    assert d.dirty() and m.journal.entries.body.toPlainText()=='검사 중 유지할 미저장 원문'
    assert m.store.connection.serialize()==before
    assert (c.paths['settings'].read_bytes() if c.paths['settings'].exists() else None)==settings
    assert digest(Path(source['path']))==digest(selected)
    selected.write_bytes(b'corrupt synthetic selected file')
    d.verify.click();wait(qapp,lambda:not c.busy)
    assert not d.list.currentItem().data(Qt.ItemDataRole.UserRole)['valid'] and not d.restore.isEnabled()
    assert '검사 실패' in c.status and not c.last_failed
    assert m.journal.entries.body.toPlainText()=='검사 중 유지할 미저장 원문'
    d.path.setText(d.original['path']);d.reject()
    m.journal.entries.body.setPlainText(m.journal.entries.original)


def test_selected_foreign_archive_is_not_rebound_or_restored(assembled,qapp,monkeypatch):
    import json,zipfile
    m=assembled();m.host.show();c=m.backups;c.show();wait(qapp,lambda:not c.busy);d=c.dialog
    source=next(p for p in c.points if p['valid'] and not p['legacy'])
    with zipfile.ZipFile(source['path']) as z:members={name:z.read(name) for name in z.namelist()}
    value=json.loads(members['manifest.json']);value['workspace']='0'*64
    members['manifest.json']=json.dumps(value).encode()
    selected=m.store.path.parent/'other.workdori-backup.zip'
    with zipfile.ZipFile(selected,'w') as z:
        for name,data in members.items():z.writestr(name,data)
    before=m.store.connection.serialize();settings=c.settings.load()
    monkeypatch.setattr('workspace_backup.ui.QFileDialog.getOpenFileName',lambda *_:(str(selected),''))
    d.open_archive.click();wait(qapp,lambda:not c.busy)
    assert not d.restore.isEnabled() and c.pending_restore is None
    assert '다른 업무 자료' in d.detail.text()
    assert m.store.connection.serialize()==before and c.settings.load()==settings
    assert any(p['valid'] and p['path']==source['path'] for p in c.points)
    d.reject()


def test_selected_legacy_recheck_and_small_controls_remain_accessible(assembled,qapp):
    from daily_backup import DailyBackups
    from uni_ui.workspace import THEMES
    m=assembled();m.host.show();c=m.backups
    legacy=DailyBackups(c.paths['shipping'],m.store.path.parent/'일일 백업').manual(b'')['path']
    c.show();wait(qapp,lambda:not c.busy);d=c.dialog
    d.list.setCurrentRow(next(i for i in range(d.list.count()) if d.list.item(i).data(Qt.ItemDataRole.UserRole)['path']==legacy))
    d.verify.click();wait(qapp,lambda:not c.busy)
    point=d.list.currentItem().data(Qt.ItemDataRole.UserRole)
    assert point['legacy'] and point['valid'] and '업무일지·달력 DB는 그대로' in d.detail.text()
    for name in ('dark','light'):
        d.theme=THEMES[name];d.setPalette(d.theme.palette());d.setStyleSheet(d.theme.dialog_style())
        d.resize(640,480);qapp.processEvents()
        assert d.rect().contains(d.restore.mapTo(d,d.restore.rect().bottomRight()))
        assert d.open_archive.isVisible() and d.verify.isEnabled()
    d.reject()
