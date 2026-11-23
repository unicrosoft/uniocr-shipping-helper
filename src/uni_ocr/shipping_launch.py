"""Shipping-owned data selection. The menu board never opens or migrates a DB."""
from dataclasses import dataclass
from pathlib import Path
import sqlite3

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QDialog, QVBoxLayout, QPushButton, QFileDialog
import _uni_data_library
from uni_data.sqlite import inspect
from uni_data.shipping_store import ShippingStore, ShippingError, SCHEMA_VERSION, APPLICATION_ID
from uni_data.api import MigrationRequired
from hotkey_settings import SettingsError
from shipping_widgets import label


DATABASE_KEY = 'modules/database'


@dataclass(frozen=True)
class DatabaseChoice:
    path: Path
    create: bool = False
    upgrade: bool = False


def backup_before_upgrade(choice, paths):
    """Caller supplies all paths; no repository is migrated or opened for writes."""
    if not choice.upgrade:
        return None
    if inspect(choice.path).version >= SCHEMA_VERSION:
        return None
    from workspace_backup.service import WorkspaceBackups
    settings = paths['settings']
    return WorkspaceBackups(paths, choice.path.parent/'전환 전 전체 보관').create(
        settings.read_bytes() if settings.exists() else b'', settings_present=settings.exists(), purpose='manual')['path']


def remembered_database(settings):
    backend = settings.backend()
    backend.sync()
    if backend.status() != QSettings.Status.NoError:
        raise SettingsError('자료 연결 설정을 읽지 못했습니다. 기존 설정과 자료는 변경하지 않았습니다.')
    value = backend.value(DATABASE_KEY)
    if not isinstance(value, str) or not value or not Path(value).is_absolute():
        return None
    return DatabaseChoice(Path(value))


def remember_database(settings, path):
    backend = settings.backend()
    backend.sync()
    if backend.status() != QSettings.Status.NoError:
        raise SettingsError('자료 연결 위치를 저장하지 못했습니다. 자료 파일은 유지됩니다.')
    previous = backend.value(DATABASE_KEY)
    present = backend.contains(DATABASE_KEY)
    backend.setValue(DATABASE_KEY, str(Path(path).absolute()))
    backend.sync()
    if backend.status() != QSettings.Status.NoError:
        if present:
            backend.setValue(DATABASE_KEY, previous)
        else:
            backend.remove(DATABASE_KEY)
        backend.sync()
        raise SettingsError('자료 연결 위치를 저장하지 못했습니다. 다음 실행 때 자료를 다시 선택해 주세요.')


def open_repository(choice):
    """Only current-format files or explicitly requested new files; no upgrade.

    Existing 1.x/3.x application compatibility launchers retain their previous
    migration behavior. The new assembly never opts into that behavior.
    """
    path = Path(choice.path)
    if not path.is_absolute() or not path.parent.is_dir():
        raise ShippingError('자료 위치를 찾을 수 없습니다. 파일이나 새 작업 폴더를 다시 선택해 주세요.')
    if path.exists():
        try:
            metadata = inspect(path)
        except (OSError, sqlite3.Error) as exc:
            raise ShippingError('자료 파일을 읽지 못했습니다. 원본은 변경하지 않았습니다. 정상 백업이나 다른 자료를 선택해 주세요.') from exc
        if metadata.application_id != APPLICATION_ID or metadata.version not in range(1,SCHEMA_VERSION+1):
            raise ShippingError('이 자료는 현재 메뉴판에서 바로 열 수 없습니다. 원본은 변경하지 않았습니다. 기존 버전에서 확인하거나 별도의 새 작업 폴더를 선택해 주세요.')
        if metadata.version < SCHEMA_VERSION and not choice.upgrade:
            raise MigrationRequired(metadata.version)
    elif not choice.create:
        raise ShippingError('연결했던 자료 파일을 찾지 못했습니다. 새로 만들지 않았습니다. 원래 파일이나 백업을 선택해 주세요.')
    return ShippingStore(path, upgrade=choice.upgrade)


class DatabaseChoiceDialog(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.choice = None
        self.setWindowTitle('출고 자료 연결')
        self.setMinimumWidth(400)
        layout = QVBoxLayout(self)
        layout.addWidget(label('사용할 출고 자료를 선택해 주세요. 기존 자료를 자동으로 옮기거나 바꾸지 않습니다.'))
        self.existing_button = QPushButton('기존 출고 자료 열기…')
        self.folder_button = QPushButton('새 작업 폴더 선택…')
        self.cancel_button = QPushButton('취소')
        self.existing_button.clicked.connect(self.existing)
        self.folder_button.clicked.connect(self.folder)
        self.cancel_button.clicked.connect(self.reject)
        for button in (self.existing_button, self.folder_button, self.cancel_button):
            layout.addWidget(button)

    def existing(self):
        path, _ = QFileDialog.getOpenFileName(self, '출고 자료 선택', '', '출고 자료 (*.sqlite3 *.db)')
        if path:
            self.choice = DatabaseChoice(Path(path).absolute())
            self.accept()

    def folder(self):
        path = QFileDialog.getExistingDirectory(self, '출고 자료를 보관할 작업 폴더 선택')
        if path:
            self.choice = DatabaseChoice(Path(path).absolute() / 'workdori.sqlite3', create=True)
            self.accept()
