"""Full restore boundary: caller has stopped workers and closed the repository."""
from pathlib import Path
import sys
from PySide6.QtCore import QSettings,QProcess
from daily_backup import restore_pair,BackupError


def restore_closed(database,settings_store,archive):
    backend=settings_store.backend();backend.sync()
    if backend.status()!=QSettings.Status.NoError:raise BackupError('현재 설정을 저장하지 못해 복원하지 않았습니다.')
    del backend
    def rebind(path):
        settings=QSettings(str(path),QSettings.Format.IniFormat);settings.setFallbacksEnabled(False);settings.setAtomicSyncRequired(True)
        settings.setValue('modules/database',str(Path(database).resolve()));settings.sync()
        if settings.status()!=QSettings.Status.NoError:raise BackupError('복원할 설정을 준비하지 못했습니다.')
    return restore_pair(database,settings_store.path,archive,transform_settings=rebind)


def restart_application(mode,settings,database,namespace,tray,*,journal=None,calendar=None):
    args=['--module',mode,'--settings',str(settings),'--database',str(database),'--namespace',namespace]
    if not tray:args.append('--no-tray')
    if journal is not None:args.extend(['--journal-database',str(journal)])
    if calendar is not None:args.extend(['--calendar-database',str(calendar)])
    if not getattr(sys,'frozen',False):args.insert(0,str(Path(__file__).with_name({'menu':'workdori_entry.py','shipping':'shipping_entry.py','ocr':'ocr_entry.py'}[mode])))
    started,_=QProcess.startDetached(sys.executable,args,str(Path(database).parent))
    return started
