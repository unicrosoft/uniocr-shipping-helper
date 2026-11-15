"""Approved Workdori brand asset; no application state or user-file lookup."""
from pathlib import Path
import sys
from PySide6.QtGui import QIcon


def icon_path():
    root=Path(getattr(sys,'_MEIPASS',Path(__file__).resolve().parent))
    return root/'assets/workdori.ico'


def workdori_icon():
    return QIcon(str(icon_path()))
