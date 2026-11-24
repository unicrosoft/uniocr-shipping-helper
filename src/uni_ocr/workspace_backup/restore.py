"""Closed-workspace restore with durable undo journal and startup rollback."""
import json
import os
from pathlib import Path
import shutil
import tempfile
from uuid import uuid4

from daily_backup import BackupError, digest, durable_json, _copy_stream, workspace_id
from .format import FULL_ROLES as ROLES, NAMES, identity, read_archive, validate,expanded,archive_roles,DRAFT_ROLES
from .service import WorkspaceBackups


def journal_path(paths):
    p = paths['shipping']
    return p.parent/('.workdori-restore-'+workspace_id(p)[:16])


def _install(source, target):
    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name(target.name+'.'+uuid4().hex+'.restore')
    try:
        with source.open('rb') as stream:
            _copy_stream(stream, temporary)
        os.replace(temporary, target)
    finally:
        if temporary.exists():
            temporary.unlink()


def _finish(folder, paths):
    expected = journal_path(paths)
    if folder != expected or folder.is_symlink() or folder.resolve().parent != paths['shipping'].resolve().parent:
        raise BackupError('복원 보관 위치를 확인하지 못했습니다.')
    committed = folder.with_name(folder.name+'-committed-'+uuid4().hex)
    os.rename(folder, committed)
    try:
        shutil.rmtree(committed)
    except OSError:
        pass  # Committed leftover is not an active rollback journal.


def recover_pending(paths):
    """Before any repository opens; never use paths provided by an archive/journal."""
    paths=expanded(paths);folder = journal_path(paths)
    if not folder.exists():
        return False
    if folder.is_symlink():
        raise BackupError('복원 보관 위치를 확인하지 못해 자료를 열지 않았습니다.')
    try:
        m = json.loads((folder/'journal.json').read_text(encoding='utf-8'))
        roles=archive_roles(m.get('version'))
        if (set(m) != {'version','paths','old'}
                or m['paths']!={k:str(paths[k]) for k in roles} or set(m['old'])!=set(roles)):
            raise ValueError()
        for role in roles:
            checksum = m['old'][role]
            if checksum is not None:
                if digest(folder/NAMES[role]) != checksum:
                    raise ValueError()
                validate(folder/NAMES[role], role)
                if role in DRAFT_ROLES:
                    from uni_data.drafts import validate_file
                    validate_file(folder/NAMES[role],owner=paths[role.removesuffix('_drafts')],role=role.removesuffix('_drafts'))
    except Exception as exc:
        raise BackupError('중단된 복원의 보관 정보를 확인하지 못했습니다. 현재 자료를 열지 않았습니다. 복원 전 보관본을 확인해 주세요.') from exc
    for role in roles:
        target = paths[role]
        if m['old'][role] is None:
            if target.exists():
                target.unlink()
        else:
            _install(folder/NAMES[role], target)
    for role in roles:
        target = paths[role]
        if (target.exists() != (m['old'][role] is not None)
                or target.exists() and digest(target)!=m['old'][role]):
            raise BackupError('중단된 복원 복구를 확인하지 못했습니다. 보관본은 유지합니다.')
    _finish(folder, paths)
    return True


def _settings(stage, shipping):
    from PySide6.QtCore import QSettings
    value = QSettings(str(stage), QSettings.Format.IniFormat)
    value.setFallbacksEnabled(False); value.setAtomicSyncRequired(True)
    value.sync()
    if value.status()!=QSettings.Status.NoError:
        raise BackupError('백업의 설정 파일을 읽지 못했습니다. 현재 자료는 유지합니다.')
    value.setValue('modules/database', str(shipping.resolve())); value.sync()
    if value.status()!=QSettings.Status.NoError:
        raise BackupError('복원할 설정을 준비하지 못했습니다.')


