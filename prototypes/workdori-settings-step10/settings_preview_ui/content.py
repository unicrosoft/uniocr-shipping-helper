"""Synthetic display values only, never system preferences or archive metadata."""
from dataclasses import dataclass

@dataclass(frozen=True)
class BackupScene:
    label:str
    check_ok:bool

@dataclass(frozen=True)
class PreviewValues:
    startup:bool
    hotkey:str
    user_fields:tuple[tuple[str,str],...]
    backup_scenes:tuple[BackupScene,...]
