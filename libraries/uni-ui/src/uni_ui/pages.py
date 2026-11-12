"""Page switching only. No storage, recognition, global shortcuts or process ownership.

Factories receive their dependencies through their own composition roots. A menu
neither discovers modules on disk nor opens databases on their behalf.
"""
from dataclasses import dataclass
from typing import Callable
import re

from PySide6.QtCore import Qt, QSignalBlocker, Signal
from PySide6.QtWidgets import (QWidget, QMainWindow, QHBoxLayout, QVBoxLayout,
                              QListWidget, QStackedWidget, QPushButton, QTabBar)
from .widgets import plain_label


@dataclass
class Page:
    widget: QWidget
    may_leave: Callable[[], bool] = lambda: True


@dataclass(frozen=True)
class PageSpec:
    key: str
    title: str
    create: Callable[[], Page]

    def __post_init__(self):
        if not re.fullmatch(r'[a-z][a-z0-9_-]{0,63}', self.key):
            raise ValueError('Invalid page key')
        if not isinstance(self.title, str) or not self.title.strip() or not callable(self.create):
            raise ValueError('Invalid page title or factory')


class PageMenu(QWidget):
    """Reusable menu board. Created pages retain their widgets and editing state.

    Module controllers own worker shutdown and save/close decisions. may_leave
    may veto navigation, but the menu never saves, cancels or discards work.
    """
    current_changed = Signal(str)
    page_failed = Signal(str, str)  # Key and exception TYPE only; no document text.
    leave_blocked = Signal(str)

    def __init__(self, specs, parent=None, *, navigation_mode='list'):
        super().__init__(parent)
        if navigation_mode not in ('list', 'tabs'):
            raise ValueError('Unknown navigation mode')
        self.navigation_mode = navigation_mode
        self.specs = tuple(specs)
        keys = [s.key for s in self.specs]
        if len(keys) != len(set(keys)):
            raise ValueError('Duplicate page key')
        self._pages = {}
        self.current_key = None
        self._changing = False
        outer = QVBoxLayout(self)
        if navigation_mode == 'tabs':
            outer.setContentsMargins(0, 0, 0, 0)
            outer.setSpacing(0)
        self.error = plain_label()
        self.error.setAccessibleName('페이지 연결 안내')
        self.error.hide()
        self.retry = QPushButton('다시 열기')
        self.retry.hide()
        self._failed_key = None
        self.retry.clicked.connect(lambda: self.select(self._failed_key) if self._failed_key else None)
        outer.addWidget(self.error)
        outer.addWidget(self.retry, 0, Qt.AlignmentFlag.AlignRight)
        row = QHBoxLayout()
        self.navigation = QTabBar() if navigation_mode == 'tabs' else QListWidget()
        self.navigation.setAccessibleName('업무 메뉴')
        if navigation_mode == 'list':
            self.navigation.setMinimumWidth(120)
            self.navigation.setMaximumWidth(220)
        else:
            self.navigation.setExpanding(False)
            self.navigation.setDrawBase(False)
            self.navigation.setTabsClosable(False)
            self.navigation.setMovable(False)
        self.stack = QStackedWidget()
        self.empty = plain_label('메뉴에서 업무를 선택해 주세요.' if self.specs else '연결된 업무가 없습니다.')
        self.stack.addWidget(self.empty)
        for spec in self.specs:
            if navigation_mode == 'list':
                self.navigation.addItem(spec.title)
                self.navigation.item(self.navigation.count()-1).setToolTip(spec.title)
            else:
                index = self.navigation.addTab(spec.title)
                self.navigation.setTabToolTip(index, spec.title)
        if navigation_mode == 'list':
            self.navigation.currentRowChanged.connect(self._selected_row)
            row.addWidget(self.navigation)
        else:
            self.navigation.currentChanged.connect(self._selected_row)
            self.tab_strip = QWidget()
            self.tab_strip.setObjectName('workspaceTabStrip')
            self.tab_layout = QHBoxLayout(self.tab_strip)
            self.tab_layout.setContentsMargins(12, 4, 12, 0)
            self.tab_layout.setSpacing(12)
            self.tab_layout.addWidget(self.navigation)
            outer.insertWidget(0, self.tab_strip)
            row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(self.stack, 1)
        outer.addLayout(row, 1)

    def _selected_row(self, row):
        if row >= 0:
            self.select(self.specs[row].key)

    def _sync_selection(self):
        with QSignalBlocker(self.navigation):
            index = next((i for i, s in enumerate(self.specs) if s.key == self.current_key), -1)
            if self.navigation_mode == 'list':
                self.navigation.setCurrentRow(index)
            else:
                self.navigation.setCurrentIndex(index)

    def _fail(self, key, exc):
        self.error.setText('업무 화면을 열지 못했습니다. 이전 화면과 입력은 유지됩니다. 다시 열기를 시도해 주세요.')
        self.error.show()
        self.retry.show()
        self._failed_key = key
        self._sync_selection()
        self.page_failed.emit(key, type(exc).__name__)

    def select(self, key):
        spec = next((s for s in self.specs if s.key == key), None)
        if spec is None:
            raise KeyError(key)
        if self._changing:
            return False
        if self.current_key == key:
            self._sync_selection()
            return True
        self._changing = True
        try:
            current = self._pages.get(self.current_key)
            if current is not None and current.may_leave() is not True:
                self._sync_selection()
                self.leave_blocked.emit(self.current_key)
                return False
            page = self._pages.get(key)
            if page is None:
                page = spec.create()
                if (not isinstance(page, Page) or not isinstance(page.widget, QWidget)
                        or isinstance(page.widget, QMainWindow) or not callable(page.may_leave)
                        or any(page.widget is old.widget for old in self._pages.values())):
                    raise TypeError('A module must provide its own page widget')
                self.stack.addWidget(page.widget)
                self._pages[key] = page
            self.stack.setCurrentWidget(page.widget)
            self.current_key = key
            self.error.hide()
            self.retry.hide()
            self._failed_key = None
            self._sync_selection()
            self.current_changed.emit(key)
            return True
        except Exception as exc:
            self._fail(key, exc)
            return False
        finally:
            self._changing = False

    def page(self, key):
        """Return an already-created page; inspection never starts a module."""
        return self._pages.get(key)