def restore(paths, archive, *, legacy=False, checkpoint=lambda _: None):
    """Caller has closed ALL SQLite handles/workers/settings writers, holds instance guard."""
    paths=expanded(paths);recover_pending(paths)
    for role in (k for k in ROLES if k!='settings'):
        for suffix in ('-wal','-journal'):
            p = paths[role].with_name(paths[role].name+suffix)
            if p.exists() and p.stat().st_size:
                raise BackupError('아직 열려 있는 자료 변경 기록이 있습니다. 다른 연결을 닫고 다시 복원해 주세요.')
    shipping = paths['shipping']
    shipping.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.workdori-restore-stage-', dir=shipping.parent) as temporary:
        stage = Path(temporary)
        if legacy:
            from daily_backup import read_archive as read_legacy
            read_legacy(archive, stage, identity=workspace_id(shipping))
        else:
            m = read_archive(archive, stage, expected_identity=identity(paths))
            if m['files']['settings'] is not None:
                _settings(stage/NAMES['settings'], shipping)
            from uni_data.drafts import validate_file,mark_recheck
            from contextlib import closing
            from .format import connection
            for role in DRAFT_ROLES:
                owner=paths[role.removesuffix('_drafts')]
                present=m['files'].get(role)
                preserve=role not in m['files'] or (present is None and m['purpose']!='before-restore')
                if preserve and paths[role].exists():
                    validate_file(paths[role],owner=owner,role=role.removesuffix('_drafts'))
                    with closing(connection(paths[role],readonly=True)) as src,closing(connection(stage/NAMES[role])) as dst:src.backup(dst)
                    mark_recheck(stage/NAMES[role]);m['files'][role]=dict(size=(stage/NAMES[role]).stat().st_size,sha256=digest(stage/NAMES[role]))
                else:m['files'].setdefault(role,None)
                if m['files'][role] is not None:validate_file(stage/NAMES[role],owner=owner,role=role.removesuffix('_drafts'))
        if not legacy:
            from uni_data.reference_restore import prepare_legacy_reference_restore
            prepare_legacy_reference_restore(stage/NAMES['shipping'], shipping)
        old_settings = paths['settings'].read_bytes() if paths['settings'].exists() else b''
        recovery = WorkspaceBackups(paths, shipping.parent/'복원 전 보관').create(
            old_settings, settings_present=paths['settings'].exists(), purpose='before-restore')['path']
        if legacy:
            from backup_restore import restore_closed
            from hotkey_settings import HotkeySettings
            restore_closed(shipping, HotkeySettings(paths['settings']), archive)
            return recovery
        # Publish undo information only when every exact old file is durable and checked.
        folder = journal_path(paths)
        with tempfile.TemporaryDirectory(prefix='.workdori-undo-', dir=shipping.parent) as undo:
            undo = Path(undo); old = {}
            for role in ROLES:
                p = paths[role]
                old[role] = digest(p) if p.exists() else None
                if p.exists():
                    with p.open('rb') as stream:
                        _copy_stream(stream, undo/NAMES[role])
                    validate(undo/NAMES[role], role)
            durable_json(undo/'journal.json', dict(version=2, paths={k:str(paths[k]) for k in ROLES}, old=old))
            # Move each prepared file into a new, atomic directory publication.
            prepared = undo.with_name(undo.name+'-prepared')
            os.rename(undo, prepared)
            try:
                os.rename(prepared, folder)
            finally:
                if prepared.exists():
                    shutil.rmtree(prepared)
        try:
            checkpoint('prepared')
            for role in ROLES:
                if m['files'][role] is not None:
                    _install(stage/NAMES[role], paths[role])
                elif m['purpose']=='before-restore' and paths[role].exists():
                    paths[role].unlink()
                # An ordinary snapshot's uncreated module never erases a current module.
                checkpoint(role)
            for role in ROLES:
                if m['files'][role] is not None:
                    validate(paths[role], role)
                    if digest(paths[role])!=digest(stage/NAMES[role]):
                        raise BackupError('복원 결과가 선택한 자료와 다릅니다.')
            checkpoint('validated')
            _finish(folder, paths)
        except Exception:
            recover_pending(paths)
            raise
    return recovery
