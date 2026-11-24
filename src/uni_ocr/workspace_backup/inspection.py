"""Read a user-selected archive through the existing, identity-bound readers."""
from datetime import datetime
from pathlib import Path
import tempfile

from daily_backup import BackupError, Cancelled, cancelled, workspace_id
from .format import read_archive, identity


def inspect_archive(paths, archive, *, legacy=False, stop=None):
    archive=Path(archive).absolute()
    point=dict(path=str(archive),valid=False,created_at='',day='',purpose='',files={},
               legacy=legacy,verified_at='',reason='')
    try:
        cancelled(stop)
        if archive.is_symlink() or not archive.is_file():
            raise BackupError('선택한 백업 파일을 읽을 수 없습니다. 원래 자료는 변경하지 않았습니다.')
        # Inspection does not require a writable source folder or saved backup setting.
        # Only the caller's explicit workspace determines the temporary validation area.
        with tempfile.TemporaryDirectory(prefix='.inspect-',dir=paths['shipping'].parent) as folder:
            if legacy:
                from daily_backup import read_archive as read_legacy
                m=read_legacy(archive,folder,identity=workspace_id(paths['shipping']),stop=stop)
                files={'shipping':m['files']['database.sqlite3'],'settings':m['files']['settings.ini']}
                if m['files'].get('drafts.sqlite3') is not None:files['shipping_drafts']=m['files']['drafts.sqlite3']
            else:
                m=read_archive(archive,folder,expected_identity=identity(paths),stop=stop)
                files=m['files']
            from uni_data.drafts import validate_file
            from .format import NAMES
            for role in ('shipping','journal','calendar'):
                key=role+'_drafts'
                if files.get(key) is not None:validate_file(Path(folder)/('drafts.sqlite3' if legacy else NAMES[key]),owner=paths[role],role=role)
        point.update(valid=True,created_at=m['created_at'],day=m['day'],purpose=m['purpose'],
                     files=files,verified_at=datetime.now().astimezone().isoformat())
    except Cancelled:
        raise
    except Exception as exc:
        point['reason']=str(exc) if isinstance(exc,BackupError) else '백업 파일의 형식·무결성을 확인하지 못했습니다. 현재 자료는 변경하지 않았습니다.'
    return point
